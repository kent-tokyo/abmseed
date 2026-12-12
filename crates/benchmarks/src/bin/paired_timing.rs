//! Measure paired simulation, statistical aggregation, and JSON encoding separately.
use abmseed::{compare_models, paired_interval};
use abmseed_models::Schelling;
use std::{hint::black_box, time::Instant};

fn main() {
    println!("workers,iteration,simulations_us,interval_us,json_us");
    for workers in [1, 2, 4] {
        let pool = rayon::ThreadPoolBuilder::new()
            .num_threads(workers)
            .build()
            .unwrap();
        let seeds: Vec<_> = (0..100).collect();
        for iteration in 0..=5 {
            let start = Instant::now();
            let pairs = pool
                .install(|| {
                    compare_models(
                        &seeds,
                        100,
                        |seed, treatment| {
                            Schelling::new(256, 256, 80, if treatment { 40 } else { 30 }, seed)
                        },
                        |stats| stats.same_neighbor_share,
                    )
                })
                .unwrap();
            let elapsed = start.elapsed();
            let differences: Vec<_> = pairs.iter().filter_map(|p| p.difference).collect();
            let start = Instant::now();
            let interval = black_box(paired_interval(&differences, 0));
            let aggregate = start.elapsed();
            let start = Instant::now();
            black_box(abmseed_models::json(&(interval, differences)));
            if iteration > 0 {
                println!(
                    "{workers},{iteration},{},{},{}",
                    elapsed.as_micros(),
                    aggregate.as_micros(),
                    start.elapsed().as_micros()
                );
            }
        }
    }
}
