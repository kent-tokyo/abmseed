//! Continuous pedestrian motion along supplied waypoints.
use crate::Model;
use serde::{Deserialize, Serialize};

pub type Point = [f64; 2];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Pedestrian {
    pub start: Point,
    /// The final waypoint is the exit. Intermediate points can route around obstacles.
    pub route: Vec<Point>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CrowdConfig {
    pub size: Point,
    pub radius: f64,
    pub speed: f64,
    pub dt: f64,
    /// Each obstacle is [lower corner, upper corner].
    pub obstacles: Vec<[Point; 2]>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct PedestrianState {
    pub position: Point,
    pub next_waypoint: usize,
    pub exit_tick: Option<u64>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct CrowdStats {
    pub tick: u64,
    pub active: usize,
    pub exited: usize,
    pub blocked_last_step: usize,
}

pub struct Crowd {
    config: CrowdConfig,
    routes: Vec<Vec<Point>>,
    states: Vec<PedestrianState>,
    tick: u64,
    blocked: usize,
}

fn segment_hits_box(from: Point, to: Point, bounds: [Point; 2]) -> bool {
    let (mut enter, mut leave) = (0.0_f64, 1.0_f64);
    for axis in 0..2 {
        let delta = to[axis] - from[axis];
        if delta == 0.0 {
            if from[axis] < bounds[0][axis] || from[axis] > bounds[1][axis] {
                return false;
            }
        } else {
            let a = (bounds[0][axis] - from[axis]) / delta;
            let b = (bounds[1][axis] - from[axis]) / delta;
            enter = enter.max(a.min(b));
            leave = leave.min(a.max(b));
            if enter > leave {
                return false;
            }
        }
    }
    true
}

fn segment_distance(from: Point, to: Point, point: Point) -> f64 {
    let [dx, dy] = [to[0] - from[0], to[1] - from[1]];
    let length = dx.hypot(dy);
    if length == 0.0 {
        return (point[0] - from[0]).hypot(point[1] - from[1]);
    }
    let fraction = (((point[0] - from[0]) * (dx / length) + (point[1] - from[1]) * (dy / length))
        / length)
        .clamp(0.0, 1.0);
    (point[0] - (from[0] + fraction * dx)).hypot(point[1] - (from[1] + fraction * dy))
}

/// Active pedestrians grouped into cells, to find those near a movement.
struct Nearby {
    size: f64,
    columns: usize,
    rows: usize,
    cells: Vec<Vec<usize>>,
}

impl Nearby {
    fn new(area: Point, reach: f64, states: &[PedestrianState]) -> Self {
        // Cells no smaller than `reach`, and no more of them than needed.
        let wanted = (area[0] * area[1] / (4 * states.len() + 64) as f64).sqrt();
        let size = reach.max(wanted);
        let limit = 4 * states.len() + 64;
        let columns = ((area[0] / size) as usize + 1).min(limit);
        let rows = ((area[1] / size) as usize + 1).min(limit / columns + 1);
        let mut nearby = Self {
            size,
            columns,
            rows,
            cells: vec![Vec::new(); columns * rows],
        };
        for (id, state) in states.iter().enumerate() {
            if state.exit_tick.is_none() {
                let cell = nearby.cell(state.position);
                nearby.cells[cell].push(id);
            }
        }
        nearby
    }
    /// Monotone in each coordinate, so a box of points maps to a box of cells.
    fn column(&self, x: f64) -> usize {
        ((x / self.size).max(0.0) as usize).min(self.columns - 1)
    }
    fn row(&self, y: f64) -> usize {
        ((y / self.size).max(0.0) as usize).min(self.rows - 1)
    }
    fn cell(&self, p: Point) -> usize {
        self.row(p[1]) * self.columns + self.column(p[0])
    }
    fn remove(&mut self, id: usize, at: Point) {
        let cell = self.cell(at);
        let index = self.cells[cell].iter().position(|&other| other == id);
        self.cells[cell].swap_remove(index.expect("active pedestrians are listed"));
    }
    /// Whether `test` holds for anyone within `margin` of the segment's box.
    fn any(&self, from: Point, to: Point, margin: f64, test: impl Fn(usize) -> bool) -> bool {
        let columns =
            self.column(from[0].min(to[0]) - margin)..=self.column(from[0].max(to[0]) + margin);
        (self.row(from[1].min(to[1]) - margin)..=self.row(from[1].max(to[1]) + margin)).any(|row| {
            columns.clone().any(|column| {
                self.cells[row * self.columns + column]
                    .iter()
                    .any(|&id| test(id))
            })
        })
    }
}

impl Crowd {
    pub fn new(mut config: CrowdConfig, people: Vec<Pedestrian>) -> Result<Self, &'static str> {
        let valid = |v: f64| (1e-9..=1e9).contains(&v);
        if ![
            config.size[0],
            config.size[1],
            config.radius,
            config.speed,
            config.dt,
        ]
        .into_iter()
        .all(valid)
            || config.size.iter().any(|&s| s < 2.0 * config.radius)
        {
            return Err("invalid crowd dimensions or motion parameters");
        }
        for [lower, upper] in &mut config.obstacles {
            for axis in 0..2 {
                if !(0.0 <= lower[axis]
                    && lower[axis] < upper[axis]
                    && upper[axis] <= config.size[axis])
                {
                    return Err("invalid obstacle bounds");
                }
                lower[axis] -= config.radius;
                upper[axis] += config.radius;
            }
        }
        let inside = |p: Point| {
            (0..2)
                .all(|axis| (config.radius..=config.size[axis] - config.radius).contains(&p[axis]))
        };
        let mut routes = Vec::new();
        let mut states: Vec<PedestrianState> = Vec::new();
        for person in people {
            if person.route.is_empty()
                || !inside(person.start)
                || !person.route.iter().copied().all(inside)
            {
                return Err("invalid pedestrian start or route");
            }
            let mut from = person.start;
            for &to in &person.route {
                if config
                    .obstacles
                    .iter()
                    .any(|&obstacle| segment_hits_box(from, to, obstacle))
                {
                    return Err("pedestrian route is obstructed");
                }
                from = to;
            }
            if states.iter().any(|state| {
                segment_distance(person.start, person.start, state.position) < 2.0 * config.radius
            }) {
                return Err("overlapping initial pedestrians");
            }
            routes.push(person.route);
            states.push(PedestrianState {
                position: person.start,
                next_waypoint: 0,
                exit_tick: None,
            });
        }
        Ok(Self {
            config,
            routes,
            states,
            tick: 0,
            blocked: 0,
        })
    }
    pub fn snapshot(&self) -> &[PedestrianState] {
        &self.states
    }
}

impl Model for Crowd {
    type Output = CrowdStats;

    fn step(&mut self) {
        let count = self.states.len();
        self.blocked = 0;
        let config = &self.config;
        // A little more than the collision distance, against rounding.
        let margin = 2.0 * config.radius * (1.0 + 1e-9) + 1e-9 * config.size[0].max(config.size[1]);
        let reach = margin + config.speed * config.dt;
        let mut nearby = Nearby::new(config.size, reach, &self.states);
        for offset in 0..count {
            // Rotate the first mover so identical input order does not always win.
            let id = (offset + (self.tick % count as u64) as usize) % count;
            let state = &self.states[id];
            if state.exit_tick.is_some() {
                continue;
            }
            let from = state.position;
            let goal = self.routes[id][state.next_waypoint];
            let dx = goal[0] - from[0];
            let dy = goal[1] - from[1];
            let distance = dx.hypot(dy);
            let advance = self.config.speed * self.config.dt;
            let reached = distance <= advance;
            let to = if reached {
                goal
            } else {
                let fraction = advance / distance;
                [from[0] + dx * fraction, from[1] + dy * fraction]
            };
            let blocked = nearby.any(from, to, margin, |other| {
                other != id
                    && segment_distance(from, to, self.states[other].position)
                        < 2.0 * self.config.radius
            });
            if blocked {
                self.blocked += 1;
                continue;
            }
            nearby.remove(id, from);
            let state = &mut self.states[id];
            state.position = to;
            if reached {
                state.next_waypoint += 1;
                if state.next_waypoint == self.routes[id].len() {
                    state.exit_tick = Some(self.tick + 1);
                }
            }
            if state.exit_tick.is_none() {
                let cell = nearby.cell(to);
                nearby.cells[cell].push(id);
            }
        }
        self.tick += 1;
    }

    fn observe(&self) -> CrowdStats {
        let exited = self
            .states
            .iter()
            .filter(|state| state.exit_tick.is_some())
            .count();
        CrowdStats {
            tick: self.tick,
            active: self.states.len() - exited,
            exited,
            blocked_last_step: self.blocked,
        }
    }
}
