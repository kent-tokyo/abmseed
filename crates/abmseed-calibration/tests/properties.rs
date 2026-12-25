//! Property tests for calibration and screening on analytic functions.
//!
//! Reproduce a failure with `ABMSEED_PROPERTY_SEED=<seed>
//! ABMSEED_PROPERTY_CASE=<case>`; `ABMSEED_PROPERTY_CASES` sets the number of
//! cases (default 10000; search and screening run one in 50).
use abmseed_calibration::{
    CalibrationMethod, CalibrationOptions, Normalization, Parameter, ParameterSpace, Simulated,
    TargetSet, calibrate, morris,
};
use abmseed_core::sample;

fn env(name: &str) -> Option<u64> {
    std::env::var(name).ok().map(|v| v.parse().expect(name))
}

fn for_cases(divisor: u64, check: impl Fn(&mut dyn FnMut(u32) -> u32, u64)) {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_ca1b);
    let cases: Vec<u64> = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000) / divisor).collect(),
    };
    for case in cases {
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let mut stream = 0;
            let mut next = |bound: u32| {
                stream += 1;
                sample(seed, case, 0, stream, bound)
            };
            check(&mut next, case);
        }));
        if let Err(panic) = result {
            eprintln!("reproduce: ABMSEED_PROPERTY_SEED={seed} ABMSEED_PROPERTY_CASE={case}");
            std::panic::resume_unwind(panic);
        }
    }
}

fn space(next: &mut dyn FnMut(u32) -> u32) -> ParameterSpace {
    let k = 1 + next(5) as usize;
    ParameterSpace::new(
        (0..k)
            .map(|d| {
                let min = f64::from(next(2_000)) - 1_000.0;
                Parameter::new(format!("p{d}"), min, min + 1.0 + f64::from(next(1_000)))
            })
            .collect(),
    )
    .unwrap()
}

#[test]
fn latin_hypercube_fills_every_stratum_once() {
    for_cases(10, |next, case| {
        let space = space(next);
        let n = 1 + next(64) as usize;
        let design = space.latin_hypercube(n, case);
        assert_eq!(design, space.latin_hypercube(n, case));
        for (d, p) in space.parameters.iter().enumerate() {
            let mut strata: Vec<usize> = design
                .iter()
                .map(|x| {
                    assert!(p.min <= x[d] && x[d] <= p.max);
                    ((p.position(x[d]) * n as f64) as usize).min(n - 1)
                })
                .collect();
            strata.sort_unstable();
            assert_eq!(strata, (0..n).collect::<Vec<_>>());
        }
    });
}

#[test]
fn calibration_finds_the_minimum_of_a_quadratic() {
    for_cases(50, |next, case| {
        let space = space(next);
        let truth: Vec<f64> = space
            .parameters
            .iter()
            .map(|p| p.at(f64::from(next(1_001)) / 1_000.0))
            .collect();
        let objective = |x: &[f64]| -> f64 {
            space
                .parameters
                .iter()
                .zip(x)
                .zip(&truth)
                .map(|((p, a), b)| ((a - b) / (p.max - p.min)).powi(2))
                .sum()
        };
        let options = CalibrationOptions {
            initial_points: 16,
            refinement_rounds: 80,
            initial_step: 0.25,
            design_seed: case,
            ..Default::default()
        };
        let result = calibrate(&space, options, objective).unwrap();
        assert!(
            result.best.loss
                <= result.evaluations[..16]
                    .iter()
                    .map(|e| e.loss)
                    .fold(f64::INFINITY, f64::min)
        );
        assert!(
            result.best.loss < 1e-4,
            "loss {} at {:?} vs {truth:?}",
            result.best.loss,
            result.best.values
        );
        assert_eq!(result.ranked()[0].loss, result.best.loss);
        assert_eq!(result, calibrate(&space, options, objective).unwrap());
        for e in &result.evaluations {
            assert_eq!(space.clamp(&e.values), e.values);
        }
    });
}

