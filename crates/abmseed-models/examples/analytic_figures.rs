//! Generate the data behind `docs/figures/*.svg`.
//! Run: `cargo run --release -p abmseed-models --example analytic_figures > target/analytic.json`
//! then `python3 scripts/plot-analytic-figures.py target/analytic.json docs/figures`.
use abmseed_models::{Ising, Model, Percolation, RandomWalk, Voter};
use serde_json::json;

fn main() {
    // Mean squared displacement against t for d = 1, 2, 3 (theory: t).
    let walks: Vec<_> = (1..=3)
        .map(|d| {
            let mut walk = RandomWalk::new(10_000, d, 1).unwrap();
            let mut points = vec![(0, 0.0)];
            for t in 1..=200 {
                let s = walk.run(1);
                if t % 10 == 0 {
                    points.push((t, s.mean_squared_displacement));
                }
            }
            json!({"dimensions": d, "points": points})
        })
        .collect();
    // Probability of consensus on opinion 1 against the initial density (theory: rho).
    let voter: Vec<_> = (0..=10)
        .map(|k| {
            let density = (k * 10) as u8;
            let runs = 400;
            let mut ones = 0;
            for seed in 0..runs {
                let mut model = Voter::new(5, 5, density, seed).unwrap();
                ones += loop {
                    if let Some(o) = model.observe().consensus {
                        break u64::from(o);
                    }
                    model.step();
                };
            }
            let rho = (25.0 * f64::from(density) / 100.0).floor() / 25.0;
            json!([rho, ones as f64 / runs as f64])
        })
        .collect();
    // <|m|> against T on 32 x 32, cold start (theory below T_c: Yang 1952).
    let ising: Vec<_> = (10..=40)
        .map(|k| {
            let t = f64::from(k) / 10.0;
            let mut model = Ising::from_spins(32, 32, vec![1; 1024], t, 0.0, 5).unwrap();
            model.run(500);
            let mut sum = 0.0;
            for _ in 0..2_000 {
                sum += model.run(1).magnetization_per_spin.abs();
            }
            json!([t, sum / 2_000.0])
        })
        .collect();
    // Spanning probability against occupation p for several lattice sizes.
    let percolation: Vec<_> = [8u32, 16, 32, 64]
        .iter()
        .map(|&l| {
            let n = (l * l) as usize;
            let runs = 1_000;
            let mut spans = vec![0u32; n + 1];
            for seed in 0..runs {
                let mut model = Percolation::new(l, l, seed).unwrap();
                let mut k = 0;
                while !model.observe().spanning {
                    model.step();
                    k += 1;
                }
                for count in &mut spans[k..] {
                    *count += 1;
                }
            }
            let points: Vec<_> = (0..=50)
                .map(|i| {
                    let p = f64::from(i) / 50.0;
                    let k = (p * n as f64).round() as usize;
                    (p, f64::from(spans[k]) / runs as f64)
                })
                .collect();
            json!({"size": l, "points": points})
        })
        .collect();
    println!(
        "{}",
        json!({"random_walk": walks, "voter": voter, "ising": ising, "percolation": percolation})
    );
}
