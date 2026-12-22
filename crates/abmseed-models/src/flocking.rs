//! A synchronous, two-dimensional periodic flocking model.
use abmseed::Model;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct Boid {
    pub x: f64,
    pub y: f64,
    pub vx: f64,
    pub vy: f64,
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct FlockConfig {
    pub width: f64,
    pub height: f64,
    pub radius: f64,
    pub separation: f64,
    pub speed: f64,
    pub dt: f64,
}

/// How strongly each rule pulls a boid's velocity.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct FlockWeights {
    pub cohesion: f64,
    pub alignment: f64,
    pub separation: f64,
}
impl Default for FlockWeights {
    fn default() -> Self {
        Self {
            cohesion: 0.01,
            alignment: 0.05,
            separation: 0.1,
        }
    }
}
impl FlockWeights {
    fn is_default(&self) -> bool {
        *self == Self::default()
    }
}

/// Versioned state needed to resume a flock without changing agent IDs.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlockCheckpoint {
    pub format_version: u32,
    pub engine_version: String,
    pub config: FlockConfig,
    pub boids: Vec<Boid>,
    /// Omitted when equal to the defaults, so older checkpoints still load.
    #[serde(default, skip_serializing_if = "FlockWeights::is_default")]
    pub weights: FlockWeights,
    /// Decimal representation retains all bits in JSON consumers.
    pub tick: String,
}
#[derive(Debug, Clone)]
pub struct Flock {
    config: FlockConfig,
    boids: Vec<Boid>,
    weights: FlockWeights,
    tick: u64,
}
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct FlockStats {
    pub tick: u64,
    pub population: usize,
    pub polarization: f64,
}
impl Flock {
    /// Capture the state after a completed step.
    pub fn checkpoint(&self) -> FlockCheckpoint {
        FlockCheckpoint {
            format_version: 1,
            engine_version: env!("CARGO_PKG_VERSION").into(),
            config: self.config,
            boids: self.boids.clone(),
            weights: self.weights,
            tick: self.tick.to_string(),
        }
    }

