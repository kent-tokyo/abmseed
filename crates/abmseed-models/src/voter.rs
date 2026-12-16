//! Synchronous voter model on a periodic grid with the Moore neighborhood.
use abmseed::{Grid, Model, sample};
use serde::Serialize;

/// Random stream used to choose the neighbor each agent copies.
const STREAM: u32 = 11;
/// Random stream used to place the initial opinions.
const INIT_STREAM: u32 = 111;
use crate::MAX_CELLS;

#[derive(Debug, Clone)]
pub struct Voter {
    grid: Grid,
    opinions: Vec<u8>,
    next: Vec<u8>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct VoterStats {
    pub tick: u64,
    /// Agents holding opinion 1.
    pub ones: u32,
    pub density: f64,
    /// Neighbor pairs with different opinions, each unordered pair counted once.
    pub discordant_pairs: u32,
    /// The shared opinion once every agent agrees; consensus is absorbing.
    pub consensus: Option<u8>,
}

impl Voter {
    /// Exactly `floor(cells * density / 100)` agents start with opinion 1,
    /// placed by a seeded Fisher-Yates shuffle.
    pub fn new(width: u32, height: u32, density: u8, seed: u64) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS || density > 100 {
            return Err("grid or percentage out of range");
        }
        let n = grid.area();
        let ones = (u64::from(n) * u64::from(density) / 100) as u32;
        let mut opinions: Vec<u8> = (0..n).map(|i| u8::from(i < ones)).collect();
        for i in (1..n).rev() {
            opinions.swap(i as usize, sample(seed, 0, i, INIT_STREAM, i + 1) as usize);
        }
        Self::from_opinions(width, height, opinions, seed)
    }
    /// Opinions are 0 or 1 in row-major order.
    pub fn from_opinions(
        width: u32,
        height: u32,
        opinions: Vec<u8>,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let grid = Grid::new(width, height)?;
        if grid.area() > MAX_CELLS {
            return Err("grid out of range");
        }
        if opinions.len() != grid.area() as usize || opinions.iter().any(|&x| x > 1) {
            return Err("invalid opinion data");
        }
        Ok(Self {
            grid,
            next: opinions.clone(),
            opinions,
            seed,
            tick: 0,
        })
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.opinions
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.grid.width(), self.grid.height())
    }
    /// Index in `Grid::neighbors` order of the neighbor that `cell` copies now.
    pub fn choice(&self, cell: u32) -> u32 {
        sample(self.seed, self.tick, cell, STREAM, 8)
    }
}

impl Model for Voter {
    type Output = VoterStats;
    fn step(&mut self) {
        let mut next = std::mem::take(&mut self.next);
        let copy = |(cell, out): (usize, &mut u8)| {
            let neighbors = self.grid.neighbors(cell as u32).unwrap();
            *out = self.opinions[neighbors[self.choice(cell as u32) as usize] as usize];
        };
        #[cfg(feature = "parallel")]
        if next.len() >= crate::PARALLEL_MIN {
            use rayon::prelude::*;
            next.par_iter_mut().enumerate().for_each(copy);
        } else {
            next.iter_mut().enumerate().for_each(copy);
        }
        #[cfg(not(feature = "parallel"))]
        next.iter_mut().enumerate().for_each(copy);
        self.next = std::mem::replace(&mut self.opinions, next);
        self.tick += 1;
    }
    fn observe(&self) -> VoterStats {
        let ones = self.opinions.iter().map(|&x| u32::from(x)).sum::<u32>();
        let mut discordant = 0;
        for cell in 0..self.grid.area() {
            let neighbors = self.grid.neighbors(cell).unwrap();
            // The last four Moore neighbors (right, and the row below) cover
            // every undirected pair exactly once on grids of width and height >= 3.
            for &other in &neighbors[4..] {
                discordant +=
                    u32::from(self.opinions[cell as usize] != self.opinions[other as usize]);
            }
        }
        let n = self.opinions.len() as u32;
        VoterStats {
            tick: self.tick,
            ones,
            density: f64::from(ones) / f64::from(n),
            discordant_pairs: discordant,
            consensus: if ones == 0 {
                Some(0)
            } else if ones == n {
                Some(1)
            } else {
                None
            },
        }
    }
}
