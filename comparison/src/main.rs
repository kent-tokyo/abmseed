//! Compare abmseed and krABMaga on the same Schelling rules.
mod draw_fixture;
mod native_grid;

use abmseed_models::{Model, ScheduledTown, Schelling, Stats};
use krabmaga::engine::{agent::Agent, schedule::Schedule, state::State};
use std::{any::Any, hint::black_box, time::Instant};

#[derive(Clone)]
struct Resident<const CHECK: bool>(usize);
impl<const CHECK: bool> Agent for Resident<CHECK> {
    fn step(&mut self, state: &mut dyn State) {
        let city = state.as_any_mut().downcast_mut::<City<CHECK>>().unwrap();
        city.town.activate_measured::<CHECK>(self.0);
    }
}
struct City<const CHECK: bool> {
    town: ScheduledTown,
    side: u32,
}
fn schedule(workers: usize) -> Schedule {
    #[cfg(feature = "parallel-comparison")]
    return Schedule::with_threads(workers);
    #[cfg(not(feature = "parallel-comparison"))]
    {
        assert_eq!(workers, 1);
        Schedule::new()
    }
}
fn model(n: u32) -> Schelling {
    Schelling::new(n, n, 80, 40, 17).unwrap()
}
impl<const CHECK: bool> State for City<CHECK> {
    fn init(&mut self, s: &mut Schedule) {
        for id in 0..self.town.population() {
            s.schedule_repeating(Box::new(Resident::<CHECK>(id)), 0.0, 0);
        }
    }
    fn as_any_mut(&mut self) -> &mut dyn Any {
        self
    }
    fn as_any(&self) -> &dyn Any {
        self
    }
    fn as_state_mut(&mut self) -> &mut dyn State {
        self
    }
    fn as_state(&self) -> &dyn State {
        self
    }
    fn reset(&mut self) {
        self.town = ScheduledTown::new(model(self.side));
    }
    fn update(&mut self, _step: u64) {}
}
fn scheduled(side: u32, verify: bool) -> Stats {
    scheduled_with_checks::<true>(side, verify)
}

fn scheduled_with_checks<const CHECK: bool>(side: u32, verify: bool) -> Stats {
    let mut reference = verify.then(|| model(side));
    let mut city = City::<CHECK> {
        town: ScheduledTown::new(model(side)),
        side,
    };
    let mut s = schedule(1);
    city.init(&mut s);
    for tick in 1..=100 {
        city.town.begin_measured::<CHECK>();
        s.step(&mut city);
        city.town.finish_measured::<CHECK>();
        if let Some(model) = reference.as_mut() {
            model.step();
            assert_eq!(model.snapshot(), city.town.town().snapshot(), "tick {tick}");
            assert_eq!(
                model.agent_positions(),
                city.town.town().agent_positions(),
                "positions at tick {tick}"
            );
            assert_eq!(model.observe(), city.town.town().observe(), "tick {tick}");
        }
    }
    city.town.town().observe()
}
fn compare_activation_guards(side: u32) {
    let expected = scheduled_with_checks::<true>(side, true);
    assert_eq!(scheduled_with_checks::<false>(side, true), expected);

    let runs = [
        scheduled_with_checks::<true>,
        scheduled_with_checks::<false>,
    ];
    println!("sample,checked_us,unchecked_us");
    for sample in 0..10 {
        let mut micros = [0; 2];
        for mode in [sample % 2, 1 - sample % 2] {
            let start = Instant::now();
            let result = black_box(runs[mode](side, false));
            micros[mode] = start.elapsed().as_micros();
            assert_eq!(result, expected);
        }
        println!("{},{},{}", sample + 1, micros[0], micros[1]);
    }
}

fn batch(side: u32, samples: usize) {
    use rayon::prelude::*;
    let pool = rayon::ThreadPoolBuilder::new()
        .num_threads(4)
        .build()
        .unwrap();
    let run = |krabmaga: bool| {
        pool.install(|| {
            (0..100_u64)
                .into_par_iter()
                .map(|seed| {
                    [30, 40].map(|threshold| {
                        if krabmaga {
                            native_grid::run_condition(side, seed, threshold, false)
                        } else {
                            Schelling::new(side, side, 80, threshold, seed)
                                .unwrap()
                                .run(100)
                        }
                    })
                })
                .collect::<Vec<_>>()
        })
    };
    let expected = run(false);
    assert_eq!(run(true), expected);
    println!("sample,abmseed_us,krabmaga_us");
    for sample in 0..samples {
        let mut micros = [0; 2];
        for mode in [sample % 2, 1 - sample % 2] {
            let start = Instant::now();
            let output = black_box(run(mode == 1));
            micros[mode] = start.elapsed().as_micros();
            assert_eq!(output, expected);
        }
        println!("{},{},{}", sample + 1, micros[0], micros[1]);
    }
}

