//! Property-based tests: at least 10,000 generated cases per built-in model.
//!
//! Each property compares the model with an independent reference transition
//! written from `docs/model-specifications.md` and checks the invariants listed
//! there. A failure prints the seed, the case index and a command that re-runs
//! that single case; see `tests/common/mod.rs`.
// `ensure!` negates float comparisons on purpose so that NaN fails the check.
#![allow(clippy::neg_cmp_op_on_partial_ord, clippy::needless_range_loop)]
mod common;

use abmseed_core::{draw, sample};
use abmseed_models::{
    Boid, Crowd, CrowdConfig, Event, Exchange, ExchangeCheckpoint, Flock, FlockCheckpoint,
    FlockConfig, Market, MarketStats, Model, Pedestrian, PedestrianState, Point, Schelling,
    SchellingCheckpoint,
};
use common::{Gen, check};
use std::cmp::Reverse;

const CASES: u64 = 10_000;
const BINARY: &str = "properties";

macro_rules! ensure {
    ($cond:expr, $($fmt:tt)+) => {
        if !$cond {
            return Err(format!($($fmt)+));
        }
    };
}

// ---------------------------------------------------------------- Schelling

#[derive(Debug)]
struct SchellingCase {
    width: u32,
    height: u32,
    cells: Vec<u8>,
    threshold: u8,
    seed: u64,
    steps: u32,
}

fn gen_schelling(g: &mut Gen) -> SchellingCase {
    let (width, height) = (g.range(3, 8), g.range(3, 8));
    let density = g.range(0, 100);
    let cells = (0..width * height)
        .map(|_| {
            if g.percent(density) {
                1 + g.below(2) as u8
            } else {
                0
            }
        })
        .collect();
    SchellingCase {
        width,
        height,
        cells,
        threshold: g.range(0, 100) as u8,
        seed: g.seed(),
        steps: g.range(1, 6),
    }
}

/// Coordinate-based periodic Moore neighborhood.
fn moore_counts(cells: &[u8], width: u32, height: u32, pos: usize) -> (u32, u32) {
    let (w, h) = (width as i64, height as i64);
    let (x, y) = (pos as i64 % w, pos as i64 / w);
    let (mut same, mut occupied) = (0, 0);
    for dy in -1..=1 {
        for dx in -1..=1 {
            if (dx, dy) == (0, 0) {
                continue;
            }
            let other = cells[((y + dy).rem_euclid(h) * w + (x + dx).rem_euclid(w)) as usize];
            occupied += u32::from(other != 0);
            same += u32::from(other != 0 && other == cells[pos]);
        }
    }
    (same, occupied)
}

/// Synchronous reference transition. Returns (unhappy count, moves).
fn schelling_reference(
    c: &SchellingCase,
    cells: &mut [u8],
    positions: &mut [usize],
    tick: u64,
) -> (u32, u32) {
    let vacant: Vec<usize> = (0..cells.len()).filter(|&i| cells[i] == 0).collect();
    let mut bids: Vec<Vec<usize>> = vec![Vec::new(); cells.len()];
    let mut unhappy = 0;
    for (id, &from) in positions.iter().enumerate() {
        let (s, n) = moore_counts(cells, c.width, c.height, from);
        // s / n < t / 100, cross-multiplied in exact integers.
        if n > 0 && u64::from(s) * 100 < u64::from(c.threshold) * u64::from(n) {
            unhappy += 1;
            if !vacant.is_empty() {
                let k = sample(c.seed, tick, id as u32, 2, vacant.len() as u32) as usize;
                bids[vacant[k]].push(id);
            }
        }
    }
    let before = cells.to_vec();
    let mut moves = 0;
    for (target, group) in bids.iter().enumerate() {
        let winner = group
            .iter()
            .copied()
            .max_by_key(|&id| (draw(c.seed, tick, id as u32, 3), Reverse(id)));
        if let Some(id) = winner {
            cells[target] = before[positions[id]];
            cells[positions[id]] = 0;
            positions[id] = target;
            moves += 1;
        }
    }
    (unhappy, moves)
}

