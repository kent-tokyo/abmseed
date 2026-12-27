//! Bounded-confidence opinion dynamics of Deffuant and Weisbuch. Opinions are
//! integers from 0 to [`OPINION_SCALE`], so their sum is conserved exactly.
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random streams: the two people who meet, and the initial opinions.
const FIRST_STREAM: u32 = 24;
const SECOND_STREAM: u32 = 124;
const INIT_STREAM: u32 = 224;
/// The opinion that stands for 1.
pub const OPINION_SCALE: u32 = 1_000_000;

#[derive(Debug, Clone)]
pub struct BoundedConfidence {
    opinions: Vec<u32>,
    threshold: u32,
    /// Percent of the gap that each side closes.
    rate: u8,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct ConfidenceStats {
    pub tick: u64,
    /// Groups separated by gaps wider than the threshold.
    pub clusters: u32,
    /// Mean opinion on the 0 to 1 scale.
    pub mean: f64,
    /// Highest minus lowest opinion on the 0 to 1 scale.
    pub spread: f64,
}

impl BoundedConfidence {
    /// Opinions start uniformly at random. Two people who differ by at most
    /// `threshold` each move `rate` percent (1 to 50) of the gap closer.
    pub fn new(agents: u32, threshold: u32, rate: u8, seed: u64) -> Result<Self, &'static str> {
        if !(2..=1 << 22).contains(&agents) {
            return Err("agents out of range");
        }
        let opinions = (0..agents)
            .map(|i| sample(seed, 0, i, INIT_STREAM, OPINION_SCALE + 1))
            .collect();
        Self::from_opinions(opinions, threshold, rate, seed)
    }
    pub fn from_opinions(
        opinions: Vec<u32>,
        threshold: u32,
        rate: u8,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if !(2..=1 << 22).contains(&opinions.len()) || opinions.iter().any(|&x| x > OPINION_SCALE) {
            return Err("opinions out of range");
        }
        if threshold > OPINION_SCALE || !(1..=50).contains(&rate) {
            return Err("threshold or rate out of range");
        }
        Ok(Self {
            opinions,
            threshold,
            rate,
            seed,
            tick: 0,
        })
    }
    pub fn opinions(&self) -> &[u32] {
        &self.opinions
    }
}

impl Model for BoundedConfidence {
    type Output = ConfidenceStats;
    /// One round of `agents / 2` meetings between random pairs.
    fn step(&mut self) {
        let n = self.opinions.len() as u32;
        for event in 0..n / 2 {
            let i = sample(self.seed, self.tick, event, FIRST_STREAM, n);
            let k = sample(self.seed, self.tick, event, SECOND_STREAM, n - 1);
            let j = k + u32::from(k >= i);
            let (a, b) = (self.opinions[i as usize], self.opinions[j as usize]);
            if a.abs_diff(b) > self.threshold {
                continue;
            }
            // Truncation toward zero keeps both inside the old range.
            let shift = (i64::from(b) - i64::from(a)) * i64::from(self.rate) / 100;
            self.opinions[i as usize] = (i64::from(a) + shift) as u32;
            self.opinions[j as usize] = (i64::from(b) - shift) as u32;
        }
        self.tick += 1;
    }
    fn observe(&self) -> ConfidenceStats {
        let mut sorted = self.opinions.clone();
        sorted.sort_unstable();
        let clusters = 1 + sorted
            .windows(2)
            .filter(|w| w[1] - w[0] > self.threshold)
            .count() as u32;
        let sum: u64 = sorted.iter().map(|&x| u64::from(x)).sum();
        let scale = f64::from(OPINION_SCALE);
        ConfidenceStats {
            tick: self.tick,
            clusters,
            mean: sum as f64 / sorted.len() as f64 / scale,
            spread: f64::from(sorted[sorted.len() - 1] - sorted[0]) / scale,
        }
    }
}
