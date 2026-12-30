//! Stochastic SIR / SIRS epidemic on a periodic grid with the Moore neighborhood.
use crate::{MAX_CELLS, unit_interval};
use abmseed_core::{Grid, Model, RandomStream, sample};
use serde::Serialize;

/// Random streams: state transitions and initial placement.
const STREAM: u32 = 21;
const INIT_STREAM: u32 = 121;
const SUSCEPTIBLE: u8 = 0;
const INFECTED: u8 = 1;
const RECOVERED: u8 = 2;

#[derive(Debug, Clone)]
pub struct Epidemic {
    grid: Grid,
    states: Vec<u8>,
    next: Vec<u8>,
    /// Probability of infection given `k` infected neighbors.
    risk: [f64; 9],
    recovery: f64,
    waning: f64,
    new_infections: u32,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct EpidemicStats {
    pub tick: u64,
    pub susceptible: u32,
    pub infected: u32,
    pub recovered: u32,
    /// People infected in the latest step.
    pub new_infections: u32,
}

impl Epidemic {
    /// `initial` people chosen by the seed start infected. `infection` is the
    /// chance of catching the disease from one infected neighbor in one step,
    /// `recovery` the chance of recovering, and `waning` the chance of losing
    /// immunity (0 gives SIR).
    pub fn new(
        width: u32,
        height: u32,
        initial: u32,
        infection: f64,
        recovery: f64,
        waning: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS || initial > grid.area() {
            return Err("grid or initial count out of range");
        }
        let n = grid.area();
        let mut cells: Vec<u32> = (0..n).collect();
        let mut states = vec![SUSCEPTIBLE; n as usize];
        for i in 0..initial {
            let j = i + sample(seed, 0, i, INIT_STREAM, n - i);
            cells.swap(i as usize, j as usize);
            states[cells[i as usize] as usize] = INFECTED;
        }
        Self::from_states(width, height, states, infection, recovery, waning, seed)
    }
    /// States are 0 (susceptible), 1 (infected) or 2 (recovered) in row-major order.
    pub fn from_states(
        width: u32,
        height: u32,
        states: Vec<u8>,
        infection: f64,
        recovery: f64,
        waning: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS
            || states.len() != grid.area() as usize
            || states.iter().any(|&s| s > RECOVERED)
        {
            return Err("invalid state data");
        }
        if ![infection, recovery, waning]
            .iter()
            .all(|p| (0.0..=1.0).contains(p))
        {
            return Err("rates must be probabilities");
        }
        // Repeated multiplication, not powi, keeps results identical everywhere.
        let mut escape = 1.0;
        let risk = std::array::from_fn(|_| {
            let risk = 1.0 - escape;
            escape *= 1.0 - infection;
            risk
        });
        Ok(Self {
            grid,
            next: states.clone(),
            states,
            risk,
            recovery,
            waning,
            new_infections: 0,
            seed,
            tick: 0,
        })
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.grid.width(), self.grid.height())
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.states
    }
}

impl Model for Epidemic {
    type Output = EpidemicStats;
    /// All cells update at once from the states at the start of the step.
    fn step(&mut self) {
        let random = RandomStream::new(self.seed, self.tick, STREAM);
        let mut infections = 0;
        for (cell, out) in self.next.iter_mut().enumerate() {
            let cell = cell as u32;
            let state = self.states[cell as usize];
            let probability = match state {
                SUSCEPTIBLE => {
                    let neighbors = self.grid.neighbors(cell).expect("cell is on the grid");
                    let infected = neighbors
                        .iter()
                        .filter(|&&n| self.states[n as usize] == INFECTED)
                        .count();
                    self.risk[infected]
                }
                INFECTED => self.recovery,
                _ => self.waning,
            };
            let changes = probability > 0.0 && unit_interval(random.draw(cell)) < probability;
            *out = if changes { (state + 1) % 3 } else { state };
            infections += u32::from(changes && state == SUSCEPTIBLE);
        }
        std::mem::swap(&mut self.next, &mut self.states);
        self.new_infections = infections;
        self.tick += 1;
    }
    fn observe(&self) -> EpidemicStats {
        let mut counts = [0_u32; 3];
        for &state in &self.states {
            counts[usize::from(state)] += 1;
        }
        EpidemicStats {
            tick: self.tick,
            susceptible: counts[0],
            infected: counts[1],
            recovered: counts[2],
            new_infections: self.new_infections,
        }
    }
}
