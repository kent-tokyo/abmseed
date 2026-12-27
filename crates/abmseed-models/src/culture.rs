//! Axelrod's model of the dissemination of culture on a grid with open
//! boundaries and four neighbors.
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random streams: active site, neighbor, acceptance, copied feature and the
/// initial traits.
const SITE_STREAM: u32 = 23;
const NEIGHBOR_STREAM: u32 = 123;
const ACCEPT_STREAM: u32 = 223;
const FEATURE_STREAM: u32 = 323;
const INIT_STREAM: u32 = 423;
/// Largest `width * height * features`.
const MAX_VALUES: u64 = 1 << 24;

#[derive(Debug, Clone)]
pub struct CulturalDissemination {
    width: u32,
    height: u32,
    features: u32,
    /// `features` trait values per site, in row-major site order.
    traits: Vec<u8>,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct CultureStats {
    pub tick: u64,
    /// Distinct cultures (complete trait vectors).
    pub cultures: u32,
    /// Sites in the largest connected region sharing one culture.
    pub largest_region: u32,
    /// Neighbor pairs that can still interact: some but not all traits shared.
    /// Zero means the state is frozen.
    pub active_bonds: u32,
}

fn sites(width: u32, height: u32, features: u32) -> Result<u32, &'static str> {
    match width.checked_mul(height) {
        Some(n)
            if width >= 1
                && height >= 1
                && n >= 2
                && (1..=64).contains(&features)
                && u64::from(n) * u64::from(features) <= MAX_VALUES =>
        {
            Ok(n)
        }
        _ => Err("need at least two sites, 1 to 64 features and at most 2^24 values"),
    }
}

impl CulturalDissemination {
    /// Every feature of every site starts with one of `traits` values.
    pub fn new(
        width: u32,
        height: u32,
        features: u32,
        traits: u32,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let n = sites(width, height, features)?;
        if !(2..=256).contains(&traits) {
            return Err("traits must be 2 to 256");
        }
        let values = (0..n * features)
            .map(|i| sample(seed, 0, i, INIT_STREAM, traits) as u8)
            .collect();
        Self::from_traits(width, height, features, values, seed)
    }
    /// `values` holds `features` entries per site.
    pub fn from_traits(
        width: u32,
        height: u32,
        features: u32,
        values: Vec<u8>,
        seed: u64,
    ) -> Result<Self, &'static str> {
        let n = sites(width, height, features)?;
        if values.len() != (n * features) as usize {
            return Err("need features values per site");
        }
        Ok(Self {
            width,
            height,
            features,
            traits: values,
            seed,
            tick: 0,
        })
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
    pub fn snapshot(&self) -> &[u8] {
        &self.traits
    }
    fn culture(&self, site: u32) -> &[u8] {
        let f = self.features as usize;
        &self.traits[site as usize * f..][..f]
    }
    fn shared(&self, a: u32, b: u32) -> u32 {
        self.culture(a)
            .iter()
            .zip(self.culture(b))
            .map(|(x, y)| u32::from(x == y))
            .sum()
    }
    fn neighbors(&self, site: u32) -> ([u32; 4], usize) {
        let (w, h) = (self.width, self.height);
        let (x, y) = (site % w, site / w);
        let mut found = [0; 4];
        let mut count = 0;
        for neighbor in [
            (x > 0).then(|| site - 1),
            (x + 1 < w).then(|| site + 1),
            (y > 0).then(|| site - w),
            (y + 1 < h).then(|| site + w),
        ]
        .into_iter()
        .flatten()
        {
            found[count] = neighbor;
            count += 1;
        }
        (found, count)
    }
}

impl Model for CulturalDissemination {
    type Output = CultureStats;
    /// One sweep of as many interactions as there are sites. A random site
    /// picks a neighbor and, with probability equal to the share of traits
    /// they have in common, copies one trait on which they differ.
    fn step(&mut self) {
        let n = self.width * self.height;
        for event in 0..n {
            let random = |stream, bound| sample(self.seed, self.tick, event, stream, bound);
            let site = random(SITE_STREAM, n);
            let (neighbors, count) = self.neighbors(site);
            let other = neighbors[random(NEIGHBOR_STREAM, count as u32) as usize];
            let shared = self.shared(site, other);
            if shared == self.features || random(ACCEPT_STREAM, self.features) >= shared {
                continue;
            }
            let pick = random(FEATURE_STREAM, self.features - shared) as usize;
            let feature = (0..self.features as usize)
                .filter(|&k| self.culture(site)[k] != self.culture(other)[k])
                .nth(pick)
                .expect("pick is below the number of differing features");
            let value = self.culture(other)[feature];
            self.traits[(site * self.features) as usize + feature] = value;
        }
        self.tick += 1;
    }
    fn observe(&self) -> CultureStats {
        let n = self.width * self.height;
        let mut cultures: Vec<&[u8]> = (0..n).map(|s| self.culture(s)).collect();
        cultures.sort_unstable();
        cultures.dedup();
        let mut seen = vec![false; n as usize];
        let (mut largest, mut active) = (0, 0);
        for start in 0..n {
            let (neighbors, count) = self.neighbors(start);
            for &other in &neighbors[..count] {
                let shared = self.shared(start, other);
                active += u32::from(other > start && shared > 0 && shared < self.features);
            }
            if std::mem::replace(&mut seen[start as usize], true) {
                continue;
            }
            let mut stack = vec![start];
            let mut size = 0;
            while let Some(site) = stack.pop() {
                size += 1;
                let (neighbors, count) = self.neighbors(site);
                for &other in &neighbors[..count] {
                    if !seen[other as usize] && self.culture(other) == self.culture(start) {
                        seen[other as usize] = true;
                        stack.push(other);
                    }
                }
            }
            largest = largest.max(size);
        }
        CultureStats {
            tick: self.tick,
            cultures: cultures.len() as u32,
            largest_region: largest,
            active_bonds: active,
        }
    }
}
