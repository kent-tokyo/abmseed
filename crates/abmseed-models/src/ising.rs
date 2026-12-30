//! Two-dimensional Ising model with heat-bath (Glauber) dynamics.
use abmseed_core::{Model, RandomStream, draw};
use serde::Serialize;

/// Random stream for spin updates.
const STREAM: u32 = 12;
/// Random stream for the initial spins.
const INIT_STREAM: u32 = 112;
use crate::MAX_CELLS;

/// Spins on a periodic `width x height` lattice with nearest-neighbor coupling
/// J = 1 and external field `field`. One step is a checkerboard sweep: every
/// site with even `x + y` is updated from the current state, then every odd site.
#[derive(Debug, Clone)]
pub struct Ising {
    width: u32,
    height: u32,
    spins: Vec<i8>,
    temperature: f64,
    field: f64,
    /// Probability that a spin becomes +1, indexed by the neighbor sum (-4..=4) / 2 + 2.
    up: [f64; 5],
    /// Scratch buffer for parallel half-sweeps (empty until first used).
    #[cfg_attr(not(feature = "parallel"), allow(dead_code))]
    next: Vec<i8>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct IsingStats {
    pub tick: u64,
    /// H = -sum_<ij> s_i s_j - field * sum_i s_i over the 2N lattice bonds.
    pub energy: f64,
    pub energy_per_spin: f64,
    /// Sum of spins.
    pub magnetization: i64,
    pub magnetization_per_spin: f64,
}

/// Heat-bath probability that a spin is +1 given local field h at temperature T:
/// P(+1) = exp(h / T) / (exp(h / T) + exp(-h / T)) = 1 / (1 + exp(-2 h / T)).
pub fn heat_bath_up(local_field: f64, temperature: f64) -> f64 {
    1.0 / (1.0 + (-2.0 * local_field / temperature).exp())
}

/// Map a 64-bit draw to a uniform value in [0, 1) with 53 bits of precision.
pub fn unit_interval(value: u64) -> f64 {
    (value >> 11) as f64 * (1.0 / (1u64 << 53) as f64)
}

impl Ising {
    /// Start from independent fair coin flips.
    pub fn new(
        width: u32,
        height: u32,
        temperature: f64,
        field: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let n = Self::area(width, height)?;
        let spins = (0..n)
            .map(|i| {
                if draw(seed, 0, i, INIT_STREAM) >> 63 == 0 {
                    1
                } else {
                    -1
                }
            })
            .collect();
        Self::from_spins(width, height, spins, temperature, field, seed)
    }
    /// Spins are +1 or -1 in row-major order.
    pub fn from_spins(
        width: u32,
        height: u32,
        spins: Vec<i8>,
        temperature: f64,
        field: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let n = Self::area(width, height)?;
        if !(temperature.is_finite() && temperature > 0.0) || !field.is_finite() {
            return Err("temperature must be positive and field finite");
        }
        if spins.len() != n as usize || spins.iter().any(|&s| s != 1 && s != -1) {
            return Err("invalid spin data");
        }
        let up = [-4.0, -2.0, 0.0, 2.0, 4.0].map(|sum| heat_bath_up(sum + field, temperature));
        Ok(Self {
            width,
            height,
            spins,
            temperature,
            field,
            up,
            next: Vec::new(),
            seed,
            tick: 0,
        })
    }
    fn area(width: u32, height: u32) -> Result<u32, &'static str> {
        if width < 2 || height < 2 || !width.is_multiple_of(2) || !height.is_multiple_of(2) {
            return Err("width and height must be even and at least 2");
        }
        match width.checked_mul(height) {
            Some(n) if n <= MAX_CELLS => Ok(n),
            _ => Err("grid out of range"),
        }
    }
    pub fn snapshot(&self) -> &[i8] {
        &self.spins
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
    pub fn temperature(&self) -> f64 {
        self.temperature
    }
    pub fn field(&self) -> f64 {
        self.field
    }
    /// Up, left, right and down neighbors on the torus.
    pub fn neighbors(&self, cell: u32) -> [u32; 4] {
        let (w, h) = (self.width, self.height);
        let (x, y) = (cell % w, cell / w);
        [
            (y + h - 1) % h * w + x,
            y * w + (x + w - 1) % w,
            y * w + (x + 1) % w,
            (y + 1) % h * w + x,
        ]
    }
    fn update(&mut self, parity: u32) {
        let (w, h) = (self.width as usize, self.height as usize);
        let random = RandomStream::new(self.seed, self.tick, STREAM);
        let up = self.up;
        let flip = |cell: usize, sum: i32| {
            let p = up[(sum / 2 + 2) as usize];
            if unit_interval(random.draw(cell as u32)) < p {
                1
            } else {
                -1
            }
        };
        #[cfg(feature = "parallel")]
        if self.spins.len() >= crate::PARALLEL_MIN {
            // Sites of one colour only read sites of the other colour, so each row
            // can be computed independently from the current spins.
            use rayon::prelude::*;
            let mut next = std::mem::take(&mut self.next);
            next.resize(self.spins.len(), 0);
            let spins = &self.spins;
            next.par_chunks_mut(w).enumerate().for_each(|(y, out)| {
                let [above, row, below] = crate::rows::around(spins, w, y);
                out.copy_from_slice(row);
                for x in ((parity as usize + y) % 2..w).step_by(2) {
                    let [left, _, right] = crate::rows::columns(x, w);
                    let sum = i32::from(above[x])
                        + i32::from(row[left])
                        + i32::from(row[right])
                        + i32::from(below[x]);
                    out[x] = flip(y * w + x, sum);
                }
            });
            self.next = std::mem::replace(&mut self.spins, next);
            return;
        }
        let spins = &mut self.spins[..];
        for y in 0..h {
            let row = y * w;
            let above = if y == 0 { h - 1 } else { y - 1 } * w;
            let below = if y + 1 == h { 0 } else { y + 1 } * w;
            for x in ((parity as usize + y) % 2..w).step_by(2) {
                let [left, _, right] = crate::rows::columns(x, w);
                let sum = i32::from(spins[above + x])
                    + i32::from(spins[row + left])
                    + i32::from(spins[row + right])
                    + i32::from(spins[below + x]);
                spins[row + x] = flip(row + x, sum);
            }
        }
    }
}

impl Model for Ising {
    type Output = IsingStats;
    fn step(&mut self) {
        // Sites of one color only neighbor sites of the other color, so the
        // order within a half-sweep does not matter.
        self.update(0);
        self.update(1);
        self.tick += 1;
    }
    fn observe(&self) -> IsingStats {
        let n = self.spins.len() as f64;
        let mut bonds = 0i64;
        let mut magnetization = 0i64;
        let w = self.width as usize;
        for y in 0..self.height as usize {
            let [_, row, below] = crate::rows::around(&self.spins, w, y);
            for x in 0..w {
                let [_, _, right] = crate::rows::columns(x, w);
                let s = i64::from(row[x]);
                bonds += s * i64::from(row[right] + below[x]);
                magnetization += s;
            }
        }
        let energy = -(bonds as f64) - self.field * magnetization as f64;
        IsingStats {
            tick: self.tick,
            energy,
            energy_per_spin: energy / n,
            magnetization,
            magnetization_per_spin: magnetization as f64 / n,
        }
    }
}