    /// Restore a checkpoint, validating the same invariants as a new flock.
    pub fn from_checkpoint(checkpoint: FlockCheckpoint) -> Result<Self, &'static str> {
        crate::checkpoint::check_version(checkpoint.format_version, &checkpoint.engine_version)?;
        let tick = crate::checkpoint::parse_u64(&checkpoint.tick, "invalid checkpoint tick")?;
        let mut flock = Self::new(checkpoint.config, checkpoint.boids)?;
        flock.set_weights(checkpoint.weights)?;
        flock.tick = tick;
        Ok(flock)
    }
    pub fn new(config: FlockConfig, boids: Vec<Boid>) -> Result<Self, &'static str> {
        let values = [
            config.width,
            config.height,
            config.radius,
            config.separation,
            config.speed,
            config.dt,
        ];
        if values.iter().any(|v| !v.is_finite() || *v <= 0.0)
            || config.radius > config.width.min(config.height) / 2.0
            || config.separation > config.radius
            || !config.radius.mul_add(config.radius, 0.0).is_finite()
            || !(config.speed * config.dt).is_finite()
            || config.width > 1e100
            || config.height > 1e100
            || config.radius < 1e-100
            || config.speed > 1e100
            || config.dt > 1e100
            || config.width / config.radius > 1_000_000.0
            || config.height / config.radius > 1_000_000.0
        {
            return Err("invalid flock configuration");
        }
        if boids.iter().any(|b| {
            ![b.x, b.y, b.vx, b.vy].iter().all(|x| x.is_finite())
                || b.x < 0.0
                || b.x >= config.width
                || b.y < 0.0
                || b.y >= config.height
                || b.vx.hypot(b.vy) > config.speed + 1e-12
        }) {
            return Err("invalid boid");
        }
        Ok(Self {
            config,
            boids,
            weights: FlockWeights::default(),
            tick: 0,
        })
    }
    /// Change the rule weights. Each must be finite and between 0 and 1000.
    pub fn set_weights(&mut self, weights: FlockWeights) -> Result<(), &'static str> {
        let values = [weights.cohesion, weights.alignment, weights.separation];
        if values.iter().any(|w| !(0.0..=1000.0).contains(w)) {
            return Err("invalid flock weights");
        }
        self.weights = weights;
        Ok(())
    }
    pub fn weights(&self) -> FlockWeights {
        self.weights
    }
    pub fn snapshot(&self) -> &[Boid] {
        &self.boids
    }
    fn delta(a: f64, b: f64, size: f64) -> f64 {
        (b - a + size / 2.0).rem_euclid(size) - size / 2.0
    }
    /// Return stable, ID-sorted neighbors within the interaction radius.
    pub fn neighbors(&self, id: usize) -> Option<Vec<usize>> {
        let index = self.index();
        (id < self.boids.len()).then(|| self.neighbors_indexed(id, &index))
    }
    fn index(&self) -> BTreeMap<(i32, i32), Vec<usize>> {
        let c = self.config;
        let nx = (c.width / c.radius).floor() as i32;
        let ny = (c.height / c.radius).floor() as i32;
        let mut bins = BTreeMap::<_, Vec<_>>::new();
        for (id, b) in self.boids.iter().enumerate() {
            let x = ((b.x / c.width) * nx as f64).floor() as i32;
            let y = ((b.y / c.height) * ny as f64).floor() as i32;
            bins.entry((x, y)).or_default().push(id);
        }
        bins
    }
    fn neighbors_indexed(&self, id: usize, bins: &BTreeMap<(i32, i32), Vec<usize>>) -> Vec<usize> {
        let c = self.config;
        let nx = (c.width / c.radius).floor() as i32;
        let ny = (c.height / c.radius).floor() as i32;
        let b = self.boids[id];
        let x = ((b.x / c.width) * nx as f64).floor() as i32;
        let y = ((b.y / c.height) * ny as f64).floor() as i32;
        let mut keys = Vec::new();
        for dx in -1i32..=1 {
            for dy in -1i32..=1 {
                keys.push(((x + dx).rem_euclid(nx), (y + dy).rem_euclid(ny)));
            }
        }
        keys.sort_unstable();
        keys.dedup();
        let mut found = Vec::new();
        for key in keys {
            if let Some(entries) = bins.get(&key) {
                for &j in entries {
                    let other = self.boids[j];
                    let dx = Self::delta(b.x, other.x, c.width);
                    let dy = Self::delta(b.y, other.y, c.height);
                    if j != id && dx * dx + dy * dy <= c.radius * c.radius {
                        found.push(j);
                    }
                }
            }
        }
        found.sort_unstable();
        found
    }
}
impl Model for Flock {
    type Output = FlockStats;
    fn step(&mut self) {
        let c = self.config;
        let w = self.weights;
        let bins = self.index();
        let mut next = Vec::with_capacity(self.boids.len());
        for (id, &b) in self.boids.iter().enumerate() {
            let neighbors = self.neighbors_indexed(id, &bins);
            let (mut dx, mut dy, mut vx, mut vy, mut sx, mut sy) = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
            for &j in &neighbors {
                let other = self.boids[j];
                let x = Self::delta(b.x, other.x, c.width);
                let y = Self::delta(b.y, other.y, c.height);
                dx += x;
                dy += y;
                vx += other.vx;
                vy += other.vy;
                let d2 = x * x + y * y;
                if d2 > 0.0 && d2 < c.separation * c.separation {
                    sx -= x / d2.max(1e-200);
                    sy -= y / d2.max(1e-200);
                }
            }
            let n = neighbors.len().max(1) as f64;
            let mut velocity_x = b.vx
                + w.cohesion * dx / n
                + w.alignment * (vx / n - b.vx) * f64::from(!neighbors.is_empty())
                + w.separation * sx;
            let mut velocity_y = b.vy
                + w.cohesion * dy / n
                + w.alignment * (vy / n - b.vy) * f64::from(!neighbors.is_empty())
                + w.separation * sy;
            let magnitude = velocity_x.hypot(velocity_y);
            if magnitude > c.speed {
                velocity_x *= c.speed / magnitude;
                velocity_y *= c.speed / magnitude;
            }
            next.push(Boid {
                x: (b.x + velocity_x * c.dt).rem_euclid(c.width),
                y: (b.y + velocity_y * c.dt).rem_euclid(c.height),
                vx: velocity_x,
                vy: velocity_y,
            });
        }
        self.boids = next;
        self.tick += 1;
    }
    fn observe(&self) -> FlockStats {
        let (x, y) = self.boids.iter().fold((0.0, 0.0), |(x, y), b| {
            let speed = b.vx.hypot(b.vy);
            if speed > 0.0 {
                (x + b.vx / speed, y + b.vy / speed)
            } else {
                (x, y)
            }
        });
        FlockStats {
            tick: self.tick,
            population: self.boids.len(),
            polarization: if self.boids.is_empty() {
                0.0
            } else {
                x.hypot(y) / self.boids.len() as f64
            },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn config() -> FlockConfig {
        FlockConfig {
            width: 10.,
            height: 8.,
            radius: 3.,
            separation: 1.,
            speed: 2.,
            dt: 0.1,
        }
    }
    #[test]
    fn neighbors_match_brute_force_and_wrap() {
        let boids: Vec<_> = (0..100)
            .map(|i| Boid {
                x: (i as f64 * 1.73) % 10.,
                y: (i as f64 * 2.31) % 8.,
                vx: 0.2,
                vy: 0.1,
            })
            .collect();
        let flock = Flock::new(config(), boids).unwrap();
        for (i, a) in flock.boids.iter().enumerate() {
            let expected: Vec<_> = flock
                .boids
                .iter()
                .enumerate()
                .filter_map(|(j, b)| {
                    let x = Flock::delta(a.x, b.x, 10.);
                    let y = Flock::delta(a.y, b.y, 8.);
                    (i != j && x * x + y * y <= 9.).then_some(j)
                })
                .collect();
            assert_eq!(flock.neighbors(i).unwrap(), expected);
        }
        assert!(flock.neighbors(100).is_none());
    }
    #[test]
    fn movement_wraps_and_remains_bounded() {
        let mut f = Flock::new(
            config(),
            vec![Boid {
                x: 9.95,
                y: 1.,
                vx: 1.,
                vy: 0.,
            }],
        )
        .unwrap();
        f.step();
        assert!((f.snapshot()[0].x - 0.05).abs() < 1e-10);
        assert_eq!(f.observe().polarization, 1.);
        for _ in 0..100 {
            f.step();
        }
        assert!(f.snapshot()[0].x >= 0. && f.snapshot()[0].x < 10.);
    }
    #[test]
    fn repeated_steps_remain_finite_and_within_speed() {
        let boids: Vec<_> = (0..50)
            .map(|i| Boid {
                x: (i as f64 * 1.73) % 10.,
                y: (i as f64 * 2.31) % 8.,
                vx: 0.2,
                vy: 0.1,
            })
            .collect();
        let mut f = Flock::new(config(), boids).unwrap();
        for _ in 0..100 {
            f.step();
            for b in f.snapshot() {
                assert!([b.x, b.y, b.vx, b.vy].iter().all(|v| v.is_finite()));
                assert!((0.0..10.0).contains(&b.x) && (0.0..8.0).contains(&b.y));
                assert!(b.vx.hypot(b.vy) <= 2.0 + 1e-12);
            }
        }
    }
    #[test]
    fn invalid_inputs_are_rejected() {
        let mut c = config();
        c.radius = 0.;
        assert!(Flock::new(c, vec![]).is_err());
        assert!(
            Flock::new(
                config(),
                vec![Boid {
                    x: f64::NAN,
                    y: 0.,
                    vx: 0.,
                    vy: 0.
                }]
            )
            .is_err()
        );
    }
}
