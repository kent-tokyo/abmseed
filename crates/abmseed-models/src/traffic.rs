//! Nagel-Schreckenberg traffic on a single-lane ring road.
use crate::MAX_CELLS;
use abmseed_core::{Model, RandomStream, sample};
use serde::Serialize;

/// Random stream for the dawdling decision.
const STREAM: u32 = 15;
/// Random stream used to place the cars.
const INIT_STREAM: u32 = 115;

#[derive(Debug, Clone)]
pub struct Traffic {
    length: u32,
    max_speed: u32,
    /// Chance in percent that a car slows down by one in a step.
    slowdown: u8,
    /// Cells of the cars, in driving order around the ring.
    positions: Vec<u32>,
    speeds: Vec<u32>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct TrafficStats {
    pub tick: u64,
    pub cars: u32,
    pub mean_speed: f64,
    /// Cells travelled per step, per road cell.
    pub flow: f64,
    pub stopped: u32,
}

impl Traffic {
    /// Cars start at rest in distinct cells chosen by the seed.
    pub fn new(
        length: u32,
        cars: u32,
        max_speed: u32,
        slowdown: u8,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if !(2..=MAX_CELLS).contains(&length) || cars == 0 || cars > length {
            return Err("cars must be between 1 and the road length");
        }
        if !(1..=1000).contains(&max_speed) || slowdown > 100 {
            return Err("invalid speed or slowdown percentage");
        }
        let mut cells: Vec<u32> = (0..length).collect();
        for i in 0..cars {
            let j = i + sample(seed, 0, i, INIT_STREAM, length - i);
            cells.swap(i as usize, j as usize);
        }
        cells.truncate(cars as usize);
        cells.sort_unstable();
        Ok(Self {
            length,
            max_speed,
            slowdown,
            speeds: vec![0; cells.len()],
            positions: cells,
            seed,
            tick: 0,
        })
    }
    pub fn length(&self) -> u32 {
        self.length
    }
    pub fn positions(&self) -> &[u32] {
        &self.positions
    }
    pub fn speeds(&self) -> &[u32] {
        &self.speeds
    }
}

impl Model for Traffic {
    type Output = TrafficStats;
    fn step(&mut self) {
        let n = self.positions.len();
        let first = self.positions[0];
        let random = RandomStream::new(self.seed, self.tick, STREAM);
        for i in 0..n {
            // Positions are updated in place, so the last car must see the
            // position that the first car had at the start of the step.
            let ahead = if i + 1 == n {
                first
            } else {
                self.positions[i + 1]
            };
            let gap = if n == 1 {
                self.length - 1
            } else {
                (ahead + self.length - self.positions[i] - 1) % self.length
            };
            let mut speed = (self.speeds[i] + 1).min(self.max_speed).min(gap);
            if speed > 0 && random.sample(i as u32, 100) < u32::from(self.slowdown) {
                speed -= 1;
            }
            self.speeds[i] = speed;
            self.positions[i] = (self.positions[i] + speed) % self.length;
        }
        self.tick += 1;
    }
    fn observe(&self) -> TrafficStats {
        let total: u64 = self.speeds.iter().map(|&v| u64::from(v)).sum();
        TrafficStats {
            tick: self.tick,
            cars: self.speeds.len() as u32,
            mean_speed: total as f64 / self.speeds.len() as f64,
            flow: total as f64 / f64::from(self.length),
            stopped: self.speeds.iter().filter(|&&v| v == 0).count() as u32,
        }
    }
}
