//! Sobol indices and ABC-SMC on problems with known answers.
use abmseed_calibration::{
    AbcKernel, AbcOptions, Parameter, ParameterSpace, SobolDesign, abc_smc, sobol,
    sobol_from_outputs, sobol_quasi,
};
use abmseed_core::draw;
use std::f64::consts::PI;

fn ishigami(x: &[f64]) -> Vec<f64> {
    let (a, b) = (7.0, 0.1);
    vec![x[0].sin() + a * x[1].sin().powi(2) + b * x[2].powi(4) * x[0].sin()]
}

fn ishigami_space() -> ParameterSpace {
    ParameterSpace::new(
        ["x1", "x2", "x3"]
            .iter()
            .map(|n| Parameter::new(*n, -PI, PI))
            .collect(),
    )
    .unwrap()
}

#[test]
fn ishigami_indices_match_analytic_values() {
    // Analytic values for a = 7, b = 0.1 (Ishigami and Homma 1990).
    let (a, b) = (7.0f64, 0.1f64);
    let v1 = 0.5 * (1.0 + b * PI.powi(4) / 5.0).powi(2);
    let v2 = a * a / 8.0;
    let v13 = b * b * PI.powi(8) * (1.0 / 18.0 - 1.0 / 50.0);
    let v = v1 + v2 + v13;
    let first = [v1 / v, v2 / v, 0.0];
    let total = [(v1 + v13) / v, v2 / v, v13 / v];
    let indices = sobol(&ishigami_space(), 1 << 15, 200, 7, ishigami).unwrap();
    for (i, s) in indices.iter().enumerate() {
        assert!(
            (s.first - first[i]).abs() < 0.02,
            "{}: S1 {} vs {}",
            s.parameter,
            s.first,
            first[i]
        );
        assert!(
            (s.total - total[i]).abs() < 0.02,
            "{}: ST {} vs {}",
            s.parameter,
            s.total,
            total[i]
        );
        assert!(s.first_interval.0 <= s.first && s.first <= s.first_interval.1);
        assert!(s.total_interval.0 <= s.total && s.total <= s.total_interval.1);
    }
}

#[test]
fn additive_model_has_equal_first_and_total_indices() {
    // y = 1 x1 + 2 x2 + 3 x3 on [0, 1]^3: S_i = ST_i = a_i^2 / sum a^2.
    let space = ParameterSpace::new(
        ["a", "b", "c"]
            .iter()
            .map(|n| Parameter::new(*n, 0.0, 1.0))
            .collect(),
    )
    .unwrap();
    let indices = sobol(&space, 1 << 14, 0, 3, |x| {
        vec![x[0] + 2.0 * x[1] + 3.0 * x[2], 5.0 * x[2]]
    })
    .unwrap();
    let expected = [1.0 / 14.0, 4.0 / 14.0, 9.0 / 14.0];
    for s in indices.iter().filter(|s| s.output == 0) {
        let i = ["a", "b", "c"]
            .iter()
            .position(|n| *n == s.parameter)
            .unwrap();
        assert!((s.first - expected[i]).abs() < 0.02, "{s:?}");
        assert!((s.total - expected[i]).abs() < 0.02, "{s:?}");
        assert!(s.first_interval.0.is_nan(), "no bootstrap requested");
    }
    // The second output depends on c only.
    for s in indices.iter().filter(|s| s.output == 1) {
        if s.parameter == "c" {
            assert!((s.first - 1.0).abs() < 0.02 && (s.total - 1.0).abs() < 0.02);
        } else {
            assert_eq!((s.first, s.total), (0.0, 0.0));
        }
    }
}

#[test]
fn design_layout_and_reproducibility() {
    let space = ishigami_space();
    let d = SobolDesign::new(&space, 64, 11).unwrap();
    assert_eq!(d, SobolDesign::new(&space, 64, 11).unwrap());
    assert_ne!(d, SobolDesign::new(&space, 64, 12).unwrap());
    assert_eq!(d.points().len(), 64 * 5);
    for (i, page) in d.ab.iter().enumerate() {
        for ((row, a), b) in page.iter().zip(&d.a).zip(&d.b) {
            for (c, &v) in row.iter().enumerate() {
                assert_eq!(v, if c == i { b[c] } else { a[c] });
            }
        }
    }
    let a = sobol(&space, 256, 50, 11, ishigami).unwrap();
    assert_eq!(a, sobol(&space, 256, 50, 11, ishigami).unwrap());
}

