//! Imitation dynamics with mutation for a symmetric two-strategy game in a
//! well-mixed population.
use abmseed_core::{Model, RandomStream};
use serde::Serialize;

/// Random streams: model to imitate, imitation decision and mutation.
const PEER_STREAM: u32 = 19;
const IMITATE_STREAM: u32 = 119;
const MUTATE_STREAM: u32 = 219;

#[derive(Debug, Clone)]
pub struct EvolutionaryGame {
    /// `[[a, b], [c, d]]`: payoff of the row strategy against the column one.
    payoffs: [i32; 4],
    mutation: f64,
    strategies: Vec<u8>,
    next: Vec<u8>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct EvolutionStats {
    pub tick: u64,
    /// Share of the population playing strategy 0.
    pub share: f64,
    pub mean_payoff: f64,
}

impl EvolutionaryGame {
    /// `initial` of the `population` start with strategy 0.
    pub fn new(
        population: u32,
        initial: u32,
        payoffs: [i32; 4],
        mutation: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if !(2..=1 << 22).contains(&population) || initial > population {
            return Err("population out of range");
        }
        if payoffs.iter().any(|p| p.unsigned_abs() > 1_000_000) {
            return Err("payoffs must be within one million");
        }
        if !(0.0..=1.0).contains(&mutation) {
            return Err("mutation must be a probability");
        }
        let strategies: Vec<u8> = (0..population).map(|i| u8::from(i >= initial)).collect();
        Ok(Self {
            payoffs,
            mutation,
            next: strategies.clone(),
            strategies,
            seed,
            tick: 0,
        })
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.strategies
    }
    fn count_zero(&self) -> usize {
        self.strategies.iter().filter(|&&s| s == 0).count()
    }
    /// Expected payoff of each strategy against the current population.
    fn fitness(&self) -> [f64; 2] {
        let share = self.count_zero() as f64 / self.strategies.len() as f64;
        let [a, b, c, d] = self.payoffs.map(f64::from);
        [share * a + (1.0 - share) * b, share * c + (1.0 - share) * d]
    }
}

fn unit(value: u64) -> f64 {
    (value >> 11) as f64 / (1_u64 << 53) as f64
}

impl Model for EvolutionaryGame {
    type Output = EvolutionStats;
    /// Each individual compares itself with a random other and copies it with
    /// probability proportional to the payoff advantage, then may mutate.
    fn step(&mut self) {
        let fitness = self.fitness();
        let span = f64::from(
            self.payoffs.iter().max().copied().unwrap_or(0)
                - self.payoffs.iter().min().copied().unwrap_or(0),
        );
        let n = self.strategies.len() as u32;
        let random = |stream| RandomStream::new(self.seed, self.tick, stream);
        let [peer, imitate, mutate] = [PEER_STREAM, IMITATE_STREAM, MUTATE_STREAM].map(random);
        let (strategies, mutation) = (&self.strategies, self.mutation);
        let choose = |(id, out): (usize, &mut u8)| {
            let id = id as u32;
            let own = strategies[id as usize];
            let k = peer.sample(id, n - 1);
            let other = strategies[(k + u32::from(k >= id)) as usize];
            let gain = fitness[usize::from(other)] - fitness[usize::from(own)];
            let mut chosen = own;
            if gain > 0.0 && unit(imitate.draw(id)) < gain / span {
                chosen = other;
            }
            if unit(mutate.draw(id)) < mutation {
                chosen ^= 1;
            }
            *out = chosen;
        };
        #[cfg(feature = "parallel")]
        if self.next.len() >= crate::PARALLEL_MIN {
            use rayon::prelude::*;
            self.next.par_iter_mut().enumerate().for_each(choose);
        } else {
            self.next.iter_mut().enumerate().for_each(choose);
        }
        #[cfg(not(feature = "parallel"))]
        self.next.iter_mut().enumerate().for_each(choose);
        std::mem::swap(&mut self.strategies, &mut self.next);
        self.tick += 1;
    }
    fn observe(&self) -> EvolutionStats {
        let share = self.count_zero() as f64 / self.strategies.len() as f64;
        let fitness = self.fitness();
        EvolutionStats {
            tick: self.tick,
            share,
            mean_payoff: share * fitness[0] + (1.0 - share) * fitness[1],
        }
    }
}
