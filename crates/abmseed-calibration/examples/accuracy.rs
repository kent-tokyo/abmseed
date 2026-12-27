//! Accuracy on problems with known answers; the tables in `docs/accuracy.md`.
//!
//! `cargo run --release -p abmseed-calibration --features parallel --example accuracy`
use abmseed_calibration::{
    AbcKernel, AbcOptions, CalibrationMethod, CalibrationOptions, Parameter, ParameterSpace,
    abc_smc, calibrate, sobol, sobol_quasi,
};
use abmseed_core::draw;
use abmseed_core::{bootstrap_mean_interval, mean_t_interval};
use std::f64::consts::{PI, TAU};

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

/// Sobol indices of the Ishigami function: root mean squared error over 40
/// seeds, and how often the 95% intervals contain the analytic value.
fn sensitivity() {
    let (a, b) = (7.0f64, 0.1f64);
    let v1 = 0.5 * (1.0 + b * PI.powi(4) / 5.0).powi(2);
    let v2 = a * a / 8.0;
    let v13 = b * b * PI.powi(8) * (1.0 / 18.0 - 1.0 / 50.0);
    let v = v1 + v2 + v13;
    let truth = [(v1 / v, (v1 + v13) / v), (v2 / v, v2 / v), (0.0, v13 / v)];
    let space = ParameterSpace::new(
        ["x1", "x2", "x3"]
            .iter()
            .map(|n| Parameter::new(*n, -PI, PI))
            .collect(),
    )
    .unwrap();
    let model =
        |x: &[f64]| vec![x[0].sin() + a * x[1].sin().powi(2) + b * x[2].powi(4) * x[0].sin()];
    println!("Sobol indices (Ishigami): rmse first/total, interval coverage first/total");
    // Designs with equal numbers of model runs: (label, base points, replicates).
    for (label, n, replicates) in [
        ("random", 1024, 0),
        ("sobol x1", 1024, 1),
        ("sobol x8", 128, 8),
        ("random", 4096, 0),
        ("sobol x8", 512, 8),
    ] {
        let seeds = 40;
        let (mut error, mut covered) = ([0.0; 2], [0u32; 2]);
        for seed in 0..seeds {
            let indices = if replicates == 0 {
                sobol(&space, n, 200, seed, model)
            } else {
                sobol_quasi(&space, n, replicates, seed, model)
            }
            .unwrap();
            for (s, t) in indices.iter().zip(truth) {
                for (i, (value, interval, exact)) in [
                    (s.first, s.first_interval, t.0),
                    (s.total, s.total_interval, t.1),
                ]
                .into_iter()
                .enumerate()
                {
                    error[i] += (value - exact).powi(2);
                    covered[i] += u32::from(interval.0 <= exact && exact <= interval.1);
                }
            }
        }
        let count = 3.0 * seeds as f64;
        let cover = if replicates == 1 {
            "no intervals".to_string()
        } else {
            format!(
                "{:.1}% / {:.1}%",
                100.0 * f64::from(covered[0]) / count,
                100.0 * f64::from(covered[1]) / count
            )
        };
        println!(
            "  {label:<9} n={n:<5} rmse {:.4} / {:.4}, coverage {cover}",
            (error[0] / count).sqrt(),
            (error[1] / count).sqrt()
        );
    }
}

/// Deterministic noise of amplitude 0.05 that depends on the point only.
fn noise(x: &[f64]) -> f64 {
    let h = x.iter().fold(0u64, |h, v| h.wrapping_mul(31) ^ v.to_bits());
    (unit(h, 0) - 0.5) * 0.05
}

fn bowl(x: &[f64]) -> f64 {
    x.iter().map(|v| (v - 0.3).powi(2)).sum()
}

fn valley(x: &[f64]) -> f64 {
    let sum: f64 = x.iter().sum::<f64>() - 1.2;
    100.0 * sum * sum + bowl(x)
}

fn rosenbrock(x: &[f64]) -> f64 {
    let y: Vec<f64> = x.iter().map(|v| 4.0 * v - 2.0).collect();
    (0..y.len() - 1)
        .map(|i| 100.0 * (y[i + 1] - y[i] * y[i]).powi(2) + (1.0 - y[i]).powi(2))
        .sum()
}

fn rastrigin(x: &[f64]) -> f64 {
    x.iter()
        .map(|v| {
            let y = 10.24 * (v - 0.6);
            y * y - 10.0 * (TAU * y).cos() + 10.0
        })
        .sum()
}

/// Four parameters in [0, 1], median over 40 design seeds of the largest
/// parameter error and of the loss.
fn calibration() {
    type Problem = (&'static str, fn(&[f64]) -> f64, f64);
    let problems: [Problem; 6] = [
        ("quadratic", bowl, 0.3),
        ("correlated", valley, 0.3),
        ("Rosenbrock", rosenbrock, 0.75),
        ("Rastrigin", rastrigin, 0.6),
        ("noisy quadratic", |x| bowl(x) + noise(x), 0.3),
        ("noisy correlated", |x| valley(x) + noise(x), 0.3),
    ];
    let space = ParameterSpace::new(
        (0..4)
            .map(|i| Parameter::new(format!("x{i}"), 0.0, 1.0))
            .collect(),
    )
    .unwrap();
    println!("Calibration: max parameter error / loss (pattern search | evolution)");
    for rounds in [20, 40, 80] {
        for (name, objective, optimum) in problems {
            let row: Vec<String> = [
                CalibrationMethod::PatternSearch,
                CalibrationMethod::Evolution,
            ]
            .into_iter()
            .map(|method| {
                let (mut errors, mut losses) = (Vec::new(), Vec::new());
                for design_seed in 0..40 {
                    let options = CalibrationOptions {
                        refinement_rounds: rounds,
                        design_seed,
                        method,
                        ..CalibrationOptions::default()
                    };
                    let result = calibrate(&space, options, objective).unwrap();
                    errors.push(
                        result
                            .best
                            .values
                            .iter()
                            .map(|v| (v - optimum).abs())
                            .fold(0.0, f64::max),
                    );
                    losses.push(result.best.loss);
                }
                errors.sort_by(f64::total_cmp);
                losses.sort_by(f64::total_cmp);
                format!("{:.4} / {:.2e}", errors[20], losses[20])
            })
            .collect();
            println!(
                "  {} evaluations, {name:<17} {}",
                32 + 8 * rounds,
                row.join(" | ")
            );
        }
    }
}

fn main() {
    coverage();
    abc();
    sensitivity();
    calibration();
}