#[test]
fn invalid_inputs_are_rejected() {
    let space = ishigami_space();
    assert!(SobolDesign::new(&space, 1, 0).is_err());
    assert!(sobol(&space, 8, 0, 0, |_| vec![]).is_err());
    assert!(sobol(&space, 8, 0, 0, |_| vec![f64::NAN]).is_err());
    let f = vec![vec![1.0]; 4];
    assert!(sobol_from_outputs(&space, &f, &f, &[f.clone(), f.clone()], 0, 0).is_err());
}

/// Summary statistic of the conjugate normal model: the mean of 25
/// observations with standard deviation 1, i.e. theta + N(0, 1/25).
fn normal_mean(theta: &[f64], seed: u64) -> Vec<f64> {
    let u1 = (draw(seed, 0, 0, 0) >> 11) as f64 / (1u64 << 53) as f64;
    let u2 = (draw(seed, 0, 0, 1) >> 11) as f64 / (1u64 << 53) as f64;
    let z = (-2.0 * (1.0 - u1).ln()).sqrt() * (2.0 * PI * u2).cos();
    vec![theta[0] + z / 5.0]
}

#[test]
fn abc_smc_recovers_conjugate_normal_posterior() {
    // Uniform prior on [-5, 5] and observed mean 1.2: the posterior is
    // N(1.2, 1/25) up to negligible truncation, sd 0.2.
    let space = ParameterSpace::new(vec![Parameter::new("theta", -5.0, 5.0)]).unwrap();
    let options = AbcOptions {
        particles: 1_000,
        generations: 10,
        quantile: 0.5,
        min_tolerance: 0.01,
        seed: 42,
        ..AbcOptions::default()
    };
    let result = abc_smc(&space, &[1.2], &[1.0], &options, normal_mean).unwrap();
    let post = result.posterior();
    assert!(post.tolerance <= 0.05, "tolerance {}", post.tolerance);
    let (mean, sd) = (post.mean()[0], post.variance()[0].sqrt());
    assert!((mean - 1.2).abs() < 0.03, "mean {mean}");
    // ABC with tolerance eps adds about eps^2 / 3 to the variance.
    assert!((sd - 0.2).abs() < 0.03, "sd {sd}");
    let (lo, hi) = (post.quantile(0, 0.025), post.quantile(0, 0.975));
    assert!((lo - (1.2 - 1.96 * 0.2)).abs() < 0.08 && (hi - (1.2 + 1.96 * 0.2)).abs() < 0.08);
    // Tolerances shrink, every particle respects its tolerance, weights sum to one.
    for pair in result.generations.windows(2) {
        assert!(pair[1].tolerance <= pair[0].tolerance);
    }
    for g in &result.generations {
        assert!(g.particles.iter().all(|p| p.distance <= g.tolerance));
        assert!((g.particles.iter().map(|p| p.weight).sum::<f64>() - 1.0).abs() < 1e-9);
        assert!(g.effective_size > 1.0 && g.effective_size <= 1_000.0 + 1e-9);
    }
    assert_eq!(
        result,
        abc_smc(&space, &[1.2], &[1.0], &options, normal_mean).unwrap()
    );
}

