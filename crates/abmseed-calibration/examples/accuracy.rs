//! Accuracy on problems with known answers; the tables in `docs/accuracy.md`.
//!
//! `cargo run --release -p abmseed-calibration --features parallel --example accuracy`
use abmseed::{bootstrap_mean_interval, mean_t_interval};
use abmseed_calibration::{AbcKernel, AbcOptions, Parameter, ParameterSpace, abc_smc};
use abmseed_core::draw;
use std::f64::consts::TAU;

fn unit(seed: u64, i: u32) -> f64 {
    (draw(seed, 0, i, 77) >> 11) as f64 / (1u64 << 53) as f64
}

fn normal(seed: u64, i: u32) -> f64 {
    (-2.0 * (1.0 - unit(seed, 2 * i)).ln()).sqrt() * (TAU * unit(seed, 2 * i + 1)).cos()
}

/// Share of 4,000 samples whose 95% interval contains the true mean.
fn coverage() {
    println!("95% interval of the mean: coverage over 4000 samples (bootstrap, t)");
    for n in [5u32, 10, 20, 50] {
        for (name, skewed, truth) in [("normal", false, 0.0), ("exponential", true, 1.0)] {
            let (mut boot, mut student, trials) = (0, 0, 4000);
            for seed in 0..trials {
                let x: Vec<f64> = (0..n)
                    .map(|i| {
                        if skewed {
                            -(1.0 - unit(seed, i)).ln()
                        } else {
                            normal(seed, i)
                        }
                    })
                    .collect();
                let b = bootstrap_mean_interval(&x, seed, 0.95, 1000).unwrap();
                let t = mean_t_interval(&x, 0.95).unwrap();
                boot += u32::from(b.lower <= truth && truth <= b.upper);
                student += u32::from(t.lower <= truth && truth <= t.upper);
            }
            let share = |c: u32| 100.0 * f64::from(c) / trials as f64;
            println!(
                "  n={n:<3} {name:<12} {:.1}% {:.1}%",
                share(boot),
                share(student)
            );
        }
    }
}

/// `y = (a + b + 0.1 z, b + 0.4 z)`: the exact posterior has means (0.4, 0.2)
/// and standard deviations (sqrt(0.17), 0.4).
fn abc() {
    let space = ParameterSpace::new(vec![
        Parameter::new("a", -3.0, 3.0),
        Parameter::new("b", -3.0, 3.0),
    ])
    .unwrap();
    let (observed, scale) = ([0.6, 0.2], [1.0, 1.0]);
    let truth = [0.17f64.sqrt(), 0.4];
    println!("ABC-SMC, 500 particles, mean over 40 seeds (errors of a and b)");
    for generations in [3, 5, 8] {
        for kernel in [AbcKernel::Componentwise, AbcKernel::Full] {
            let runs = 40;
            let (mut raw, mut adjusted, mut simulations, mut tolerance) =
                ([0.0; 2], [0.0; 2], 0, 0.0);
            for seed in 0..runs {
                let options = AbcOptions {
                    particles: 500,
                    generations,
                    seed,
                    min_acceptance: 0.0,
                    kernel,
                    ..AbcOptions::default()
                };
                let result = abc_smc(&space, &observed, &scale, &options, |x, s| {
                    vec![x[0] + x[1] + 0.1 * normal(s, 0), x[1] + 0.4 * normal(s, 1)]
                })
                .unwrap();
                let g = result.posterior();
                let a = g.regression_adjusted(&space, &observed, &scale).unwrap();
                for d in 0..2 {
                    raw[d] += g.variance()[d].sqrt() / truth[d] - 1.0;
                    adjusted[d] += a.variance()[d].sqrt() / truth[d] - 1.0;
                }
                simulations += result.simulations();
                tolerance += g.tolerance;
            }
            let percent = |v: [f64; 2]| v.map(|x| format!("{:+.1}%", 100.0 * x / runs as f64));
            println!(
                "  {generations} generations, {kernel:?}: sd error {:?}, adjusted {:?}, {} runs, tolerance {:.3}",
                percent(raw),
                percent(adjusted),
                simulations / runs as usize,
                tolerance / runs as f64
            );
        }
    }
}

fn main() {
    coverage();
    abc();
}
