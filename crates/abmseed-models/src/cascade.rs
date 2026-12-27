//! Granovetter's threshold model of collective behavior.
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random stream for the thresholds.
const INIT_STREAM: u32 = 25;

#[derive(Debug, Clone)]
pub struct ThresholdCascade {
    /// How many others must already take part before each person joins.
    thresholds: Vec<u32>,
    active: Vec<bool>,
    count: u32,
    joined: u32,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct CascadeStats {
    pub tick: u64,
    pub active: u32,
    /// People who joined in the latest step.
    pub joined: u32,
    /// Whether nobody else will ever join.
    pub settled: bool,
}

impl ThresholdCascade {
    /// Thresholds drawn uniformly from `low` to `high` inclusive.
    pub fn new(agents: u32, low: u32, high: u32, seed: u64) -> Result<Self, &'static str> {
        if !(1..=1 << 22).contains(&agents) || low > high || high > agents {
            return Err("need low <= high <= agents");
        }
        let thresholds = (0..agents)
            .map(|i| low + sample(seed, 0, i, INIT_STREAM, high - low + 1))
            .collect();
        Self::from_thresholds(thresholds)
    }
    /// One threshold per person, each at most the number of people. Nobody
    /// takes part at the start.
    pub fn from_thresholds(thresholds: Vec<u32>) -> Result<Self, &'static str> {
        let n = thresholds.len();
        if !(1..=1 << 22).contains(&n) || thresholds.iter().any(|&t| t as usize > n) {
            return Err("thresholds must be at most the number of people");
        }
        Ok(Self {
            active: vec![false; n],
            thresholds,
            count: 0,
            joined: 0,
            tick: 0,
        })
    }
    /// 1 for people taking part.
    pub fn snapshot(&self) -> Vec<u8> {
        self.active.iter().map(|&a| u8::from(a)).collect()
    }
    pub fn thresholds(&self) -> &[u32] {
        &self.thresholds
    }
}

impl Model for ThresholdCascade {
    type Output = CascadeStats;
    /// Everyone whose threshold is met by the current turnout joins at once.
    fn step(&mut self) {
        let turnout = self.count;
        self.joined = 0;
        for (active, &threshold) in self.active.iter_mut().zip(&self.thresholds) {
            if !*active && threshold <= turnout {
                *active = true;
                self.joined += 1;
            }
        }
        self.count += self.joined;
        self.tick += 1;
    }
    fn observe(&self) -> CascadeStats {
        CascadeStats {
            tick: self.tick,
            active: self.count,
            joined: self.joined,
            settled: !self
                .active
                .iter()
                .zip(&self.thresholds)
                .any(|(&active, &threshold)| !active && threshold <= self.count),
        }
    }
}
