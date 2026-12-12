use abmseed::{Grid, Model, draw, sample};
use serde::Serialize;

const NONE: u32 = u32::MAX;
const MAX_CELLS: u32 = 4_194_304;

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
    moves: u32,
    #[cfg(feature = "parallel")]
    parallel: bool,
}

impl Schelling {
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
    #[cfg(feature = "parallel")]
    pub fn set_parallel(&mut self, enabled: bool) {
        self.parallel = enabled;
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
    fn unhappy(&self, same: u32, occupied: u32) -> bool {
        100 * same < u32::from(self.threshold) * occupied
    }
    fn wants_move(&self, id: usize) -> bool {
        let (same, occupied) = self.counts(self.positions[id]);
        self.unhappy(same, occupied) && !self.vacant.is_empty()
    }
    fn propose(&self, id: usize) -> u32 {
        if !self.wants_move(id) {
            return NONE;
        }
        self.vacant[sample(self.seed, self.tick, id as u32, 2, self.vacant.len() as u32) as usize]
    }
    fn resolve(&mut self) {
        self.resolve_with(|town, id| draw(town.seed, town.tick, id, 3));
    }
    fn resolve_with(&mut self, priority: impl Fn(&Self, u32) -> u64) {
        let rank = |town: &Self, id| (priority(town, id), std::cmp::Reverse(id));
        for (id, &target) in self.proposals.iter().enumerate() {
            if target == NONE {
                continue;
            }
            let id = id as u32;
            let incumbent = self.winners[target as usize];
            if incumbent == NONE || rank(self, id) > rank(self, incumbent) {
                self.winners[target as usize] = id;
            }
        }
    }
    /// Advance from recorded vacancy indices and tie-break draws in stable agent order.
    ///
    /// Indices refer to the row-major vacancies before this step. When the grid
    /// has no vacancies, supply zero for every agent.
    #[cfg(feature = "external-scheduler")]
    pub fn step_with_draws(
        &mut self,
        vacancy_indices: &[u32],
        priorities: &[u64],
    ) -> Result<(), &'static str> {
        let population = self.positions.len();
        if vacancy_indices.len() != population || priorities.len() != population {
            return Err("expected one vacancy index and priority per agent");
        }
        self.prepare();
        let bound = self.vacant.len().max(1);
        if vacancy_indices.iter().any(|&index| index as usize >= bound) {
            return Err("vacancy index is out of range");
        }
        for (id, &choice) in vacancy_indices.iter().enumerate() {
            self.proposals[id] = if self.wants_move(id) {
                self.vacant[choice as usize]
            } else {
                NONE
            };
        }
        self.resolve_with(|_, id| priorities[id as usize]);
        self.apply();
        Ok(())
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
        self.vacant.clear();
        #[cfg(feature = "parallel")]
        if self.parallel && self.cells.len() >= 65_536 {
            use rayon::prelude::*;
            let chunks: Vec<Vec<u32>> = self
                .cells
                .par_chunks(8192)
                .enumerate()
                .map(|(chunk, cells)| {
                    cells
                        .iter()
                        .enumerate()
                        .filter_map(|(offset, &cell)| {
                            (cell == 0).then_some((chunk * 8192 + offset) as u32)
                        })
                        .collect()
                })
                .collect();
            self.vacant.extend(chunks.into_iter().flatten());
            return;
        }
        self.vacant.extend(
            self.cells
                .iter()
                .enumerate()
                .filter_map(|(i, &cell)| (cell == 0).then_some(i as u32)),
        );
    }
    fn advance(&mut self, trace: bool) -> Vec<Decision> {
        self.prepare();
        let mut proposals = std::mem::take(&mut self.proposals);
        let propose = |(id, out): (usize, &mut u32)| *out = self.propose(id);
        #[cfg(feature = "parallel")]
        if self.parallel {
            use rayon::prelude::*;
            proposals.par_iter_mut().enumerate().for_each(propose);
        } else {
            proposals.iter_mut().enumerate().for_each(propose);
        }
        #[cfg(not(feature = "parallel"))]
        proposals.iter_mut().enumerate().for_each(propose);
        self.proposals = proposals;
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
        let mut proposals = std::mem::take(&mut self.proposals);
        let propose = |(id, out): (usize, &mut u32)| *out = self.propose(id);
        #[cfg(feature = "parallel")]
        if self.parallel {
            use rayon::prelude::*;
            proposals.par_iter_mut().enumerate().for_each(propose);
        } else {
            proposals.iter_mut().enumerate().for_each(propose);
        }
        #[cfg(not(feature = "parallel"))]
        proposals.iter_mut().enumerate().for_each(propose);
        self.proposals = proposals;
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
        for &pos in &self.positions {
            let (s, n) = self.counts(pos);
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
            same_neighbor_share: (count > 0).then(|| sum / count as f64),
        }
    }
}

