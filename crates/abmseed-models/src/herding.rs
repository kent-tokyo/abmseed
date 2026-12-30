//! Kirman's ant model of herding between two opinions, such as optimism and
//! pessimism among investors.
use crate::{MAX_CELLS, unit_interval};
use abmseed_core::{Model, draw, sample};
use serde::Serialize;

/// Random streams: who reconsiders, who they meet and what they decide.
const AGENT_STREAM: u32 = 27;
const PEER_STREAM: u32 = 127;
const DECIDE_STREAM: u32 = 227;

#[derive(Debug, Clone)]
pub struct Herding {
    agents: u32,
    /// Agents currently holding opinion 1. Agents are interchangeable.
    ones: u32,
    spontaneous: f64,
    imitation: f64,
    switches: u64,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct HerdingStats {
    pub tick: u64,
    pub ones: u32,
    /// Share holding opinion 1.
    pub share: f64,
    /// Changes of opinion so far.
    pub switches: u64,
}

impl Herding {
    /// `initial` of the `agents` start with opinion 1. An agent changes on its
    /// own with probability `spontaneous`, and otherwise adopts the opinion
    /// of another agent it meets with probability `imitation`.
    pub fn new(
        agents: u32,
        initial: u32,
        spontaneous: f64,
        imitation: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if !(2..=MAX_CELLS).contains(&agents) || initial > agents {
            return Err("agents out of range");
        }
        if ![spontaneous, imitation]
            .iter()
            .all(|p| (0.0..=1.0).contains(p))
        {
            return Err("rates must be probabilities");
        }
        Ok(Self {
            agents,
            ones: initial,
            spontaneous,
            imitation,
            switches: 0,
            seed,
            tick: 0,
        })
    }
}

impl Model for Herding {
    type Output = HerdingStats;
    /// One random agent reconsiders.
    fn step(&mut self) {
        let own = sample(self.seed, self.tick, 0, AGENT_STREAM, self.agents) < self.ones;
        let decide = |id| unit_interval(draw(self.seed, self.tick, id, DECIDE_STREAM));
        let change = decide(0) < self.spontaneous || {
            // Meet one of the other agents.
            let others = self.ones - u32::from(own);
            let peer = sample(self.seed, self.tick, 0, PEER_STREAM, self.agents - 1) < others;
            peer != own && decide(1) < self.imitation
        };
        if change {
            self.ones = if own { self.ones - 1 } else { self.ones + 1 };
            self.switches += 1;
        }
        self.tick += 1;
    }
    fn observe(&self) -> HerdingStats {
        HerdingStats {
            tick: self.tick,
            ones: self.ones,
            share: f64::from(self.ones) / f64::from(self.agents),
            switches: self.switches,
        }
    }
}
