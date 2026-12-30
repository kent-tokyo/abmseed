//! The Minority Game of Challet and Zhang.
use abmseed_core::{Model, RandomStream, sample};
use serde::Serialize;

/// Random streams: tie breaks and initial strategy tables.
const STREAM: u32 = 18;
const INIT_STREAM: u32 = 118;

#[derive(Debug, Clone)]
pub struct MinorityGame {
    agents: u32,
    memory: u32,
    strategies: u32,
    /// `agents * strategies` tables of `2^memory` choices.
    tables: Vec<u8>,
    scores: Vec<u64>,
    wins: Vec<u64>,
    history: u32,
    attendance: u32,
    attendance_sum: u64,
    attendance_squares: u128,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct MinorityStats {
    pub tick: u64,
    /// Agents who chose side 1 in the latest round.
    pub attendance: u32,
    /// Variance of attendance over all rounds, divided by the number of
    /// agents. Independent coin flips give 0.25.
    pub volatility: f64,
    pub mean_wins: f64,
}

impl MinorityGame {
    /// An odd number of agents, each with `strategies` random lookup tables
    /// over the last `memory` winning sides.
    pub fn new(agents: u32, memory: u32, strategies: u32, seed: u64) -> Result<Self, &'static str> {
        if agents.is_multiple_of(2) || agents > 100_001 {
            return Err("agents must be odd and at most 100001");
        }
        if !(1..=10).contains(&memory) || !(1..=8).contains(&strategies) {
            return Err("memory must be 1 to 10 and strategies 1 to 8");
        }
        let size = (u64::from(agents) * u64::from(strategies)) << memory;
        if size > 1 << 26 {
            return Err("strategy tables are too large");
        }
        let tables = (0..size as u32)
            .map(|i| sample(seed, 0, i, INIT_STREAM, 2) as u8)
            .collect();
        Ok(Self {
            agents,
            memory,
            strategies,
            tables,
            scores: vec![0; (agents * strategies) as usize],
            wins: vec![0; agents as usize],
            history: sample(seed, 1, 0, INIT_STREAM, 1 << memory),
            attendance: 0,
            attendance_sum: 0,
            attendance_squares: 0,
            seed,
            tick: 0,
        })
    }
    /// Rounds won by each agent.
    pub fn wins(&self) -> &[u64] {
        &self.wins
    }
}

impl Model for MinorityGame {
    type Output = MinorityStats;
    fn step(&mut self) {
        let size = 1_usize << self.memory;
        let per_agent = self.strategies as usize;
        let history = self.history as usize;
        let random = RandomStream::new(self.seed, self.tick, STREAM);
        let choices: Vec<u8> = (0..self.agents as usize)
            .map(|agent| {
                let scores = &self.scores[agent * per_agent..][..per_agent];
                let top = scores.iter().copied().max().unwrap_or(0);
                let tied = scores.iter().filter(|&&s| s == top).count() as u32;
                let pick = random.sample(agent as u32, tied) as usize;
                let strategy = (0..per_agent)
                    .filter(|&s| scores[s] == top)
                    .nth(pick)
                    .expect("pick is below the number of tied strategies");
                self.tables[(agent * per_agent + strategy) * size + history]
            })
            .collect();
        let attendance = choices.iter().map(|&c| u32::from(c)).sum::<u32>();
        let winner = u8::from(attendance * 2 < self.agents);
        for (i, score) in self.scores.iter_mut().enumerate() {
            *score += u64::from(self.tables[i * size + history] == winner);
        }
        for (wins, &choice) in self.wins.iter_mut().zip(&choices) {
            *wins += u64::from(choice == winner);
        }
        self.history = (self.history << 1 | u32::from(winner)) & (size as u32 - 1);
        self.attendance = attendance;
        self.attendance_sum += u64::from(attendance);
        self.attendance_squares += u128::from(attendance) * u128::from(attendance);
        self.tick += 1;
    }
    fn observe(&self) -> MinorityStats {
        let rounds = self.tick.max(1) as f64;
        let mean = self.attendance_sum as f64 / rounds;
        let variance = self.attendance_squares as f64 / rounds - mean * mean;
        MinorityStats {
            tick: self.tick,
            attendance: self.attendance,
            volatility: variance.max(0.0) / f64::from(self.agents),
            mean_wins: self.wins.iter().sum::<u64>() as f64 / f64::from(self.agents),
        }
    }
}