fn schelling_property(c: &SchellingCase) -> Result<(), String> {
    let mut model = Schelling::from_cells(c.width, c.height, c.cells.clone(), c.threshold, c.seed)
        .map_err(|e| format!("valid input rejected: {e}"))?;
    let replay = model.clone();
    let mut cells = c.cells.clone();
    let mut positions: Vec<usize> = (0..cells.len()).filter(|&i| cells[i] != 0).collect();
    let groups: Vec<u8> = positions.iter().map(|&p| cells[p]).collect();
    let count = |cells: &[u8], g: u8| cells.iter().filter(|&&x| x == g).count();
    let totals = [count(&cells, 1), count(&cells, 2)];
    for tick in 0..u64::from(c.steps) {
        let observed = model.observe();
        let (unhappy, moves) = schelling_reference(c, &mut cells, &mut positions, tick);
        ensure!(
            observed.unhappy_count == unhappy,
            "tick {tick}: unhappy {} != {unhappy}",
            observed.unhappy_count
        );
        model.step();
        ensure!(
            model.snapshot() == cells.as_slice(),
            "tick {tick}: grid differs from reference"
        );
        let ids: Vec<usize> = model
            .agent_positions()
            .iter()
            .map(|&p| p as usize)
            .collect();
        ensure!(
            ids == positions,
            "tick {tick}: agent positions differ from reference"
        );
        let stats = model.observe();
        ensure!(
            stats.moves == moves,
            "tick {tick}: moves {} != {moves}",
            stats.moves
        );
        ensure!(
            stats.population as usize == groups.len(),
            "population changed"
        );
        ensure!(stats.tick == tick + 1, "tick counter");
        ensure!(
            [count(model.snapshot(), 1), count(model.snapshot(), 2)] == totals,
            "group sizes changed"
        );
        let mut seen = vec![false; cells.len()];
        for (id, &p) in ids.iter().enumerate() {
            ensure!(!seen[p], "two agents share cell {p}");
            seen[p] = true;
            ensure!(
                model.snapshot()[p] == groups[id],
                "agent {id} changed group"
            );
        }
        if let Some(share) = stats.same_neighbor_share {
            ensure!((0.0..=1.0).contains(&share), "share out of range: {share}");
        }
    }
    // Determinism and checkpoint resumption through JSON.
    let mut again = replay;
    let half = c.steps / 2;
    again.run(half);
    let json = serde_json::to_string(&again.checkpoint()).unwrap();
    let checkpoint: SchellingCheckpoint = serde_json::from_str(&json).unwrap();
    let mut resumed = Schelling::from_checkpoint(checkpoint).map_err(|e| e.to_string())?;
    resumed.run(c.steps - half);
    ensure!(
        resumed.snapshot() == model.snapshot(),
        "resumed run differs"
    );
    ensure!(
        resumed.agent_positions() == model.agent_positions(),
        "resumed ids differ"
    );
    ensure!(
        resumed.observe() == model.observe(),
        "resumed observation differs"
    );
    Ok(())
}

#[test]
fn schelling_matches_reference_and_conserves_population() {
    check(
        BINARY,
        "schelling_matches_reference_and_conserves_population",
        CASES,
        gen_schelling,
        schelling_property,
    );
}

// ---------------------------------------------------------------- Exchange

#[derive(Debug)]
struct ExchangeCase {
    balances: Vec<u64>,
    minimum: u64,
    seed: u64,
    tick: u64,
    steps: u32,
}

fn gen_exchange(g: &mut Gen) -> ExchangeCase {
    let n = g.range(2, 12) as usize;
    let mut balances = vec![10u64; n];
    if g.percent(75) {
        // Random distribution with total 10 n, including zero balances.
        balances.fill(0);
        for _ in 0..10 * n {
            balances[g.below(n as u32) as usize] += 1;
        }
    }
    let minimum = if g.percent(80) {
        u64::from(g.range(1, 15))
    } else {
        g.u64().max(1)
    };
    ExchangeCase {
        balances,
        minimum,
        seed: g.seed(),
        tick: if g.percent(50) { 0 } else { g.u64() >> 2 },
        steps: g.range(1, 10),
    }
}

