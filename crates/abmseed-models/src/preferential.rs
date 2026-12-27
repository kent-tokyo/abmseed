//! Network growth by preferential attachment (Barabasi and Albert).
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random stream used to choose the nodes a newcomer links to.
const STREAM: u32 = 22;
/// Largest `nodes * edges_per_node`.
const MAX_LINKS: u64 = 1 << 24;

#[derive(Debug, Clone)]
pub struct PreferentialAttachment {
    nodes: u32,
    edges_per_node: u32,
    /// Both ends of every edge, so a uniform entry is a degree-weighted node.
    ends: Vec<u32>,
    degrees: Vec<u32>,
    max_degree: u32,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct AttachmentStats {
    pub tick: u64,
    pub nodes: u32,
    pub edges: u64,
    pub max_degree: u32,
    pub mean_degree: f64,
}

impl PreferentialAttachment {
    /// Start from a complete graph on `edges_per_node + 1` nodes and grow to
    /// `nodes` nodes, one per step.
    pub fn new(nodes: u32, edges_per_node: u32, seed: u64) -> Result<Self, &'static str> {
        if !(1..=100).contains(&edges_per_node)
            || nodes <= edges_per_node
            || u64::from(nodes) * u64::from(edges_per_node) > MAX_LINKS
        {
            return Err("need edges_per_node in 1..=100, below nodes, and at most 2^24 links");
        }
        let start = edges_per_node + 1;
        let ends = (0..start)
            .flat_map(|a| (a + 1..start).flat_map(move |b| [a, b]))
            .collect();
        Ok(Self {
            nodes,
            edges_per_node,
            ends,
            degrees: vec![edges_per_node; start as usize],
            max_degree: edges_per_node,
            seed,
            tick: 0,
        })
    }
    /// Degree of every node added so far.
    pub fn degrees(&self) -> &[u32] {
        &self.degrees
    }
    /// Flat list of edge endpoints: edge `i` joins entries `2i` and `2i + 1`.
    pub fn edges(&self) -> &[u32] {
        &self.ends
    }
}

impl Model for PreferentialAttachment {
    type Output = AttachmentStats;
    /// Add one node linked to distinct nodes drawn in proportion to degree.
    /// Does nothing once the network has its target size.
    fn step(&mut self) {
        let new = self.degrees.len() as u32;
        if new >= self.nodes {
            return;
        }
        let len = self.ends.len() as u32;
        let mut targets = Vec::with_capacity(self.edges_per_node as usize);
        let mut attempt = 0;
        while targets.len() < self.edges_per_node as usize {
            let target = self.ends[sample(self.seed, self.tick, attempt, STREAM, len) as usize];
            attempt += 1;
            if !targets.contains(&target) {
                targets.push(target);
            }
        }
        self.degrees.push(self.edges_per_node);
        for target in targets {
            self.ends.extend([target, new]);
            self.degrees[target as usize] += 1;
            self.max_degree = self.max_degree.max(self.degrees[target as usize]);
        }
        self.tick += 1;
    }
    fn observe(&self) -> AttachmentStats {
        let nodes = self.degrees.len() as u32;
        let edges = self.ends.len() as u64 / 2;
        AttachmentStats {
            tick: self.tick,
            nodes,
            edges,
            max_degree: self.max_degree,
            mean_degree: 2.0 * edges as f64 / f64::from(nodes),
        }
    }
}
