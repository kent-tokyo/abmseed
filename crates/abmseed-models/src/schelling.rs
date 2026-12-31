use abmseed_core::{Grid, Model, RandomStream, sample};
use serde::{Deserialize, Serialize};

#[cfg(feature = "external-scheduler")]
mod scheduled;
#[cfg(feature = "external-scheduler")]
pub use scheduled::ScheduledTown;

const NONE: u32 = u32::MAX;
use crate::MAX_CELLS;
/// Smallest grid whose steps use several threads: 2^19 cells. A step hands work
/// to the thread pool three times and most agents need no random draw, so on
/// smaller grids the handoffs cost more than the threads save.
#[cfg(feature = "parallel")]
const PARALLEL_CELLS: usize = 1 << 19;
/// Cells or agents handled by one parallel task.
#[cfg(feature = "parallel")]
const CHUNK: usize = 8192;
/// Steps start to track changes, instead of scanning every agent, once at most
/// one agent in this many wants to move. Measured; see docs/performance.md.
const TRACK_SHARE: usize = 32;
/// The same when the scan would use several threads, because tracked steps do not.
#[cfg(feature = "parallel")]
const PARALLEL_TRACK_SHARE: usize = 100;
/// Vacant cells are merged instead of listed again when at most one cell in
/// this many changed hands.
const MERGE_SHARE: usize = 1024;

/// Write the indices of the empty `cells`, counted from `first`, to `out`,
/// which holds exactly one slot per empty cell. The write is unconditional
/// because empty cells are too irregular for branch prediction.
fn list_vacant(cells: &[u8], first: u32, out: &mut [u32]) {
    let mut found = 0;
    for (index, &cell) in (first..).zip(cells) {
        let Some(slot) = out.get_mut(found) else {
            break;
        };
        *slot = index;
        found += usize::from(cell == 0);
    }
}

/// State needed to resume a Schelling simulation with stable agent IDs.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SchellingCheckpoint {
    pub format_version: u32,
    pub engine_version: String,
    pub width: u32,
    pub height: u32,
    pub cells: Vec<u8>,
    pub positions: Vec<u32>,
    pub seed: String,
    pub tick: String,
    pub threshold: u8,
    pub moves: u32,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Stats {
    pub tick: u64,
    pub moves: u32,
    pub unhappy_count: u32,
    pub population: u32,
    pub same_neighbor_share: Option<f64>,
}
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Decision {
    pub id: u32,
    pub from: u32,
    pub same: u32,
    pub occupied: u32,
    pub unhappy: bool,
    pub target: Option<u32>,
    pub moved: bool,
}

#[derive(Clone)]
pub struct Schelling {
    grid: Grid,
    cells: Vec<u8>,
    positions: Vec<u32>,
    seed: u64,
    tick: u64,
    threshold: u8,
    vacant: Vec<u32>,
    proposals: Vec<u32>,
    /// During a step, the agent that currently wins each empty cell; otherwise
    /// `NONE`. If `tracked`, occupied cells hold the agent in them.
    winners: Vec<u32>,
    /// `[group 1, occupied]` neighbor counts per cell at the start of the last step.
    around: Vec<[u8; 2]>,
    /// Whether `around`, `vacant`, `wanting`, `moved` and `winners` describe the
    /// last step completely, so that the next step can update them.
    tracked: bool,
    /// Agents whose proposal is not `NONE`, in any order, if `tracked`.
    wanting: Vec<u32>,
    /// `(from, to)` of each agent that moved in the last step, if `tracked`.
    moved: Vec<(u32, u32)>,
    /// Buffer for merging changes into `vacant`.
    spare: Vec<u32>,
    moves: u32,
    #[cfg(feature = "parallel")]
    parallel: bool,
}

