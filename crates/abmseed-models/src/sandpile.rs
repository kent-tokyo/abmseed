//! The abelian sandpile of Bak, Tang and Wiesenfeld with open boundaries.
use crate::MAX_CELLS;
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random stream used to choose where the next grain falls.
const STREAM: u32 = 20;

#[derive(Debug, Clone)]
pub struct Sandpile {
    width: u32,
    height: u32,
    heights: Vec<u32>,
    /// Tick of the latest avalanche that toppled each cell.
    visited: Vec<u64>,
    grains: u64,
    lost: u64,
    avalanche: u64,
    area: u32,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct SandpileStats {
    pub tick: u64,
    /// Grains on the table.
    pub grains: u64,
    /// Grains that fell off the edges so far.
    pub lost: u64,
    /// Topplings caused by the latest grain.
    pub avalanche: u64,
    /// Distinct cells that toppled in the latest avalanche.
    pub area: u32,
}

impl Sandpile {
    /// An empty table.
    pub fn new(width: u32, height: u32, seed: u64) -> Result<Self, &'static str> {
        let n = match width.checked_mul(height) {
            Some(n) if width >= 1 && height >= 1 && n <= MAX_CELLS => n,
            _ => return Err("grid out of range"),
        };
        Self::from_heights(width, height, vec![0; n as usize], seed)
    }
    /// Stable heights (0 to 3) in row-major order.
    pub fn from_heights(
        width: u32,
        height: u32,
        heights: Vec<u8>,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let n = match width.checked_mul(height) {
            Some(n) if width >= 1 && height >= 1 && n <= MAX_CELLS => n,
            _ => return Err("grid out of range"),
        };
        if heights.len() != n as usize || heights.iter().any(|&h| h > 3) {
            return Err("heights must be 0 to 3, one per cell");
        }
        Ok(Self {
            width,
            height,
            grains: heights.iter().map(|&h| u64::from(h)).sum(),
            heights: heights.into_iter().map(u32::from).collect(),
            visited: vec![0; n as usize],
            lost: 0,
            avalanche: 0,
            area: 0,
            seed,
            tick: 0,
        })
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
    /// Heights in row-major order.
    pub fn snapshot(&self) -> Vec<u8> {
        self.heights.iter().map(|&h| h as u8).collect()
    }
    /// Drop one grain on `cell` and topple until stable. Counts as one step.
    pub fn add_grain(&mut self, cell: u32) -> Result<(), &'static str> {
        if cell as usize >= self.heights.len() {
            return Err("cell out of range");
        }
        self.drop_grain(cell);
        Ok(())
    }
    fn drop_grain(&mut self, cell: u32) {
        self.tick += 1;
        self.avalanche = 0;
        self.area = 0;
        self.grains += 1;
        self.heights[cell as usize] += 1;
        let (w, h) = (self.width, self.height);
        let mut unstable = vec![cell];
        while let Some(cell) = unstable.pop() {
            let c = cell as usize;
            let times = self.heights[c] / 4;
            if times == 0 {
                continue;
            }
            self.heights[c] -= 4 * times;
            self.avalanche += u64::from(times);
            if self.visited[c] != self.tick {
                self.visited[c] = self.tick;
                self.area += 1;
            }
            let (x, y) = (cell % w, cell / w);
            let neighbors = [
                (x > 0).then(|| cell - 1),
                (x + 1 < w).then(|| cell + 1),
                (y > 0).then(|| cell - w),
                (y + 1 < h).then(|| cell + w),
            ];
            for neighbor in neighbors {
                match neighbor {
                    Some(other) => {
                        self.heights[other as usize] += times;
                        if self.heights[other as usize] >= 4 {
                            unstable.push(other);
                        }
                    }
                    None => {
                        self.lost += u64::from(times);
                        self.grains -= u64::from(times);
                    }
                }
            }
        }
    }
}

impl Model for Sandpile {
    type Output = SandpileStats;
    fn step(&mut self) {
        let cell = sample(self.seed, self.tick, 0, STREAM, self.heights.len() as u32);
        self.drop_grain(cell);
    }
    fn observe(&self) -> SandpileStats {
        SandpileStats {
            tick: self.tick,
            grains: self.grains,
            lost: self.lost,
            avalanche: self.avalanche,
            area: self.area,
        }
    }
}