#[test]
fn morris_ranks_linear_and_inert_parameters() {
    for_cases(50, |next, case| {
        let space = space(next);
        let k = space.len();
        let slopes: Vec<f64> = (0..k)
            .map(|d| {
                if d == 0 {
                    0.0
                } else {
                    f64::from(next(100)) - 50.0
                }
            })
            .collect();
        // Output 0 is linear in the unit cube; output 1 adds an interaction.
        let model = |x: &[f64]| -> Vec<f64> {
            let u: Vec<f64> = space
                .parameters
                .iter()
                .zip(x)
                .map(|(p, &v)| p.position(v))
                .collect();
            let linear: f64 = u.iter().zip(&slopes).map(|(a, b)| a * b).sum();
            let interaction = if k > 1 {
                u[k - 1] * u[k - 2] * 10.0
            } else {
                0.0
            };
            vec![linear, linear + interaction]
        };
        let effects = morris(&space, 2 + next(10) as usize, 4, case, model).unwrap();
        assert_eq!(effects.len(), 2 * k);
        for e in effects.iter().filter(|e| e.output == 0) {
            let d: usize = e.parameter[1..].parse().unwrap();
            // A linear model has the same effect everywhere: the slope.
            assert!((e.mu - slopes[d]).abs() < 1e-9 && e.sigma < 1e-9, "{e:?}");
            assert!((e.mu_star - slopes[d].abs()).abs() < 1e-9);
        }
        if k > 2 {
            let inert = effects
                .iter()
                .find(|e| e.parameter == "p0" && e.output == 1)
                .unwrap();
            assert_eq!((inert.mu, inert.mu_star), (0.0, 0.0));
        }
    });
}

#[test]
fn loss_is_zero_on_its_own_targets_and_scale_free_with_mean_normalization() {
    for_cases(10, |next, _| {
        let mut simulated = Simulated::new();
        for s in 0..1 + next(4) {
            let series = (0..1 + next(12))
                .map(|p| (u64::from(p), 1.0 + f64::from(next(1_000))))
                .collect();
            simulated.insert(format!("s{s}"), series);
        }
        let targets = TargetSet::from_simulated(&simulated, |_| Normalization::Mean);
        assert_eq!(targets.loss(&simulated).unwrap().total, 0.0);
        let parsed = TargetSet::from_csv(&targets.to_csv()).unwrap();
        assert_eq!(parsed.series.len(), targets.series.len());
        // Scaling every simulated count leaves a mean-normalized loss at 0.
        let factor = 1.0 + f64::from(next(100));
        let scaled: Simulated = simulated
            .iter()
            .map(|(k, v)| {
                (
                    k.clone(),
                    v.iter().map(|(&p, &x)| (p, x * factor)).collect(),
                )
            })
            .collect();
        assert!(targets.loss(&scaled).unwrap().total < 1e-12);
        let level = TargetSet::from_simulated(&simulated, |_| Normalization::Level);
        assert!(factor == 1.0 || level.loss(&scaled).unwrap().total > 0.0);
    });
}

#[test]
fn csv_errors_are_reported() {
    assert!(TargetSet::from_csv("a,b,c\n").is_err());
    assert!(TargetSet::from_csv("series,period,value\nx,1,2\nx,1,3\n").is_err());
    assert!(TargetSet::from_csv("series,period,value\nx,one,2\n").is_err());
    let t = TargetSet::from_csv("# comment\nseries,period,value,weight\nx,0,2,0.5\n\nx,1,3,0.5\n")
        .unwrap();
    assert_eq!(t.series["x"].points.len(), 2);
    assert_eq!(t.series["x"].weight, 0.5);
}

/// A quadratic with a narrow valley along `sum(x) = 1.2`, minimum at 0.3 each.
fn valley(x: &[f64]) -> f64 {
    let sum: f64 = x.iter().sum::<f64>() - 1.2;
    100.0 * sum * sum + x.iter().map(|v| (v - 0.3).powi(2)).sum::<f64>()
}

#[test]
fn evolution_follows_correlated_parameters_within_the_same_budget() {
    let space = ParameterSpace::new(
        ["a", "b", "c", "d"]
            .iter()
            .map(|n| Parameter::new(*n, 0.0, 1.0))
            .collect(),
    )
    .unwrap();
    let run = |method, design_seed| {
        let options = CalibrationOptions {
            refinement_rounds: 80,
            design_seed,
            method,
            ..CalibrationOptions::default()
        };
        calibrate(&space, options, valley).unwrap()
    };
    let (mut pattern, mut evolution) = (Vec::new(), Vec::new());
    for seed in 0..10 {
        let p = run(CalibrationMethod::PatternSearch, seed);
        let e = run(CalibrationMethod::Evolution, seed);
        assert!(e.evaluations.len() <= 32 + 2 * 4 * 80);
        assert!(
            e.evaluations
                .iter()
                .all(|c| c.values.iter().all(|v| (0.0..=1.0).contains(v)))
        );
        assert_eq!(e, run(CalibrationMethod::Evolution, seed));
        pattern.push(p.best.loss);
        evolution.push(e.best.loss);
    }
    // Medians: single hard seeds would dominate a mean.
    let median = |v: &mut Vec<f64>| {
        v.sort_by(f64::total_cmp);
        v[v.len() / 2]
    };
    let (pattern, evolution) = (median(&mut pattern), median(&mut evolution));
    assert!(evolution < 0.1 * pattern, "{evolution} vs {pattern}");
}
