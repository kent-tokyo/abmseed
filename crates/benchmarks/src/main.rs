//! Timings include initialization, 100 ticks and one final observation.
use abmseed::{Model, sweep};
use abmseed_models::{Market, Schelling};
use std::{hint::black_box, time::Instant};
fn measure<T>(name: &str, mut f: impl FnMut() -> T) {
    black_box(f());
    let mut samples = [0u128; 5];
    for v in &mut samples {
        let t = Instant::now();
        black_box(f());
        *v = t.elapsed().as_micros();
    }
    println!("{name},raw_us={samples:?}");
    samples.sort_unstable();
    println!("{name},median_us={}", samples[2]);
}
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let side: u32 = args.get(1).map(|v| v.parse().unwrap()).unwrap_or(256);
    let run = |seed, threshold, parallel| {
        let mut m = Schelling::new(side, side, 80, threshold, seed).unwrap();
        m.set_parallel(parallel);
        m.run(100)
    };
    let run_batch = |parallel_within| {
        let seeds: Vec<_> = (0..100).collect();
        let pair = |seed| {
            [
                run(seed, 30, parallel_within),
                run(seed, 40, parallel_within),
            ]
        };
        if parallel_within {
            seeds.into_iter().map(pair).collect::<Vec<_>>()
        } else {
            sweep(&seeds, pair)
        }
    };
    if args.get(2).is_some_and(|mode| mode == "--compare-batch") {
        let expected = run_batch(false);
        assert_eq!(run_batch(true), expected);
        println!("sample,between_us,within_us");
        for sample in 0..10 {
            let mut micros = [0; 2];
            for mode in [sample % 2, 1 - sample % 2] {
                let start = Instant::now();
                let actual = black_box(run_batch(mode == 1));
                micros[mode] = start.elapsed().as_micros();
                assert_eq!(actual, expected);
            }
            println!("{},{},{}", sample + 1, micros[0], micros[1]);
        }
        return;
    }
    // Run exactly one case so peak RSS excludes profiling and other configurations.
    if let Some(mode @ ("serial" | "parallel")) = args.get(2).map(String::as_str) {
        println!("{:?}", black_box(run(17, 40, mode == "parallel")));
        return;
    }
    if let Some(mode @ ("batch-between" | "batch-within")) = args.get(2).map(String::as_str) {
        let results = black_box(run_batch(mode == "batch-within"));
        println!("{} trials", 2 * results.len());
        return;
    }
    println!("side={side},threads={}", rayon::current_num_threads());
    assert_eq!(run(17, 40, false), run(17, 40, true));
    for parallel in [false, true] {
        let start = Instant::now();
        let mut town = Schelling::new(side, side, 80, 40, 17).unwrap();
        town.set_parallel(parallel);
        let initialize = start.elapsed();
        let mut phases = [std::time::Duration::ZERO; 4];
        for _ in 0..100 {
            for (total, duration) in phases.iter_mut().zip(town.step_profiled()) {
                *total += duration;
            }
        }
        let start = Instant::now();
        black_box(town.observe());
        let observe = start.elapsed();
        println!(
            "profile_parallel={parallel}, prepare_propose_resolve_apply_us={:?}",
            phases.map(|d| d.as_micros())
        );
        println!(
            "profile_parallel={parallel}, initialize_us={}, observe_us={}",
            initialize.as_micros(),
            observe.as_micros(),
        );
    }
    measure("serial", || run(17, 40, false));
    measure("parallel", || run(17, 40, true));
    measure("market_1M", || {
        Market::new(10000, 500000, 17)
            .unwrap()
            .run_events(1_000_000)
            .unwrap()
    });
    if args.iter().any(|a| a == "--batch") {
        measure("batch_200", || run_batch(false));
    }
}