#[test]
fn abc_smc_two_parameters_and_budget() {
    // y = (a + b, a - b) with small noise: the posterior concentrates near (1, 0.5).
    let space = ParameterSpace::new(vec![
        Parameter::new("a", 0.0, 2.0),
        Parameter::new("b", 0.0, 2.0),
    ])
    .unwrap();
    let model = |x: &[f64], seed: u64| {
        let e = |s| ((draw(seed, 0, 0, s) >> 11) as f64 / (1u64 << 53) as f64 - 0.5) * 0.02;
        vec![x[0] + x[1] + e(0), x[0] - x[1] + e(1)]
    };
    let options = AbcOptions {
        particles: 400,
        generations: 12,
        seed: 5,
        ..AbcOptions::default()
    };
    let result = abc_smc(&space, &[1.5, 0.5], &[1.0, 1.0], &options, model).unwrap();
    let mean = result.posterior().mean();
    assert!(
        (mean[0] - 1.0).abs() < 0.02 && (mean[1] - 0.5).abs() < 0.02,
        "{mean:?}"
    );

    let tight = AbcOptions {
        max_simulations: 1_500,
        ..options.clone()
    };
    let limited = abc_smc(&space, &[1.5, 0.5], &[1.0, 1.0], &tight, model).unwrap();
    assert_eq!(limited.stopped, "max_simulations");
    assert!(limited.simulations() <= 1_500);
}

#[test]
fn abc_smc_rejects_invalid_settings() {
    let space = ParameterSpace::new(vec![Parameter::new("x", 0.0, 1.0)]).unwrap();
    let model = |x: &[f64], _| vec![x[0]];
    let ok = AbcOptions {
        particles: 10,
        generations: 1,
        ..AbcOptions::default()
    };
    assert!(abc_smc(&space, &[0.5], &[1.0], &ok, model).is_ok());
    assert!(abc_smc(&space, &[0.5], &[0.0], &ok, model).is_err());
    assert!(abc_smc(&space, &[0.5], &[], &ok, model).is_err());
    let bad = AbcOptions {
        quantile: 1.0,
        ..ok.clone()
    };
    assert!(abc_smc(&space, &[0.5], &[1.0], &bad, model).is_err());
    assert!(abc_smc(&space, &[0.5, 0.1], &[1.0, 1.0], &ok, model).is_err());
}

#[test]
fn abc_smc_keeps_weights_normalized_with_a_fixed_parameter() {
    let space = ParameterSpace::new(vec![
        Parameter::new("x", 0.0, 1.0),
        Parameter::new("fixed", 2.0, 2.0),
    ])
    .unwrap();
    let options = AbcOptions {
        particles: 100,
        generations: 3,
        ..AbcOptions::default()
    };
    let result = abc_smc(&space, &[0.5], &[1.0], &options, |x, _| vec![x[0]]).unwrap();
    for g in &result.generations {
        assert!((g.particles.iter().map(|p| p.weight).sum::<f64>() - 1.0).abs() < 1e-9);
        assert!(g.particles.iter().all(|p| p.values[1] == 2.0));
    }
}

/// y = (a + b + 0.1 z1, b + 0.4 z2) with a uniform prior wide enough not to
/// truncate: the posterior is normal with means (0.4, 0.2) and standard
/// deviations (sqrt(0.17), 0.4), and a and b are strongly correlated.
fn correlated(theta: &[f64], seed: u64) -> Vec<f64> {
    let z = |k: u32| {
        let u = |s| (draw(seed, 0, k, s) >> 11) as f64 / (1u64 << 53) as f64;
        (-2.0 * (1.0 - u(0)).ln()).sqrt() * (2.0 * PI * u(1)).cos()
    };
    vec![theta[0] + theta[1] + 0.1 * z(0), theta[1] + 0.4 * z(1)]
}

fn square_space() -> ParameterSpace {
    ParameterSpace::new(vec![
        Parameter::new("a", -3.0, 3.0),
        Parameter::new("b", -3.0, 3.0),
    ])
    .unwrap()
}