#[cfg(feature = "parallel-comparison")]
fn compare_parallel(side: u32, steps: u32, samples: usize) {
    println!("threads,sample,abmseed_us,krabmaga_us");
    let expected = model(side).run(steps);
    let pools = [1, 2, 4].map(|workers| {
        rayon::ThreadPoolBuilder::new()
            .num_threads(workers)
            .build()
            .unwrap()
    });
    let run_abmseed = |pool: &rayon::ThreadPool| {
        let mut town = model(side);
        town.set_parallel(pool.current_num_threads() > 1);
        pool.install(|| town.run(steps))
    };
    for pool in &pools {
        assert_eq!(run_abmseed(pool), expected);
        assert_eq!(
            native_grid::run_with_schedule(
                side,
                17,
                40,
                true,
                schedule(pool.current_num_threads()),
                steps,
            ),
            expected
        );
    }
    for sample in 0..samples {
        let order = if sample % 2 == 0 {
            [0, 1, 2]
        } else {
            [2, 1, 0]
        };
        for index in order {
            let pool = &pools[index];
            let workers = pool.current_num_threads();
            let runs: [&dyn Fn() -> Stats; 2] = [&|| run_abmseed(pool), &|| {
                native_grid::run_with_schedule(side, 17, 40, false, schedule(workers), steps)
            }];
            let mut micros = [0; 2];
            for mode in [sample % 2, 1 - sample % 2] {
                let start = Instant::now();
                let result = black_box(runs[mode]());
                micros[mode] = start.elapsed().as_micros();
                assert_eq!(result, expected);
            }
            println!("{workers},{},{},{}", sample + 1, micros[0], micros[1]);
        }
    }
}

fn main() {
    let first = std::env::args().nth(1);
    if first.as_deref() == Some("--verify-draws") {
        if let Err(error) = draw_fixture::run(std::env::args().skip(2)) {
            eprintln!("{error}");
            std::process::exit(1);
        }
        return;
    }
    let side = first.map(|s| s.parse().unwrap()).unwrap_or(256);
    let selector = std::env::args().nth(2);
    if selector.as_deref() == Some("--activation-guards") {
        compare_activation_guards(side);
        return;
    }
    #[cfg(feature = "parallel-comparison")]
    if selector.as_deref() == Some("--within-run") {
        let steps = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(100);
        let samples = std::env::args()
            .nth(4)
            .map(|s| s.parse().unwrap())
            .unwrap_or(10);
        assert!(steps > 0 && samples > 0);
        compare_parallel(side, steps, samples);
        return;
    }
    if selector.as_deref() == Some("--batch") {
        let samples = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(10);
        assert!(samples > 0);
        batch(side, samples);
        return;
    }
    let run = |i| match i {
        0 => model(side).run(100),
        1 => scheduled(side, false),
        _ => native_grid::run(side, false),
    };
    let names = ["abmseed", "krabmaga-scheduler", "krabmaga-grid"];
    if let Some(name) = selector {
        let index = names
            .iter()
            .position(|n| *n == name)
            .expect("unknown implementation");
        println!("{:?}", black_box(run(index)));
        return;
    }
    scheduled(side, true);
    native_grid::run(side, true);
    for i in 0..3 {
        assert_eq!(run(0), run(i));
    }
    let mut samples = [[0u128; 3]; 10];
    for (n, row) in samples.iter_mut().enumerate() {
        let order = if n % 2 == 0 { [0, 1, 2] } else { [2, 1, 0] };
        for i in order {
            let start = Instant::now();
            black_box(run(i));
            row[i] = start.elapsed().as_micros();
        }
    }
    for (i, name) in names.into_iter().enumerate() {
        let mut times = samples.map(|row| row[i]);
        println!("{name},side={side},us={times:?}");
        times.sort_unstable();
        println!("{name},median_us={}", (times[4] + times[5]) / 2);
    }
}
