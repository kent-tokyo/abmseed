//! Step and observation time of every built-in model, with a state fingerprint.
//!
//! Usage: `cargo run --release -p benchmarks --bin models -- [filter] [samples]`
//!
//! Each line is `model,build_ms,step_us,observe_us,fingerprint`. The times are
//! medians over `samples` (default 5) fresh runs. The fingerprint is an FNV-1a
//! hash of the final state and statistics, so an optimization that changes a
//! result by even one bit shows up as a different value. Set `RAYON_NUM_THREADS`
//! to fix the thread count.
use abmseed_housing::{HousingConfig, HousingMarket};
use abmseed_market::scenario::Scenario;
use abmseed_models::*;
use std::fmt::Debug;
use std::time::Instant;

fn fingerprint(text: &str) -> u64 {
    text.bytes().fold(0xcbf2_9ce4_8422_2325, |hash, byte| {
        (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
    })
}

struct Runner {
    filter: String,
    samples: usize,
}

impl Runner {
    fn run<M, O: Debug>(
        &self,
        name: &str,
        steps: u32,
        build: impl Fn() -> M,
        step: impl Fn(&mut M),
        observe: impl Fn(&M) -> O,
        state: impl Fn(&M) -> String,
    ) {
        if !name.contains(&self.filter) {
            return;
        }
        let mut times = [const { Vec::new() }; 3];
        let mut hash = 0;
        for _ in 0..self.samples {
            let start = Instant::now();
            let mut model = build();
            times[0].push(start.elapsed().as_secs_f64() * 1e3);
            let start = Instant::now();
            for _ in 0..steps {
                step(&mut model);
            }
            times[1].push(start.elapsed().as_secs_f64() * 1e6 / f64::from(steps));
            let start = Instant::now();
            let output = std::hint::black_box(observe(&model));
            times[2].push(start.elapsed().as_secs_f64() * 1e6);
            hash = fingerprint(&format!("{output:?}{}", state(&model)));
        }
        let [build, step, observe] = times.map(|mut t| {
            t.sort_by(f64::total_cmp);
            t[t.len() / 2]
        });
        println!("{name},{build:.3},{step:.2},{observe:.2},{hash:016x}");
    }

    fn model<M: Model>(
        &self,
        name: &str,
        steps: u32,
        build: impl Fn() -> M,
        state: impl Fn(&M) -> String,
    ) where
        M::Output: Debug,
    {
        self.run(name, steps, build, M::step, M::observe, state);
    }
}

fn main() {
    let mut args = std::env::args().skip(1);
    let runner = Runner {
        filter: args.next().unwrap_or_default(),
        samples: args.next().map_or(5, |s| s.parse().expect("sample count")),
    };
    println!("model,build_ms,step_us,observe_us,fingerprint");
    for (name, side, steps) in [("schelling-256", 256, 100), ("schelling-1024", 1024, 20)] {
        for parallel in [false, true] {
            let name = format!("{name}{}", if parallel { "-parallel" } else { "" });
            runner.model(
                &name,
                steps,
                || {
                    let mut m = Schelling::new(side, side, 80, 40, 17).unwrap();
                    m.set_parallel(parallel);
                    m
                },
                |m| format!("{:?}", m.checkpoint()),
            );
        }
    }
    // Below and above the size at which one step uses several threads.
    for side in [200, 1024] {
        let steps = if side == 200 { 100 } else { 20 };
        runner.model(
            &format!("voter-{side}"),
            steps,
            || Voter::new(side, side, 50, 1).unwrap(),
            |m| format!("{:?}", m.snapshot()),
        );
        runner.model(
            &format!("ising-{side}"),
            steps,
            || Ising::new(side, side, 2.3, 0.1, 1).unwrap(),
            |m| format!("{:?}", m.snapshot()),
        );
        runner.model(
            &format!("random-walk-{side}"),
            steps,
            || RandomWalk::new(side * side, 2, 1).unwrap(),
            |m| format!("{:?}", m.positions()),
        );
        runner.model(
            &format!("exchange-{side}"),
            steps,
            || Exchange::new(side * side, 1, 1).unwrap(),
            |m| format!("{:?}", m.balances()),
        );
        for (label, boundary) in [
            ("periodic", BoundaryCondition::Periodic),
            ("reflective", BoundaryCondition::Reflective),
        ] {
            runner.model(
                &format!("life-{label}-{side}"),
                steps,
                || CellularAutomaton::random(side, side, "B3/S23", 35, boundary, 1).unwrap(),
                |m| format!("{:?}", m.snapshot()),
            );
        }
        runner.model(
            &format!("evolution-{side}"),
            steps,
            || EvolutionaryGame::new(side * side, side * side / 3, [0, 3, 1, 2], 0.01, 1).unwrap(),
            |m| format!("{:?}", m.snapshot()),
        );
    }
    let flock = |n: u32, size: f64| {
        let unit = |i, stream| unit_interval(draw(1, 0, i, stream));
        let boids = (0..n)
            .map(|i| Boid {
                x: unit(i, 1) * size,
                y: unit(i, 2) * size,
                vx: unit(i, 3) - 0.5,
                vy: unit(i, 4) - 0.5,
            })
            .collect();
        let config = FlockConfig {
            width: size,
            height: size,
            radius: 3.0,
            separation: 1.0,
            speed: 1.0,
            dt: 0.1,
        };
        Flock::new(config, boids).unwrap()
    };
    for (n, size, steps) in [(1_000, 60.0, 100), (20_000, 270.0, 10)] {
        runner.model(
            &format!("flock-{n}"),
            steps,
            || flock(n, size),
            |m| format!("{:?}", m.snapshot()),
        );
    }
    runner.model(
        "crowd-1000",
        20,
        || {
            let people = (0..1_000)
                .map(|i| Pedestrian {
                    start: [1.0 + f64::from(i % 40), 1.0 + f64::from(i / 40)],
                    route: vec![[50.0, 25.0], [99.0, 25.0]],
                })
                .collect();
            let config = CrowdConfig {
                size: [100.0, 50.0],
                radius: 0.3,
                speed: 1.0,
                dt: 0.1,
                obstacles: vec![],
            };
            Crowd::new(config, people).unwrap()
        },
        |m| format!("{:?}", m.snapshot()),
    );
    for (side, ants) in [(100, 500), (400, 5_000)] {
        runner.model(
            &format!("foraging-{side}"),
            50,
            || AntForaging::new(side, side, ants, 0.02, 0.1, 1).unwrap(),
            |m| format!("{:?}{:?}", m.ants(), m.pheromone()),
        );
        runner.model(
            &format!("sugarscape-{side}"),
            50,
            || Sugarscape::new(side, side, side * side / 4, 5, 100, 1).unwrap(),
            |m| format!("{:?}{:?}", m.agents(), m.sugar()),
        );
    }
    runner.model(
        "traffic-100000",
        50,
        || Traffic::new(100_000, 20_000, 5, 25, 1).unwrap(),
        |m| format!("{:?}", m.observe()),
    );
    runner.model(
        "minority-10001",
        50,
        || MinorityGame::new(10_001, 6, 2, 1).unwrap(),
        |m| format!("{:?}", m.wins()),
    );
    runner.model(
        "langton-512",
        1_000,
        || LangtonsAnt::new(512, 512, "RL").unwrap(),
        |m| format!("{:?}", m.observe()),
    );
    runner.model(
        "unbounded-ant",
        20_000,
        || UnboundedAnt::new("RL", &[(0, 0, 0)]).unwrap(),
        |m| format!("{:?}", m.observe()),
    );
    runner.model(
        "percolation-512",
        1,
        || Percolation::new(512, 512, 1).unwrap(),
        |m| format!("{:?}", m.observe()),
    );
    runner.run(
        "market-10000",
        5,
        || Market::new(10_000, 1_000_000, 1).unwrap(),
        |m| {
            m.run_events(20_000).unwrap();
        },
        |m| m.time(),
        |_| String::new(),
    );
    runner.run(
        "housing-default",
        60,
        || HousingMarket::new(HousingConfig::default(), Scenario::new("base"), 1).unwrap(),
        |m| {
            m.step().unwrap();
        },
        |m| m.tick(),
        |m| format!("{:?}", m.observations()),
    );
}
