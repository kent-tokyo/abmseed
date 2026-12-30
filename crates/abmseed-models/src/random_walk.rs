//! Independent simple symmetric random walks on the integer lattice Z^d.
use abmseed_core::{Model, RandomStream, sample};
use serde::Serialize;

/// Random stream used to choose each walker's step.
const STREAM: u32 = 10;

#[derive(Debug, Clone)]
pub struct RandomWalk {
    dimensions: u32,
    /// Row-major coordinates: walker `i` occupies `positions[i * d..(i + 1) * d]`.
    positions: Vec<i64>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct WalkStats {
    pub tick: u64,
    pub walkers: u32,
    /// Mean position per axis. Theory: 0.
    pub mean_displacement: Vec<f64>,
    /// Mean squared Euclidean distance from the origin. Theory: t.
    pub mean_squared_displacement: f64,
}

impl RandomWalk {
    /// All walkers start at the origin.
    pub fn new(walkers: u32, dimensions: u32, seed: u64) -> Result<Self, &'static str> {
        if !(1..=3).contains(&dimensions) {
            return Err("dimensions must be 1, 2 or 3");
        }
        if walkers == 0 || walkers > crate::MAX_CELLS {
            return Err("walkers must be between 1 and 67108864");
        }
        let len = (walkers * dimensions) as usize;
        // `vec![0; n]` leaves the pages unmapped until the first step. On Linux,
        // threads that fault them in at once are slower than one thread, so the
        // opaque zero forces a real write here. On Apple Silicon that write made
        // construction and short runs slower, so other systems stay lazy.
        let positions = if cfg!(target_os = "linux") {
            let mut positions = Vec::new();
            positions.resize(len, std::hint::black_box(0));
            positions
        } else {
            vec![0; len]
        };
        Ok(Self {
            dimensions,
            positions,
            seed,
            tick: 0,
        })
    }
    pub fn dimensions(&self) -> u32 {
        self.dimensions
    }
    /// Coordinates of every walker, `dimensions` values per walker.
    pub fn positions(&self) -> &[i64] {
        &self.positions
    }
    /// Direction `k` in `0..2d` moves along axis `k / 2`, positive when `k` is even.
    pub fn direction(&self, walker: u32) -> u32 {
        sample(self.seed, self.tick, walker, STREAM, 2 * self.dimensions)
    }
}

impl Model for RandomWalk {
    type Output = WalkStats;
    fn step(&mut self) {
        let d = self.dimensions as usize;
        let random = RandomStream::new(self.seed, self.tick, STREAM);
        let dims = self.dimensions;
        let walk = |(walker, position): (usize, &mut [i64])| {
            let k = random.sample(walker as u32, 2 * dims) as usize;
            position[k / 2] += if k.is_multiple_of(2) { 1 } else { -1 };
        };
        #[cfg(feature = "parallel")]
        if self.positions.len() / d >= crate::PARALLEL_MIN {
            use rayon::prelude::*;
            self.positions.par_chunks_mut(d).enumerate().for_each(walk);
            self.tick += 1;
            return;
        }
        self.positions.chunks_mut(d).enumerate().for_each(walk);
        self.tick += 1;
    }
    fn observe(&self) -> WalkStats {
        let d = self.dimensions as usize;
        let n = self.positions.len() / d;
        let mut sums = vec![0i128; d];
        let mut squares = 0i128;
        for walker in self.positions.chunks_exact(d) {
            for (sum, &x) in sums.iter_mut().zip(walker) {
                *sum += i128::from(x);
                squares += i128::from(x) * i128::from(x);
            }
        }
        WalkStats {
            tick: self.tick,
            walkers: n as u32,
            mean_displacement: sums.iter().map(|&s| s as f64 / n as f64).collect(),
            mean_squared_displacement: squares as f64 / n as f64,
        }
    }
}