fn exchange_property(c: &ExchangeCase) -> Result<(), String> {
    let n = c.balances.len();
    let checkpoint = ExchangeCheckpoint {
        format_version: 1,
        engine_version: env!("CARGO_PKG_VERSION").into(),
        balances: c.balances.clone(),
        minimum: c.minimum.to_string(),
        seed: c.seed.to_string(),
        tick: c.tick.to_string(),
    };
    let mut model = Exchange::from_checkpoint(checkpoint).map_err(|e| e.to_string())?;
    let total = 10 * n as u64;
    let mut balance = c.balances.clone();
    for step in 0..u64::from(c.steps) {
        let tick = c.tick + step;
        // Reference: every agent with balance >= minimum pays 1 to a uniformly
        // chosen other agent; all transfers are applied simultaneously.
        let mut next = balance.clone();
        for id in 0..n {
            if balance[id] >= c.minimum {
                let k = sample(c.seed, tick, id as u32, 4, n as u32 - 1) as usize;
                let to = if k >= id { k + 1 } else { k };
                ensure!(to != id && to < n, "invalid recipient");
                next[id] -= 1;
                next[to] += 1;
            }
        }
        model.step();
        ensure!(
            model.balances() == next.as_slice(),
            "tick {tick}: balances differ from reference"
        );
        ensure!(next.iter().sum::<u64>() == total, "total wealth changed");
        for id in 0..n {
            // Non-negativity in the strong form: nobody falls below min(b, minimum - 1).
            ensure!(
                next[id] >= balance[id].min(c.minimum - 1),
                "agent {id} fell below its floor"
            );
        }
        balance = next;
        let w = model.observe();
        ensure!(
            w.total == total && w.tick == tick + 1,
            "observation total/tick"
        );
        ensure!(
            w.empty == balance.iter().filter(|&&b| b == 0).count(),
            "empty count"
        );
        // Gini as mean absolute difference: sum_ij |x_i - x_j| / (2 n total).
        let diff: u64 = balance
            .iter()
            .flat_map(|a| balance.iter().map(move |b| a.abs_diff(*b)))
            .sum();
        let gini = diff as f64 / (2.0 * n as f64 * total as f64);
        ensure!((w.gini - gini).abs() <= 1e-12, "gini {} != {gini}", w.gini);
        ensure!((0.0..1.0).contains(&w.gini), "gini out of range");
    }
    let resumed = Exchange::from_checkpoint(model.checkpoint()).map_err(|e| e.to_string())?;
    ensure!(
        resumed.balances() == model.balances(),
        "checkpoint round trip"
    );
    Ok(())
}

#[test]
fn exchange_conserves_wealth_and_stays_non_negative() {
    check(
        BINARY,
        "exchange_conserves_wealth_and_stays_non_negative",
        CASES,
        gen_exchange,
        exchange_property,
    );
}

// ---------------------------------------------------------------- Market

#[derive(Debug, Clone, Copy)]
enum Op {
    Next,
    Leave(u32),
    Restock { delay: u64, quantity: u32 },
}

#[derive(Debug)]
struct MarketCase {
    buyers: u32,
    stock: u32,
    seed: u64,
    ops: Vec<Op>,
}

fn gen_market(g: &mut Gen) -> MarketCase {
    let buyers = g.range(0, 12);
    let ops = (0..g.range(0, 80))
        .map(|_| match g.below(100) {
            0..60 => Op::Next,
            60..75 => Op::Leave(g.range(0, buyers + 1)),
            _ => Op::Restock {
                delay: u64::from(if g.percent(30) { 0 } else { g.range(0, 40) }),
                quantity: g.range(0, 6),
            },
        })
        .collect();
    MarketCase {
        buyers,
        stock: g.range(0, 5),
        seed: g.seed(),
        ops,
    }
}

/// Linear-scan event list ordered by (time, priority, insertion serial).
struct ReferenceQueue {
    now: u64,
    serial: u64,
    events: Vec<(u64, u16, u64, Event)>,
}
impl ReferenceQueue {
    fn push(&mut self, time: u64, priority: u16, event: Event) {
        self.events.push((time, priority, self.serial, event));
        self.serial += 1;
    }
    fn order(&mut self, seed: u64, id: u32) {
        let time = self.now + 1 + u64::from(sample(seed, self.now, id, 5, 32));
        self.push(time, 1, Event::Buy(id));
    }
    fn pop(&mut self) -> Option<(u64, Event)> {
        let index = (0..self.events.len()).min_by_key(|&i| {
            let (t, p, s, _) = self.events[i];
            (t, p, s)
        })?;
        let (time, _, _, event) = self.events.remove(index);
        self.now = time;
        Some((time, event))
    }
}