#[test]
fn regression_adjustment_recovers_the_posterior_spread() {
    let (space, observed, scale) = (square_space(), [0.6, 0.2], [1.0, 1.0]);
    let options = AbcOptions {
        particles: 2_000,
        generations: 5,
        seed: 1,
        ..AbcOptions::default()
    };
    let result = abc_smc(&space, &observed, &scale, &options, correlated).unwrap();
    let raw = result.posterior();
    let adjusted = raw.regression_adjusted(&space, &observed, &scale).unwrap();
    for (d, (mean, sd)) in [(0.4, 0.17f64.sqrt()), (0.2, 0.4)].into_iter().enumerate() {
        assert!(raw.variance()[d].sqrt() > 1.1 * sd, "raw is too wide");
        let got = adjusted.variance()[d].sqrt();
        assert!((got / sd - 1.0).abs() < 0.08, "sd {d}: {got} vs {sd}");
        assert!((adjusted.mean()[d] - mean).abs() < 0.05);
    }
    assert!((adjusted.particles.iter().map(|p| p.weight).sum::<f64>() - 1.0).abs() < 1e-9);
    assert!(
        adjusted
            .particles
            .iter()
            .all(|p| p.values.iter().all(|v| (-3.0..=3.0).contains(v)))
    );
    // Constant and collinear statistics cannot be regressed on.
    for model in [
        |_: &[f64], _: u64| vec![1.0, 1.0],
        |x: &[f64], _: u64| vec![x[0], 2.0 * x[0]],
    ] {
        let r = abc_smc(&space, &observed, &scale, &options, model).unwrap();
        assert!(
            r.posterior()
                .regression_adjusted(&space, &observed, &scale)
                .is_err()
        );
    }
    assert!(raw.regression_adjusted(&space, &[0.6], &[1.0]).is_err());
}

#[test]
fn full_covariance_kernel_needs_fewer_model_runs() {
    let run = |kernel| {
        let options = AbcOptions {
            particles: 500,
            generations: 6,
            seed: 9,
            kernel,
            ..AbcOptions::default()
        };
        abc_smc(
            &square_space(),
            &[0.6, 0.2],
            &[1.0, 1.0],
            &options,
            correlated,
        )
        .unwrap()
    };
    let (narrow, full) = (run(AbcKernel::Componentwise), run(AbcKernel::Full));
    assert!(
        (full.simulations() as f64) < 0.85 * narrow.simulations() as f64,
        "{} vs {}",
        full.simulations(),
        narrow.simulations()
    );
    for (d, mean) in [0.4, 0.2].into_iter().enumerate() {
        assert!((full.posterior().mean()[d] - mean).abs() < 0.08);
    }
    assert_eq!(full, run(AbcKernel::Full));
}

#[test]
fn quasi_random_designs_are_much_more_accurate() {
    let (a, b) = (7.0f64, 0.1f64);
    let v1 = 0.5 * (1.0 + b * PI.powi(4) / 5.0).powi(2);
    let v2 = a * a / 8.0;
    let v13 = b * b * PI.powi(8) * (1.0 / 18.0 - 1.0 / 50.0);
    let first = [v1, v2, 0.0].map(|x| x / (v1 + v2 + v13));
    let space = ishigami_space();
    let error = |indices: &[abmseed_calibration::SobolIndex]| {
        indices
            .iter()
            .zip(first)
            .map(|(s, t)| (s.first - t).powi(2))
            .sum::<f64>()
    };
    let (mut random, mut quasi) = (0.0, 0.0);
    for seed in 0..8 {
        random += error(&sobol(&space, 1024, 0, seed, ishigami).unwrap());
        quasi += error(&sobol_quasi(&space, 1024, 1, seed, ishigami).unwrap());
    }
    assert!(quasi < 0.25 * random, "{quasi} vs {random}");

    let replicated = sobol_quasi(&space, 512, 8, 3, ishigami).unwrap();
    for s in &replicated {
        assert!(s.first_interval.0 <= s.first && s.first <= s.first_interval.1);
        assert!(s.total_interval.0 <= s.total && s.total <= s.total_interval.1);
    }
    assert_eq!(
        replicated,
        sobol_quasi(&space, 512, 8, 3, ishigami).unwrap()
    );
    assert!(
        sobol_quasi(&space, 512, 1, 3, ishigami).unwrap()[0]
            .first_interval
            .0
            .is_nan()
    );
    let design = SobolDesign::quasi_random(&space, 16, 1).unwrap();
    assert_eq!(design.points().len(), 16 * 5);
    assert!(SobolDesign::quasi_random(&space, 100, 1).is_err());
    assert!(sobol_quasi(&space, 16, 0, 1, ishigami).is_err());
    let wide = ParameterSpace::new(
        (0..33)
            .map(|i| Parameter::new(format!("p{i}"), 0.0, 1.0))
            .collect(),
    )
    .unwrap();
    assert!(SobolDesign::quasi_random(&wide, 16, 1).is_err());
}
