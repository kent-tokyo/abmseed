//! Native counterpart to Python's compare(), including JSON encoding.
use abmseed_models::{compare, json};
use std::{hint::black_box, time::Instant};

fn main() {
    let seeds: Vec<_> = (0..100).collect();
    println!("sample,seconds");
    for iteration in 0..=5 {
        let start = Instant::now();
        let result = compare(256, 256, 80, [30, 40], &seeds, 100).unwrap();
        black_box(json(&result));
        if iteration > 0 {
            println!("{iteration},{}", start.elapsed().as_secs_f64());
        }
    }
}