fn market_property(c: &MarketCase) -> Result<(), String> {
    let mut market = Market::new(c.buyers, c.stock, c.seed).map_err(|e| e.to_string())?;
    let mut queue = ReferenceQueue {
        now: 0,
        serial: 0,
        events: Vec::new(),
    };
    for id in 0..c.buyers {
        queue.order(c.seed, id);
    }
    let mut stats = MarketStats {
        stock: c.stock.into(),
        ..Default::default()
    };
    let mut active = vec![true; c.buyers as usize];
    let mut restocks = 0u64;
    for (step, &op) in c.ops.iter().enumerate() {
        match op {
            Op::Leave(id) => {
                let expected = active.get(id as usize).copied().unwrap_or(false);
                if expected {
                    active[id as usize] = false;
                    queue.events.retain(|e| e.3 != Event::Buy(id));
                }
                ensure!(market.leave(id) == expected, "step {step}: leave({id})");
            }
            Op::Restock { delay, quantity } => {
                market
                    .restock(queue.now + delay, quantity)
                    .map_err(|e| e.to_string())?;
                queue.push(queue.now + delay, 0, Event::Restock(quantity));
            }
            Op::Next => {
                let previous = queue.now;
                let expected = queue.pop();
                let actual = market.next_event().map_err(|e| e.to_string())?;
                ensure!(
                    actual == expected,
                    "step {step}: event {actual:?} != {expected:?}"
                );
                let Some((time, event)) = expected else {
                    continue;
                };
                ensure!(time >= previous, "time went backwards");
                stats.time = time;
                stats.processed += 1;
                match event {
                    Event::Restock(q) => {
                        restocks += 1;
                        stats.stock += u64::from(q);
                        stats.supplied += u64::from(q);
                    }
                    Event::Buy(id) => {
                        ensure!(active[id as usize], "departed buyer {id} acted");
                        if stats.stock > 0 {
                            stats.stock -= 1;
                            stats.sold += 1;
                        } else {
                            stats.missed += 1;
                        }
                        queue.order(c.seed, id);
                    }
                }
            }
        }
        let actual = market.run_events(0).map_err(|e| e.to_string())?;
        ensure!(
            actual == stats,
            "step {step}: stats {actual:?} != {stats:?}"
        );
        ensure!(
            stats.stock + stats.sold == u64::from(c.stock) + stats.supplied,
            "inventory balance"
        );
        ensure!(
            stats.processed == stats.sold + stats.missed + restocks,
            "event accounting"
        );
    }
    // After every buyer leaves, only the scheduled deliveries remain.
    for id in 0..c.buyers {
        ensure!(market.leave(id) == active[id as usize], "final leave({id})");
    }
    let remaining = queue
        .events
        .iter()
        .filter(|e| matches!(e.3, Event::Restock(_)))
        .count();
    let mut drained = 0;
    while let Some((_, event)) = market.next_event().map_err(|e| e.to_string())? {
        ensure!(
            matches!(event, Event::Restock(_)),
            "buy after all buyers left"
        );
        drained += 1;
    }
    ensure!(drained == remaining, "drained {drained} != {remaining}");
    Ok(())
}

#[test]
fn market_matches_reference_queue_and_balances_inventory() {
    check(
        BINARY,
        "market_matches_reference_queue_and_balances_inventory",
        CASES,
        gen_market,
        market_property,
    );
}

// ---------------------------------------------------------------- Flock

#[derive(Debug)]
struct FlockCase {
    config: FlockConfig,
    boids: Vec<Boid>,
    steps: u32,
}

