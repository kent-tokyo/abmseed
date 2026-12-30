//! Ants that carry food to a nest and mark the way with pheromone.
use abmseed_core::{BoundaryCondition, Field2D, Model, sample};
use serde::Serialize;

/// Random stream for the direction an ant takes.
const STREAM: u32 = 16;
/// Largest number of ants or cells.
const LIMIT: u32 = 1 << 20;
/// The eight headings, clockwise from north.
const STEPS: [(i64, i64); 8] = [
    (0, -1),
    (1, -1),
    (1, 0),
    (1, 1),
    (0, 1),
    (-1, 1),
    (-1, 0),
    (-1, -1),
];
/// Chance in percent that a searching ant ignores the pheromone.
const EXPLORE: u32 = 10;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct Forager {
    pub x: u32,
    pub y: u32,
    pub heading: u8,
    pub carrying: bool,
}

/// A square patch of food: every cell within `radius` steps of (x, y) in each
/// direction receives `units`.
#[derive(Debug, Clone, Copy)]
pub struct FoodSource {
    pub x: u32,
    pub y: u32,
    pub radius: u32,
    pub units: u32,
}

#[derive(Debug, Clone)]
pub struct AntForaging {
    width: u32,
    height: u32,
    evaporation: f64,
    diffusion: f64,
    food: Vec<u32>,
    pheromone: Field2D,
    ants: Vec<Forager>,
    delivered: u64,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct ForagingStats {
    pub tick: u64,
    pub delivered: u64,
    pub carrying: u32,
    pub food_left: u64,
    pub pheromone: f64,
}

impl AntForaging {
    /// The nest is the middle cell and three food patches sit near the corners.
    pub fn new(
        width: u32,
        height: u32,
        ants: u32,
        evaporation: f64,
        diffusion: f64,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if width < 10 || height < 10 {
            return Err("grid must be at least 10 x 10");
        }
        let source = |x, y| FoodSource {
            x,
            y,
            radius: width.min(height) / 20,
            units: 20,
        };
        let sources = [
            source(width / 5, height / 5),
            source(width * 4 / 5, height / 4),
            source(width / 2, height * 7 / 8),
        ];
        Self::with_food(width, height, ants, evaporation, diffusion, &sources, seed)
    }

    pub fn with_food(
        width: u32,
        height: u32,
        ants: u32,
        evaporation: f64,
        diffusion: f64,
        sources: &[FoodSource],
        seed: u64,
    ) -> Result<Self, &'static str> {
        let area = width.checked_mul(height).filter(|&a| a <= LIMIT);
        let area = area.filter(|_| width >= 3 && height >= 3);
        let area = area.ok_or("grid out of range")?;
        if ants == 0 || ants > LIMIT {
            return Err("ants out of range");
        }
        if !(0.0..=1.0).contains(&evaporation) || !(0.0..=1.0).contains(&diffusion) {
            return Err("rate must be between 0 and 1");
        }
        let mut food = vec![0_u32; area as usize];
        for s in sources {
            if s.x >= width || s.y >= height {
                return Err("food source outside the grid");
            }
            for y in s.y.saturating_sub(s.radius)..=s.y.saturating_add(s.radius).min(height - 1) {
                for x in s.x.saturating_sub(s.radius)..=s.x.saturating_add(s.radius).min(width - 1)
                {
                    let cell = &mut food[(y * width + x) as usize];
                    *cell = cell.saturating_add(s.units);
                }
            }
        }
        let ants = (0..ants)
            .map(|id| Forager {
                x: width / 2,
                y: height / 2,
                heading: (id % 8) as u8,
                carrying: false,
            })
            .collect();
        Ok(Self {
            width,
            height,
            evaporation,
            diffusion,
            food,
            pheromone: Field2D::new(width, height, BoundaryCondition::Reflective)?,
            ants,
            delivered: 0,
            seed,
            tick: 0,
        })
    }

