use abmseed_core::{Grid, Model, RandomStream, draw, sample};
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
    winners: Vec<u32>,
    /// `[group 1, occupied]` neighbor counts per cell, rebuilt every step.
    around: Vec<[u8; 2]>,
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
    /// Fill `out` with the intended moves of the agents from `first` on.
    fn propose(&self, first: usize, out: &mut [u32]) {
        let random = RandomStream::new(self.seed, self.tick, 2);
        let vacant = &self.vacant[..];
        for ((id, out), &pos) in (first..).zip(out).zip(&self.positions[first..]) {
            let (s, n) = self.tallied(&self.around, pos);
            *out = if !self.unhappy(s, n) || vacant.is_empty() {
                NONE
            } else {
                vacant[random.sample(id as u32, vacant.len() as u32) as usize]
            };
        }
    }
    /// Fill `proposals` with every agent's intended move.
    fn propose_all(&mut self) {
        let mut proposals = std::mem::take(&mut self.proposals);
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
    fn priority(&self, id: u32) -> (u64, std::cmp::Reverse<u32>) {
        (draw(self.seed, self.tick, id, 3), std::cmp::Reverse(id))
    }
    fn resolve(&mut self) {
        for (id, &target) in self.proposals.iter().enumerate() {
            if target == NONE {
                continue;
            }
            let incumbent = self.winners[target as usize];
            if incumbent == NONE || self.priority(id as u32) > self.priority(incumbent) {
                self.winners[target as usize] = id as u32;
            }
        }
    }
    fn apply(&mut self) {
        self.moves = 0;
        for (id, (&target, from)) in self.proposals.iter().zip(&mut self.positions).enumerate() {
            if target != NONE && self.winners[target as usize] == id as u32 {
                self.cells.swap(*from as usize, target as usize);
                *from = target;
                self.moves += 1;
                self.winners[target as usize] = NONE;
            }
        }
        self.tick += 1;
    }
    fn prepare(&mut self) {
        let mut around = std::mem::take(&mut self.around);
        self.count_neighbors(&mut around);
        self.around = around;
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
        m.step();
        assert_eq!(m.moves, 0);
        m.threshold = 30;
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