fn gen_flock(g: &mut Gen) -> FlockCase {
    let (width, height) = (g.float(2.0, 20.0), g.float(2.0, 20.0));
    let radius = width.min(height) * g.float(0.05, 0.5);
    let config = FlockConfig {
        width,
        height,
        radius,
        separation: radius * g.float(0.01, 1.0),
        speed: g.float(0.1, 3.0),
        dt: g.float(0.01, 0.5),
    };
    let clustered = g.percent(30);
    let (cx, cy) = (g.float(0.0, width), g.float(0.0, height));
    let boids = (0..g.range(0, 12))
        .map(|_| {
            let (x, y) = if clustered {
                // Close pairs exercise separation and wrap-around at the edges.
                let x = (cx + g.float(-0.5, 0.5) * config.separation).rem_euclid(width);
                let y = (cy + g.float(-0.5, 0.5) * config.separation).rem_euclid(height);
                (
                    if x < width { x } else { 0.0 },
                    if y < height { y } else { 0.0 },
                )
            } else {
                (g.float(0.0, width), g.float(0.0, height))
            };
            let angle = g.float(0.0, std::f64::consts::TAU);
            let magnitude = config.speed * g.float(0.0, 0.999);
            Boid {
                x,
                y,
                vx: magnitude * angle.cos(),
                vy: magnitude * angle.sin(),
            }
        })
        .collect();
    FlockCase {
        config,
        boids,
        steps: g.range(1, 6),
    }
}

fn periodic_delta(a: f64, b: f64, size: f64) -> f64 {
    (b - a + size / 2.0).rem_euclid(size) - size / 2.0
}

/// All-pairs neighbor search, ascending by ID.
fn brute_neighbors(c: &FlockConfig, boids: &[Boid], id: usize) -> Vec<usize> {
    let a = boids[id];
    (0..boids.len())
        .filter(|&j| {
            let x = periodic_delta(a.x, boids[j].x, c.width);
            let y = periodic_delta(a.y, boids[j].y, c.height);
            j != id && x * x + y * y <= c.radius * c.radius
        })
        .collect()
}

/// Reference update: cohesion 0.01, alignment 0.05, separation 0.1, then speed cap.
fn flock_reference(c: &FlockConfig, boids: &[Boid]) -> Vec<Boid> {
    (0..boids.len())
        .map(|id| {
            let b = boids[id];
            let near = brute_neighbors(c, boids, id);
            let (mut dx, mut dy, mut vx, mut vy, mut sx, mut sy) = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
            for &j in &near {
                let o = boids[j];
                let x = periodic_delta(b.x, o.x, c.width);
                let y = periodic_delta(b.y, o.y, c.height);
                dx += x;
                dy += y;
                vx += o.vx;
                vy += o.vy;
                let d2 = x * x + y * y;
                if d2 > 0.0 && d2 < c.separation * c.separation {
                    sx -= x / d2.max(1e-200);
                    sy -= y / d2.max(1e-200);
                }
            }
            let any = f64::from(!near.is_empty());
            let n = near.len().max(1) as f64;
            let mut ux = b.vx + 0.01 * dx / n + 0.05 * (vx / n - b.vx) * any + 0.1 * sx;
            let mut uy = b.vy + 0.01 * dy / n + 0.05 * (vy / n - b.vy) * any + 0.1 * sy;
            let m = ux.hypot(uy);
            if m > c.speed {
                ux *= c.speed / m;
                uy *= c.speed / m;
            }
            let wrap = |v: f64, size: f64| {
                let r = v.rem_euclid(size);
                if r < size { r } else { 0.0 }
            };
            Boid {
                x: wrap(b.x + ux * c.dt, c.width),
                y: wrap(b.y + uy * c.dt, c.height),
                vx: ux,
                vy: uy,
            }
        })
        .collect()
}

fn flock_property(c: &FlockCase) -> Result<(), String> {
    let cfg = c.config;
    let mut flock =
        Flock::new(cfg, c.boids.clone()).map_err(|e| format!("valid input rejected: {e}"))?;
    let mut boids = c.boids.clone();
    for tick in 0..c.steps {
        for id in 0..boids.len() {
            ensure!(
                flock.neighbors(id) == Some(brute_neighbors(&cfg, &boids, id)),
                "tick {tick}: neighbors of {id}"
            );
        }
        boids = flock_reference(&cfg, &boids);
        flock.step();
        ensure!(
            flock.snapshot() == boids.as_slice(),
            "tick {tick}: state differs from reference"
        );
        for (id, b) in boids.iter().enumerate() {
            ensure!(
                [b.x, b.y, b.vx, b.vy].iter().all(|v| v.is_finite()),
                "boid {id} not finite"
            );
            ensure!(
                (0.0..cfg.width).contains(&b.x) && (0.0..cfg.height).contains(&b.y),
                "boid {id} outside the torus: {b:?}"
            );
            ensure!(
                b.vx.hypot(b.vy) <= cfg.speed + 1e-12,
                "boid {id} exceeds speed"
            );
        }
        let stats = flock.observe();
        ensure!(stats.population == c.boids.len(), "population changed");
        ensure!(
            (0.0..=1.0 + 1e-12).contains(&stats.polarization),
            "polarization out of range"
        );
    }
    let json = serde_json::to_string(&flock.checkpoint()).unwrap();
    let checkpoint: FlockCheckpoint = serde_json::from_str(&json).unwrap();
    let resumed =
        Flock::from_checkpoint(checkpoint).map_err(|e| format!("checkpoint rejected: {e}"))?;
    ensure!(
        resumed.snapshot() == flock.snapshot(),
        "checkpoint changed state"
    );
    Ok(())
}