impl Schelling {
    /// Capture the state after a completed step for serialization and resumption.
    pub fn checkpoint(&self) -> SchellingCheckpoint {
        SchellingCheckpoint {
            format_version: 1,
            engine_version: env!("CARGO_PKG_VERSION").into(),
            width: self.grid.width(),
            height: self.grid.height(),
            cells: self.cells.clone(),
            positions: self.positions.clone(),
            seed: self.seed.to_string(),
            tick: self.tick.to_string(),
            threshold: self.threshold,
            moves: self.moves,
        }
    }

    /// Restore a checkpoint, rejecting incompatible or inconsistent state.
    pub fn from_checkpoint(checkpoint: SchellingCheckpoint) -> Result<Self, &'static str> {
        crate::checkpoint::check_version(checkpoint.format_version, &checkpoint.engine_version)?;
        let seed = crate::checkpoint::parse_u64(&checkpoint.seed, "invalid checkpoint seed")?;
        let tick = crate::checkpoint::parse_u64(&checkpoint.tick, "invalid checkpoint tick")?;
        let mut model = Self::from_cells(
            checkpoint.width,
            checkpoint.height,
            checkpoint.cells,
            checkpoint.threshold,
            seed,
        )?;
        if checkpoint.positions.len() != model.positions.len()
            || checkpoint.moves as usize > model.positions.len()
        {
            return Err("invalid checkpoint positions or moves");
        }
        let mut seen = vec![false; model.cells.len()];
        for &position in &checkpoint.positions {
            let index = position as usize;
            if index >= model.cells.len() || model.cells[index] == 0 || seen[index] {
                return Err("invalid checkpoint positions or moves");
            }
            seen[index] = true;
        }
        model.positions = checkpoint.positions;
        model.tick = tick;
        model.moves = checkpoint.moves;
        Ok(model)
    }
    pub fn new(
        width: u32,
        height: u32,
        density: u8,
        threshold: u8,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS || density > 100 || threshold > 100 {
            return Err("grid or percentage out of range");
        }
        let n = grid.area();
        let count = n * density as u32 / 100;
        let mut cells = vec![0; n as usize];
        for i in 0..count {
            cells[i as usize] = 1 + (i % 2) as u8;
        }
        for i in (1..n).rev() {
            cells.swap(i as usize, sample(seed, 0, i, 1, i + 1) as usize);
        }
        Self::from_cells(width, height, cells, threshold, seed)
    }
    /// 0 = empty, 1 and 2 = groups. Stable agent IDs follow initial cell order.
    pub fn from_cells(
        width: u32,
        height: u32,
        cells: Vec<u8>,
        threshold: u8,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS || threshold > 100 {
            return Err("grid or percentage out of range");
        }
        if cells.len() != grid.area() as usize || cells.iter().any(|&x| x > 2) {
            return Err("invalid cell data");
        }
        let positions: Vec<_> = cells
            .iter()
            .enumerate()
            .filter(|&(_, &g)| g != 0)
            .map(|(i, _)| i as u32)
            .collect();
        let vacant = Vec::with_capacity(cells.len() - positions.len());
        Ok(Self {
            grid,
            seed,
            threshold,
            tick: 0,
            moves: 0,
            vacant,
            around: Vec::new(),
            proposals: vec![NONE; positions.len()],
            winners: vec![NONE; cells.len()],
            tracked: false,
            wanting: Vec::new(),
            moved: Vec::new(),
            spare: Vec::new(),
            positions,
            cells,
            #[cfg(feature = "parallel")]
            parallel: false,
        })
    }
    /// Row-major cell index for each stable agent ID.
    pub fn agent_positions(&self) -> &[u32] {
        &self.positions
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.cells
    }
    /// Return grid dimensions as (width, height).
    pub fn dimensions(&self) -> (u32, u32) {
        (self.grid.width(), self.grid.height())
    }
    /// Allow steps to use the rayon thread pool. Grids below 2^19 cells still run
    /// on the calling thread, which is faster there. Results do not depend on it.
    #[cfg(feature = "parallel")]
    pub fn set_parallel(&mut self, enabled: bool) {
        self.parallel = enabled;
    }
    #[cfg(feature = "parallel")]
    fn threaded(&self) -> bool {
        self.parallel && self.cells.len() >= PARALLEL_CELLS
    }
    fn counts(&self, pos: u32) -> (u32, u32) {
        let kind = self.cells[pos as usize];
        let (mut same, mut occupied) = (0, 0);
        for cell in self.grid.neighbors(pos).unwrap() {
            let value = self.cells[cell as usize];
            same += u32::from(value == kind);
            occupied += u32::from(value != 0);
        }
        (same, occupied)
    }
    /// Count every cell's neighbors row by row. The loop vectorizes and reads
    /// memory in order, unlike looking up neighbors agent by agent.
    fn count_neighbors(&self, around: &mut Vec<[u8; 2]>) {
        let width = self.grid.width() as usize;
        around.resize(self.cells.len(), [0; 2]);
        #[cfg(feature = "parallel")]
        let parallel = self.threaded();
        #[cfg(not(feature = "parallel"))]
        let parallel = false;
        let count = |y: usize, out: &mut [[u8; 2]]| {
            let [above, row, below] = crate::rows::around(&self.cells, width, y);
            let one = |value: u8| u8::from(value == 1);
            let any = |value: u8| u8::from(value != 0);
            let tally = |f: fn(u8) -> u8, a: [u8; 3], r: [u8; 2], b: [u8; 3]| {
                f(a[0]) + f(a[1]) + f(a[2]) + f(r[0]) + f(r[1]) + f(b[0]) + f(b[1]) + f(b[2])
            };
            let inner = out[1..width - 1]
                .iter_mut()
                .zip(above.windows(3))
                .zip(row.windows(3))
                .zip(below.windows(3));
            for (((out, a), r), b) in inner {
                let (a, r, b) = ([a[0], a[1], a[2]], [r[0], r[2]], [b[0], b[1], b[2]]);
                *out = [tally(one, a, r, b), tally(any, a, r, b)];
            }
            for x in [0, width - 1] {
                let [left, _, right] = crate::rows::columns(x, width);
                let a = [above[left], above[x], above[right]];
                let r = [row[left], row[right]];
                let b = [below[left], below[x], below[right]];
                out[x] = [tally(one, a, r, b), tally(any, a, r, b)];
            }
            (0, 0)
        };
        crate::rows::sum_rows_mut(around, width, parallel, count);
    }
    /// `(same, occupied)` for the agent at `pos`, from `count_neighbors`.
    fn tallied(&self, around: &[[u8; 2]], pos: u32) -> (u32, u32) {
        let [ones, occupied] = around[pos as usize];
        let same = if self.cells[pos as usize] == 1 {
            ones
        } else {
            occupied - ones
        };
        (u32::from(same), u32::from(occupied))
    }
    fn unhappy(&self, same: u32, occupied: u32) -> bool {
        100 * same < u32::from(self.threshold) * occupied
    }
    /// The empty cell that agent `id` asks for.
    fn wish(&self, random: &RandomStream, id: u32) -> u32 {
        self.vacant[random.sample(id, self.vacant.len() as u32) as usize]
    }
    /// Fill `out` with the intended moves of the agents from `first` on.
    fn propose(&self, first: usize, out: &mut [u32]) {
        let random = RandomStream::new(self.seed, self.tick, 2);
        for ((id, out), &pos) in (first..).zip(out).zip(&self.positions[first..]) {
            let (s, n) = self.tallied(&self.around, pos);
            *out = if !self.unhappy(s, n) || self.vacant.is_empty() {
                NONE
            } else {
                self.wish(&random, id as u32)
            };
        }
    }
    /// Fill `proposals` with every agent's intended move.
    fn propose_all(&mut self) {
        let mut proposals = std::mem::take(&mut self.proposals);
        if self.tracked {
            let random = RandomStream::new(self.seed, self.tick, 2);
            for &id in &self.wanting {
                proposals[id as usize] = self.wish(&random, id);
            }
            self.proposals = proposals;
            return;
        }
        #[cfg(feature = "parallel")]
        if self.threaded() {
            use rayon::prelude::*;
            proposals
                .par_chunks_mut(CHUNK)
                .enumerate()
                .for_each(|(chunk, out)| self.propose(chunk * CHUNK, out));
            self.proposals = proposals;
            return;
        }
        self.propose(0, &mut proposals);
        self.proposals = proposals;
    }
    /// The most agents that may want to move when steps start to track changes.
    fn track_limit(&self) -> usize {
        #[cfg(feature = "parallel")]
        if self.threaded() {
            return self.positions.len() / PARALLEL_TRACK_SHARE;
        }
        self.positions.len() / TRACK_SHARE
    }
    /// Start to track changes if few enough agents want to move.
    fn track(&mut self) {
        // Counting first keeps this cheap when many agents want to move.
        let count = self.proposals.iter().filter(|&&t| t != NONE).count();
        if count > self.track_limit() {
            return;
        }
        self.tracked = true;
        self.wanting.clear();
        for ((id, &target), &pos) in (0..).zip(&self.proposals).zip(&self.positions) {
            self.winners[pos as usize] = id;
            if target != NONE {
                self.wanting.push(id);
            }
        }
    }
    /// Pick one winner per target. The order of the agents does not matter.
    fn resolve(&mut self) {
        if !self.tracked {
            self.track();
        }
        let random = RandomStream::new(self.seed, self.tick, 3);
        let priority = |id: u32| (random.draw(id), std::cmp::Reverse(id));
        let winners = &mut self.winners[..];
        let mut claim = |id: u32, target: u32| {
            let winner = &mut winners[target as usize];
            if *winner == NONE || priority(id) > priority(*winner) {
                *winner = id;
            }
        };
        if self.tracked {
            for &id in &self.wanting {
                claim(id, self.proposals[id as usize]);
            }
        } else {
            for (id, &target) in (0..).zip(&self.proposals) {
                if target != NONE {
                    claim(id, target);
                }
            }
        }
    }
    fn apply(&mut self) {
        self.moves = 0;
        self.moved.clear();
        if self.tracked {
            for &id in &self.wanting {
                let target = self.proposals[id as usize];
                if target != NONE && self.winners[target as usize] == id {
                    let from = std::mem::replace(&mut self.positions[id as usize], target);
                    self.cells.swap(from as usize, target as usize);
                    self.winners[from as usize] = NONE;
                    self.moved.push((from, target));
                }
            }
            self.moves = self.moved.len() as u32;
        } else {
            for (id, (&target, from)) in (0..).zip(self.proposals.iter().zip(&mut self.positions)) {
                if target != NONE && self.winners[target as usize] == id {
                    self.cells.swap(*from as usize, target as usize);
                    *from = target;
                    self.moves += 1;
                    self.winners[target as usize] = NONE;
                }
            }
        }
        self.tick += 1;
    }
    /// Bring `around`, `wanting` and `vacant` up to date after the moves of the
    /// last step, touching only the cells next to them.
    fn update(&mut self) {
        let moved = std::mem::take(&mut self.moved);
        for &(from, to) in &moved {
            let one = u8::from(self.cells[to as usize] == 1);
            for cell in self.grid.neighbors(from).unwrap() {
                let [ones, occupied] = &mut self.around[cell as usize];
                *ones -= one;
                *occupied -= 1;
            }
            for cell in self.grid.neighbors(to).unwrap() {
                let [ones, occupied] = &mut self.around[cell as usize];
                *ones += one;
                *occupied += 1;
            }
        }
        let wants = |model: &Self, pos: u32| {
            let (same, occupied) = model.tallied(&model.around, pos);
            model.unhappy(same, occupied)
        };
        let mut wanting = std::mem::take(&mut self.wanting);
        wanting.retain(|&id| {
            let keep = wants(self, self.positions[id as usize]);
            if !keep {
                self.proposals[id as usize] = NONE;
            }
            keep
        });
        for &(from, to) in &moved {
            for near in [from, to] {
                for cell in self.grid.neighbors(near).unwrap() {
                    if self.cells[cell as usize] == 0 || !wants(self, cell) {
                        continue;
                    }
                    let id = self.winners[cell as usize];
                    // Agents already listed still hold their last proposal.
                    if self.proposals[id as usize] == NONE {
                        self.proposals[id as usize] = cell;
                        wanting.push(id);
                    }
                }
            }
        }
        self.wanting = wanting;
        // Above the starting limit, so that a model near it does not switch back
        // and forth.
        if self.wanting.len() > self.track_limit() * 3 / 2 {
            self.untrack();
        } else if !moved.is_empty() {
            if moved.len() <= self.cells.len() / MERGE_SHARE {
                self.merge_vacant(&moved);
            } else {
                self.list_all_vacant();
            }
        }
        self.moved = moved;
    }
    /// Replace the filled cells in `vacant` by the abandoned ones, in cell order.
    fn merge_vacant(&mut self, moved: &[(u32, u32)]) {
        let mut changes: Vec<_> = moved
            .iter()
            .flat_map(|&(from, to)| [(from, true), (to, false)])
            .collect();
        changes.sort_unstable();
        self.spare.clear();
        self.spare.reserve_exact(self.vacant.len());
        let mut rest = &self.vacant[..];
        for (cell, empty) in changes {
            let (before, after) = rest.split_at(rest.partition_point(|&v| v < cell));
            self.spare.extend_from_slice(before);
            rest = after;
            if empty {
                self.spare.push(cell);
            } else {
                rest = &rest[1..];
            }
        }
        self.spare.extend_from_slice(rest);
        std::mem::swap(&mut self.vacant, &mut self.spare);
    }
    fn prepare(&mut self) {
        if self.tracked {
            self.update();
        }
        if !self.tracked {
            self.recount();
        }
    }
    /// Forget what is known about the last step, so that the next one scans
    /// every agent.
    fn untrack(&mut self) {
        if self.tracked {
            self.tracked = false;
            self.winners.fill(NONE);
        }
    }
    /// Derive `around` and `vacant` from the cells alone.
    fn recount(&mut self) {
        self.untrack();
        let mut around = std::mem::take(&mut self.around);
        self.count_neighbors(&mut around);
        self.around = around;
        self.list_all_vacant();
    }
    fn list_all_vacant(&mut self) {
        // Agents never leave the grid, so the number of empty cells is fixed.
        self.vacant
            .resize(self.cells.len() - self.positions.len(), 0);
        #[cfg(feature = "parallel")]
        if self.threaded() {
            use rayon::prelude::*;
            let mut rest = &mut self.vacant[..];
            let mut tasks = Vec::with_capacity(self.cells.len().div_ceil(CHUNK));
            for (first, cells) in (0..).step_by(CHUNK).zip(self.cells.chunks(CHUNK)) {
                let empty = cells.iter().filter(|&&cell| cell == 0).count();
                let (out, tail) = rest.split_at_mut(empty);
                rest = tail;
                tasks.push((first, cells, out));
            }
            tasks
                .into_par_iter()
                .for_each(|(first, cells, out)| list_vacant(cells, first, out));
            return;
        }
        list_vacant(&self.cells, 0, &mut self.vacant);
    }
    fn advance(&mut self, trace: bool) -> Vec<Decision> {
        self.prepare();
        self.propose_all();
        self.resolve();
        let mut history = Vec::new();
        if trace {
            for (i, &from) in self.positions.iter().enumerate() {
                let (same, occupied) = self.counts(from);
                let to = self.proposals[i];
                history.push(Decision {
                    id: i as u32,
                    from,
                    same,
                    occupied,
                    unhappy: self.unhappy(same, occupied),
                    target: (to != NONE).then_some(to),
                    moved: to != NONE && self.winners[to as usize] == i as u32,
                });
            }
        }
        self.apply();
        history
    }
    /// Measure phases separately. Intended for diagnosis, not throughput timing.
    #[cfg(feature = "profiling")]
    pub fn step_profiled(&mut self) -> [std::time::Duration; 4] {
        use std::time::Instant;
        let start = Instant::now();
        self.prepare();
        let prepare = start.elapsed();
        let start = Instant::now();
        self.propose_all();
        let propose = start.elapsed();
        let start = Instant::now();
        self.resolve();
        let resolve = start.elapsed();
        let start = Instant::now();
        self.apply();
        [prepare, propose, resolve, start.elapsed()]
    }
    pub fn step_traced(&mut self) -> Vec<Decision> {
        self.advance(true)
    }
    pub fn first_divergence(
        &self,
        other_threshold: u8,
        steps: u32,
    ) -> Result<Option<(u64, Decision, Decision)>, &'static str> {
        if other_threshold > 100 {
            return Err("invalid threshold");
        }
        let mut a = self.clone();
        let mut b = self.clone();
        b.threshold = other_threshold;
        b.untrack();
        for _ in 0..steps {
            let lhs = a.step_traced();
            let rhs = b.step_traced();
            if let Some((l, r)) = lhs.into_iter().zip(rhs).find(|(l, r)| l != r) {
                return Ok(Some((a.tick, l, r)));
            }
        }
        Ok(None)
    }
}
impl Model for Schelling {
    type Output = Stats;
    fn step(&mut self) {
        self.advance(false);
    }
    fn observe(&self) -> Stats {
        let (mut sum, mut count, mut unhappy) = (0.0, 0u32, 0u32);
        let mut around = Vec::new();
        self.count_neighbors(&mut around);
        for &pos in &self.positions {
            let (s, n) = self.tallied(&around, pos);
            unhappy += u32::from(self.unhappy(s, n));
            if n > 0 {
                sum += s as f64 / n as f64;
                count += 1;
            }
        }
        Stats {
            tick: self.tick,
            moves: self.moves,
            unhappy_count: unhappy,
            population: self.positions.len() as u32,
            same_neighbor_share: (count > 0).then_some(sum / count as f64),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn conflict_and_threshold() {
        let mut m = Schelling::from_cells(3, 3, vec![1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17).unwrap();
        assert_eq!(m.observe().unhappy_count, 2);
        assert_eq!(m.first_divergence(20, 10).unwrap().unwrap().1.id, 0);
        m.threshold = 20;
        m.untrack();
        m.step();
        assert_eq!(m.moves, 0);
        m.threshold = 30;
        m.untrack();
        m.proposals[..2].fill(6);
        m.resolve();
        m.apply();
        assert_eq!(m.moves, 1);
        assert_eq!(m.cells[6], 1);
        assert_eq!(m.cells.iter().filter(|&&g| g == 1).count(), 2);
    }
    #[test]
    fn vacancies_in_cell_order() {
        for (cells, expected) in [
            (vec![0, 1, 2, 0, 1], vec![7, 10]),
            (vec![1, 0, 0], vec![8, 9]),
            (vec![0, 0], vec![7, 8]),
            (vec![1, 2], vec![]),
        ] {
            let mut out = vec![NONE; expected.len()];
            list_vacant(&cells, 7, &mut out);
            assert_eq!(out, expected);
        }
    }
    /// Everything a tracked step keeps must equal what a full scan derives.
    fn check_tracked(m: &Schelling) {
        let mut updated = m.clone();
        updated.update();
        if !updated.tracked {
            return;
        }
        let mut scanned = m.clone();
        scanned.recount();
        assert_eq!(updated.around, scanned.around);
        assert_eq!(updated.vacant, scanned.vacant);
        let mut occupants = vec![NONE; m.cells.len()];
        let mut unhappy = Vec::new();
        for (id, &pos) in (0..).zip(&m.positions) {
            occupants[pos as usize] = id;
            let (same, occupied) = m.counts(pos);
            if m.unhappy(same, occupied) {
                unhappy.push(id);
            }
        }
        assert_eq!(updated.winners, occupants);
        for (id, &proposal) in (0..).zip(&updated.proposals) {
            assert_eq!(proposal != NONE, unhappy.binary_search(&id).is_ok());
        }
        updated.wanting.sort_unstable();
        assert_eq!(updated.wanting, unhappy);
    }
    #[test]
    fn tracked_steps_match_full_scans() {
        // Tracked steps that merged or relisted the vacant cells, and switches
        // back to full scans.
        let (mut merged, mut listed, mut left) = (0, 0, 0);
        for (width, height) in [(3, 3), (3, 40), (40, 3), (31, 33), (64, 64)] {
            for density in [30, 80, 97] {
                for threshold in [20, 40, 50, 60] {
                    for seed in 0..2 {
                        let mut m =
                            Schelling::new(width, height, density, threshold, seed).unwrap();
                        let mut full = m.clone();
                        for _ in 0..40 {
                            let before = m.tracked;
                            if before {
                                check_tracked(&m);
                                match m.moved.len() {
                                    0 => {}
                                    n if n <= m.cells.len() / MERGE_SHARE => merged += 1,
                                    _ => listed += 1,
                                }
                            }
                            m.step();
                            left += u32::from(before && !m.tracked);
                            full.untrack();
                            full.step();
                            assert_eq!(m.positions, full.positions);
                            assert_eq!(m.cells, full.cells);
                            assert_eq!(m.moves, full.moves);
                        }
                        assert_eq!(m.observe(), full.observe());
                    }
                }
            }
        }
        assert!(
            merged > 0 && listed > 0 && left > 0,
            "{merged} {listed} {left}"
        );
    }
    #[test]
    fn isolated_and_full() {
        let mut m = Schelling::from_cells(3, 3, vec![1, 0, 0, 0, 0, 0, 0, 0, 0], 100, 0).unwrap();
        assert_eq!(m.run(3).same_neighbor_share, None);
        assert_eq!(m.observe().unhappy_count, 0);
        assert_eq!(Schelling::new(4, 3, 100, 100, 0).unwrap().run(3).moves, 0);
    }
    #[test]
    fn conserve_and_replay() {
        for seed in 0..12 {
            let mut m = Schelling::new(19, 13, 75, 55, seed).unwrap();
            let mut traced = m.clone();
            let mut original = m.cells.clone();
            original.sort_unstable();
            for _ in 0..25 {
                m.step();
                traced.step_traced();
                assert_eq!(m.positions, traced.positions);
                let mut cells = m.cells.clone();
                cells.sort_unstable();
                assert_eq!(cells, original);
                let mut ids = m.positions.clone();
                ids.sort_unstable();
                ids.dedup();
                assert_eq!(ids.len(), m.positions.len());
                assert!(ids.iter().all(|&idx| m.cells[idx as usize] != 0));
            }
        }
    }
    #[cfg(feature = "parallel")]
    #[test]
    fn invariant_across_threads() {
        let start = Schelling::new(727, 723, 80, 46, u64::MAX).unwrap();
        assert!(start.cells.len() >= PARALLEL_CELLS);
        let mut serial = start.clone();
        serial.run(4);
        for workers in [1, 2, 4] {
            let mut p = start.clone();
            p.set_parallel(true);
            rayon::ThreadPoolBuilder::new()
                .num_threads(workers)
                .build()
                .unwrap()
                .install(|| p.run(4));
            assert_eq!(serial.positions, p.positions);
            assert_eq!(serial.cells, p.cells);
        }
    }
}