/// Adapter for comparing external schedulers using identical model operations.
#[cfg(feature = "external-scheduler")]
pub struct ScheduledTown {
    town: Schelling,
    pending: usize,
}
#[cfg(feature = "external-scheduler")]
impl ScheduledTown {
    pub fn new(town: Schelling) -> Self {
        Self { town, pending: 0 }
    }
    pub fn town(&self) -> &Schelling {
        &self.town
    }
    pub fn population(&self) -> usize {
        self.town.positions.len()
    }
    pub fn begin(&mut self) {
        self.begin_with_checks::<true>();
    }
    pub fn activate(&mut self, id: usize) {
        self.activate_with_checks::<true>(id);
    }
    pub fn finish(&mut self) {
        self.finish_with_checks::<true>();
    }
    fn begin_with_checks<const CHECK: bool>(&mut self) {
        if CHECK {
            assert_eq!(self.pending, 0);
        }
        self.town.prepare();
        if CHECK {
            self.pending = self.population();
            // Valid cell IDs and NONE never equal the unscheduled sentinel.
            self.town.proposals.fill(NONE - 1);
        }
    }
    fn activate_with_checks<const CHECK: bool>(&mut self, id: usize) {
        if CHECK {
            assert_eq!(self.town.proposals[id], NONE - 1, "duplicate activation");
        }
        self.town.proposals[id] = self.town.propose(id);
        if CHECK {
            self.pending -= 1;
        }
    }
    fn finish_with_checks<const CHECK: bool>(&mut self) {
        if CHECK {
            assert_eq!(self.pending, 0, "missing activation");
        }
        self.town.resolve();
        self.town.apply();
    }

    /// Starts a benchmark step. With checks disabled, the benchmark caller
    /// must schedule each agent exactly once before finishing the step.
    #[cfg(feature = "profiling")]
    #[doc(hidden)]
    pub fn begin_measured<const CHECK: bool>(&mut self) {
        self.begin_with_checks::<CHECK>();
    }
    #[cfg(feature = "profiling")]
    #[doc(hidden)]
    pub fn activate_measured<const CHECK: bool>(&mut self, id: usize) {
        self.activate_with_checks::<CHECK>(id);
    }
    #[cfg(feature = "profiling")]
    #[doc(hidden)]
    pub fn finish_measured<const CHECK: bool>(&mut self) {
        self.finish_with_checks::<CHECK>();
    }
}
#[cfg(all(test, feature = "external-scheduler"))]
#[test]
fn recorded_draws_reject_invalid_inputs_before_advancing() {
    let cells = vec![1, 1, 2, 2, 2, 2, 0, 0, 0];
    let mut town = Schelling::from_cells(3, 3, cells.clone(), 30, 17).unwrap();
    assert!(town.step_with_draws(&[0; 5], &[0; 6]).is_err());
    assert!(town.step_with_draws(&[3, 0, 0, 0, 0, 0], &[0; 6]).is_err());
    assert_eq!(town.observe().tick, 0);
    assert_eq!(town.snapshot(), cells);
    town.step_with_draws(&[0; 6], &[5, 9, 0, 0, 0, 0]).unwrap();
    assert_eq!(town.agent_positions(), [0, 6, 2, 3, 4, 5]);
}

#[cfg(all(test, feature = "external-scheduler"))]
#[test]
fn activation_order_does_not_change_state() {
    let mut native = Schelling::new(11, 9, 80, 45, 17).unwrap();
    let mut adapter = ScheduledTown::new(native.clone());
    for _ in 0..100 {
        native.step();
        adapter.begin();
        for id in (0..adapter.population()).rev() {
            adapter.activate(id);
        }
        adapter.finish();
        assert_eq!(native.positions, adapter.town().positions);
        assert_eq!(native.snapshot(), adapter.town().snapshot());
    }
}

#[cfg(all(test, feature = "external-scheduler"))]
#[test]
#[should_panic(expected = "duplicate activation")]
fn scheduler_detects_duplicate_activation() {
    let mut adapter = ScheduledTown::new(Schelling::new(4, 4, 80, 40, 17).unwrap());
    adapter.begin();
    adapter.activate(0);
    adapter.activate(0);
}

#[cfg(all(test, feature = "external-scheduler"))]
#[test]
#[should_panic(expected = "missing activation")]
fn scheduler_detects_missing_activation() {
    let mut adapter = ScheduledTown::new(Schelling::new(4, 4, 80, 40, 17).unwrap());
    adapter.begin();
    adapter.finish();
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
        let start = Schelling::new(41, 32, 80, 46, u64::MAX).unwrap();
        let mut serial = start.clone();
        serial.run(20);
        for workers in [1, 2, 4] {
            let mut p = start.clone();
            p.set_parallel(true);
            rayon::ThreadPoolBuilder::new()
                .num_threads(workers)
                .build()
                .unwrap()
                .install(|| p.run(20));
            assert_eq!(serial.positions, p.positions);
            assert_eq!(serial.cells, p.cells);
        }
    }
}