#[test]
fn flock_matches_brute_force_reference_and_stays_on_torus() {
    check(
        BINARY,
        "flock_matches_brute_force_reference_and_stays_on_torus",
        CASES,
        gen_flock,
        flock_property,
    );
}

// ---------------------------------------------------------------- Crowd

#[derive(Debug)]
struct CrowdCase {
    config: CrowdConfig,
    people: Vec<Pedestrian>,
    steps: u32,
}

fn gen_crowd(g: &mut Gen) -> CrowdCase {
    let size = [g.float(4.0, 16.0), g.float(4.0, 16.0)];
    let mut config = CrowdConfig {
        size,
        radius: g.float(0.1, 0.6),
        speed: g.float(0.2, 2.0),
        dt: g.float(0.05, 1.0),
        obstacles: Vec::new(),
    };
    for _ in 0..g.range(0, 2) {
        let lower = [g.float(0.0, size[0] - 1.0), g.float(0.0, size[1] - 1.0)];
        let upper = [
            lower[0] + g.float(0.2, (size[0] - lower[0]).min(3.0)),
            lower[1] + g.float(0.2, (size[1] - lower[1]).min(3.0)),
        ];
        config.obstacles.push([lower, upper]);
    }
    let r = config.radius;
    let point = |g: &mut Gen| [g.float(r, size[0] - r), g.float(r, size[1] - r)];
    let mut people: Vec<Pedestrian> = Vec::new();
    for _ in 0..g.range(0, 8) {
        // Keep the first candidate that forms a valid scenario with those accepted.
        for _ in 0..6 {
            let start = point(g);
            let route = (0..g.range(1, 3)).map(|_| point(g)).collect();
            let mut trial = people.clone();
            trial.push(Pedestrian { start, route });
            if Crowd::new(config.clone(), trial.clone()).is_ok() {
                people = trial;
                break;
            }
        }
    }
    CrowdCase {
        config,
        people,
        steps: g.range(1, 25),
    }
}

fn segment_point_distance(from: Point, to: Point, p: Point) -> f64 {
    let [dx, dy] = [to[0] - from[0], to[1] - from[1]];
    let length = dx.hypot(dy);
    if length == 0.0 {
        return (p[0] - from[0]).hypot(p[1] - from[1]);
    }
    let f = (((p[0] - from[0]) * (dx / length) + (p[1] - from[1]) * (dy / length)) / length)
        .clamp(0.0, 1.0);
    (p[0] - (from[0] + f * dx)).hypot(p[1] - (from[1] + f * dy))
}

/// Sequential reference: movers rotate by tick; a move is blocked when its swept
/// segment passes within 2r of any active pedestrian's current position.
fn crowd_reference(c: &CrowdCase, states: &mut [PedestrianState], tick: u64) -> usize {
    let n = states.len();
    let mut blocked = 0;
    for offset in 0..n {
        let id = (offset + (tick % n as u64) as usize) % n;
        if states[id].exit_tick.is_some() {
            continue;
        }
        let route = &c.people[id].route;
        let (from, goal) = (states[id].position, route[states[id].next_waypoint]);
        let distance = (goal[0] - from[0]).hypot(goal[1] - from[1]);
        let advance = c.config.speed * c.config.dt;
        let reached = distance <= advance;
        let to = if reached {
            goal
        } else {
            let f = advance / distance;
            [
                from[0] + (goal[0] - from[0]) * f,
                from[1] + (goal[1] - from[1]) * f,
            ]
        };
        if (0..n).any(|o| {
            o != id
                && states[o].exit_tick.is_none()
                && segment_point_distance(from, to, states[o].position) < 2.0 * c.config.radius
        }) {
            blocked += 1;
            continue;
        }
        states[id].position = to;
        if reached {
            states[id].next_waypoint += 1;
            if states[id].next_waypoint == route.len() {
                states[id].exit_tick = Some(tick + 1);
            }
        }
    }
    blocked
}

