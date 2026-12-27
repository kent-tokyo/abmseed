//! The spatial prisoner's dilemma of Nowak and May on a periodic grid.
use crate::MAX_CELLS;
use abmseed_core::{Grid, Model, sample};
use serde::Serialize;

/// Random stream for the initial strategies.
const INIT_STREAM: u32 = 28;
const COOPERATE: u8 = 0;
const DEFECT: u8 = 1;

#[derive(Debug, Clone)]
pub struct SpatialDilemma {
    grid: Grid,
    /// Payoff for defecting against a cooperator, in percent of the payoff
    /// for mutual cooperation.
    temptation: u32,
    strategies: Vec<u8>,
    scores: Vec<u32>,
    changed: u32,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct DilemmaStats {
    pub tick: u64,
    pub cooperators: u32,
    pub share: f64,
    /// Sites that changed strategy in the latest step.
    pub changed: u32,
}

impl SpatialDilemma {
    /// `cooperators` percent of the sites, chosen by the seed, cooperate.
    /// `temptation` is 100 times Nowak and May's `b`.
    pub fn new(
        width: u32,
        height: u32,
        cooperators: u8,
        temptation: u32,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS || cooperators > 100 {
            return Err("grid or percentage out of range");
        }
        let strategies = (0..grid.area())
            .map(|i| u8::from(sample(seed, 0, i, INIT_STREAM, 100) >= u32::from(cooperators)))
            .collect();
        Self::from_strategies(width, height, strategies, temptation)
    }
    /// Strategies are 0 (cooperate) or 1 (defect) in row-major order.
    pub fn from_strategies(
        width: u32,
        height: u32,
        strategies: Vec<u8>,
        temptation: u32,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS
            || strategies.len() != grid.area() as usize
            || strategies.iter().any(|&s| s > DEFECT)
        {
            return Err("invalid strategy data");
        }
        if !(100..=1000).contains(&temptation) {
            return Err("temptation must be 100 to 1000 percent");
        }
        Ok(Self {
            grid,
            temptation,
            scores: vec![0; strategies.len()],
            strategies,
            changed: 0,
            tick: 0,
        })
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.grid.width(), self.grid.height())
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.strategies
    }
}

impl Model for SpatialDilemma {
    type Output = DilemmaStats;
    /// Every site plays its eight neighbors and itself, then all sites copy
    /// the best-scoring strategy around them at once. A tie between the best
    /// cooperator and the best defector keeps the site's own strategy.
    fn step(&mut self) {
        let neighbors = |cell| self.grid.neighbors(cell).expect("cell is on the grid");
        for (cell, score) in self.scores.iter_mut().enumerate() {
            let cell = cell as u32;
            let cooperating = neighbors(cell)
                .into_iter()
                .chain([cell])
                .filter(|&n| self.strategies[n as usize] == COOPERATE)
                .count() as u32;
            let pay = if self.strategies[cell as usize] == COOPERATE {
                100
            } else {
                self.temptation
            };
            *score = cooperating * pay;
        }
        let mut next = self.strategies.clone();
        self.changed = 0;
        for (cell, out) in next.iter_mut().enumerate() {
            let mut best = [None; 2];
            for n in neighbors(cell as u32).into_iter().chain([cell as u32]) {
                let kind = usize::from(self.strategies[n as usize]);
                best[kind] = best[kind].max(Some(self.scores[n as usize]));
            }
            if best[0] > best[1] {
                *out = COOPERATE;
            } else if best[1] > best[0] {
                *out = DEFECT;
            }
            self.changed += u32::from(*out != self.strategies[cell]);
        }
        self.strategies = next;
        self.tick += 1;
    }
    fn observe(&self) -> DilemmaStats {
        let cooperators = self.strategies.iter().filter(|&&s| s == COOPERATE).count() as u32;
        DilemmaStats {
            tick: self.tick,
            cooperators,
            share: f64::from(cooperators) / f64::from(self.grid.area()),
            changed: self.changed,
        }
    }
}