    pub fn nest(&self) -> (u32, u32) {
        (self.width / 2, self.height / 2)
    }
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
    /// Food units per cell, row-major.
    pub fn food(&self) -> &[u32] {
        &self.food
    }
    /// Pheromone per cell, row-major.
    pub fn pheromone(&self) -> &[f64] {
        self.pheromone.values()
    }
    pub fn ants(&self) -> &[Forager] {
        &self.ants
    }

    fn target(&self, ant: Forager, heading: u8) -> Option<(u32, u32)> {
        let (dx, dy) = STEPS[usize::from(heading)];
        let edge = BoundaryCondition::Absorbing;
        Some((
            edge.resolve(i64::from(ant.x) + dx, self.width)?,
            edge.resolve(i64::from(ant.y) + dy, self.height)?,
        ))
    }

    /// Move one step: home when carrying, otherwise up the pheromone trail.
    fn advance(&self, id: u32, mut ant: Forager) -> Forager {
        let (nx, ny) = self.nest();
        let (x, y) = if ant.carrying {
            ant.heading = (0..8)
                .filter_map(|h| Some((h, self.target(ant, h)?)))
                .min_by_key(|&(_, (x, y))| {
                    let dx = u64::from(x.abs_diff(nx));
                    let dy = u64::from(y.abs_diff(ny));
                    dx * dx + dy * dy
                })
                .map_or(ant.heading, |(h, _)| h);
            self.target(ant, ant.heading).unwrap_or((ant.x, ant.y))
        } else {
            let mut ahead = [(0_u8, (0_u32, 0_u32), 0.0_f64); 3];
            let mut open = 0;
            for turn in [7, 0, 1] {
                let heading = (ant.heading + turn) % 8;
                if let Some((x, y)) = self.target(ant, heading)
                    && let Some(level) = self.pheromone.get(x, y)
                {
                    ahead[open] = (heading, (x, y), level);
                    open += 1;
                }
            }
            if open == 0 {
                ant.heading = (ant.heading + 4) % 8;
                return ant;
            }
            let ahead = &ahead[..open];
            let explore = sample(self.seed, self.tick, id, STREAM, 100) < EXPLORE;
            let best = ahead.iter().fold(0.0_f64, |m, a| m.max(a.2));
            let mut choices = [ahead[0]; 3];
            let mut count = 0;
            for &a in ahead.iter().filter(|a| explore || a.2 >= best) {
                choices[count] = a;
                count += 1;
            }
            let pick = sample(self.seed, self.tick, id, STREAM + 100, count as u32);
            ant.heading = choices[pick as usize].0;
            choices[pick as usize].1
        };
        (ant.x, ant.y) = (x, y);
        ant
    }
}

impl Model for AntForaging {
    type Output = ForagingStats;
    fn step(&mut self) {
        let nest = self.nest();
        for id in 0..self.ants.len() {
            let mut ant = self.ants[id];
            if ant.carrying {
                self.pheromone
                    .add(ant.x, ant.y, 1.0)
                    .expect("ant is on the grid");
            }
            ant = self.advance(id as u32, ant);
            let cell = (ant.y * self.width + ant.x) as usize;
            if ant.carrying && (ant.x, ant.y) == nest {
                ant.carrying = false;
                ant.heading = (ant.heading + 4) % 8;
                self.delivered += 1;
            } else if !ant.carrying && self.food[cell] > 0 && (ant.x, ant.y) != nest {
                self.food[cell] -= 1;
                ant.carrying = true;
                ant.heading = (ant.heading + 4) % 8;
            }
            self.ants[id] = ant;
        }
        self.pheromone
            .evaporate(self.evaporation)
            .expect("rate was validated");
        self.pheromone
            .diffuse(self.diffusion)
            .expect("rate was validated");
        self.tick += 1;
    }
    fn observe(&self) -> ForagingStats {
        ForagingStats {
            tick: self.tick,
            delivered: self.delivered,
            carrying: self.ants.iter().filter(|a| a.carrying).count() as u32,
            food_left: self.food.iter().map(|&f| u64::from(f)).sum(),
            pheromone: self.pheromone.total(),
        }
    }
}