fn crowd_property(c: &CrowdCase) -> Result<(), String> {
    let mut crowd = Crowd::new(c.config.clone(), c.people.clone()).map_err(|e| e.to_string())?;
    let r = c.config.radius;
    let eps = 1e-9;
    let mut states = crowd.snapshot().to_vec();
    for tick in 0..u64::from(c.steps) {
        let before = states.clone();
        let blocked = crowd_reference(c, &mut states, tick);
        crowd.step();
        ensure!(
            crowd.snapshot() == states.as_slice(),
            "tick {tick}: state differs from reference"
        );
        let stats = crowd.observe();
        ensure!(
            stats.blocked_last_step == blocked,
            "tick {tick}: blocked count"
        );
        ensure!(
            stats.active + stats.exited == c.people.len(),
            "population changed"
        );
        let advance = c.config.speed * c.config.dt;
        for (id, (s, b)) in states.iter().zip(&before).enumerate() {
            let p = s.position;
            ensure!(
                s.next_waypoint >= b.next_waypoint && s.next_waypoint <= c.people[id].route.len(),
                "waypoint index of {id}"
            );
            if b.exit_tick.is_some() {
                ensure!(s == b, "exited pedestrian {id} changed");
            }
            if let Some(t) = s.exit_tick {
                ensure!(b.exit_tick.is_some() || t == tick + 1, "exit tick of {id}");
                ensure!(
                    p == *c.people[id].route.last().unwrap(),
                    "{id} exited away from the exit"
                );
            }
            let moved = (p[0] - b.position[0]).hypot(p[1] - b.position[1]);
            ensure!(
                moved <= advance * (1.0 + 1e-12) + eps,
                "{id} moved {moved} > {advance}"
            );
            for axis in 0..2 {
                ensure!(
                    p[axis] >= r - eps && p[axis] <= c.config.size[axis] - r + eps,
                    "{id} left the room"
                );
            }
            for &[lo, hi] in &c.config.obstacles {
                let inside = (0..2).all(|a| p[a] > lo[a] - r + eps && p[a] < hi[a] + r - eps);
                ensure!(!inside, "{id} entered an obstacle");
            }
        }
        // Active pedestrians never overlap.
        for i in 0..states.len() {
            for j in i + 1..states.len() {
                if states[i].exit_tick.is_none() && states[j].exit_tick.is_none() {
                    let [a, b] = [states[i].position, states[j].position];
                    let d = (a[0] - b[0]).hypot(a[1] - b[1]);
                    ensure!(d >= 2.0 * r - eps, "tick {tick}: {i} and {j} overlap ({d})");
                }
            }
        }
    }
    Ok(())
}

#[test]
fn crowd_matches_reference_without_overlap_or_wall_crossing() {
    check(
        BINARY,
        "crowd_matches_reference_without_overlap_or_wall_crossing",
        CASES,
        gen_crowd,
        crowd_property,
    );
}

// ---------------------------------------------------------------- Harness

#[test]
fn generator_is_a_pure_function_of_seed_and_case() {
    let a = gen_market(&mut Gen::new(3, 41));
    let b = gen_market(&mut Gen::new(3, 41));
    assert_eq!(format!("{a:?}"), format!("{b:?}"));
    assert_ne!(
        format!("{a:?}"),
        format!("{:?}", gen_market(&mut Gen::new(3, 42)))
    );
}

#[test]
fn failing_property_reports_reproduction_command() {
    let result = std::panic::catch_unwind(|| {
        check(
            BINARY,
            "deliberate_failure",
            50,
            |g| g.below(10),
            |&x| {
                if x == 7 { Err("seven".into()) } else { Ok(()) }
            },
        );
    });
    let message = result.unwrap_err().downcast::<String>().unwrap();
    assert!(message.contains("ABMSEED_PROPERTY_CASE="), "{message}");
    assert!(message.contains("--exact deliberate_failure"), "{message}");
    assert!(message.contains("error: seven"), "{message}");
}
