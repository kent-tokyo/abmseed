//! Values from statsmodels (`scripts/regression-reference.py`), agreement of
//! the within estimator with dummy variables, and interval coverage.
use abmseed_calibration::{
    Covariance, Fit, RegressionOptions, logit, ols, partial_correlation, wald_test,
};
use abmseed_core::student_t_critical;
use serde_json::Value;

fn data() -> Value {
    serde_json::from_str(include_str!("regression_reference.json")).unwrap()
}

fn floats(value: &Value) -> Vec<f64> {
    value
        .as_array()
        .unwrap()
        .iter()
        .map(|v| v.as_f64().unwrap())
        .collect()
}

fn close(got: f64, expected: f64, tolerance: f64) {
    assert!(
        (got - expected).abs() <= tolerance * expected.abs().max(1e-12),
        "{got} vs {expected}"
    );
}

fn matches(fit: &Fit, reference: &Value, normal: bool) {
    let coefficients = floats(&reference["coefficients"]);
    let std_errors = floats(&reference["std_errors"]);
    let p_values = floats(&reference["p_values"]);
    for i in 0..fit.coefficients.len() {
        close(fit.coefficients[i], coefficients[i], 1e-8);
        close(fit.std_errors[i], std_errors[i], 1e-8);
        // A single restriction is the two-sided test of that coefficient.
        let df2 = if normal { None } else { fit.df };
        let test = wald_test(&fit.coefficients, &fit.covariance, &[i], df2).unwrap();
        close(test.p_value, p_values[i], 1e-7);
    }
}

fn options(covariance: Covariance, clusters: bool, fixed: bool) -> RegressionOptions {
    let groups: Vec<u32> = floats(&data()["group"]).iter().map(|&g| g as u32).collect();
    RegressionOptions {
        covariance,
        clusters: clusters.then(|| groups.clone()),
        fixed_effects: fixed.then_some(groups),
    }
}

#[test]
fn linear_models_match_statsmodels() {
    let d = data();
    let columns = [floats(&d["x"]), floats(&d["w"])];
    let y = floats(&d["y"]);
    let fit = |c, cluster, fixed| ols(&columns, &y, &options(c, cluster, fixed)).unwrap();
    let classical = fit(Covariance::Classical, false, false);
    matches(&classical, &d["ols_classical"], false);
    let reference = &d["ols_classical"];
    close(
        classical.r_squared.unwrap(),
        reference["r_squared"].as_f64().unwrap(),
        1e-10,
    );
    close(
        classical.adj_r_squared.unwrap(),
        reference["adj_r_squared"].as_f64().unwrap(),
        1e-10,
    );
    let slopes = classical.slopes.unwrap();
    close(slopes.statistic, reference["f"].as_f64().unwrap(), 1e-8);
    close(slopes.p_value, reference["f_p"].as_f64().unwrap(), 1e-6);
    matches(&fit(Covariance::Hc1, false, false), &d["ols_hc1"], false);
    matches(
        &fit(Covariance::Cluster, true, false),
        &d["ols_cluster"],
        false,
    );
    // The within estimator equals one dummy variable per group.
    matches(
        &fit(Covariance::Classical, false, true),
        &d["fixed_classical"],
        false,
    );
    matches(&fit(Covariance::Hc1, false, true), &d["fixed_hc1"], false);
}

#[test]
fn logit_matches_statsmodels() {
    let d = data();
    let columns = [floats(&d["x"]), floats(&d["w"])];
    let b = floats(&d["b"]);
    let fit = |c, cluster| logit(&columns, &b, &options(c, cluster, false)).unwrap();
    let classical = fit(Covariance::Classical, false);
    matches(&classical, &d["logit_classical"], true);
    close(
        classical.r_squared.unwrap(),
        d["logit_classical"]["r_squared"].as_f64().unwrap(),
        1e-8,
    );
    matches(&fit(Covariance::Hc1, false), &d["logit_hc1"], true);
    matches(&fit(Covariance::Cluster, true), &d["logit_cluster"], true);
}

#[test]
fn exact_fits_ranks_and_large_offsets() {
    let x: Vec<f64> = (0..20).map(|i| 1e9 + f64::from(i)).collect();
    let y: Vec<f64> = x.iter().map(|v| 3.0 + 2.0 * (v - 1e9)).collect();
    let fit = ols(std::slice::from_ref(&x), &y, &RegressionOptions::default()).unwrap();
    close(fit.coefficients[1], 2.0, 1e-9);
    close(fit.r_squared.unwrap(), 1.0, 1e-12);
    // A third variable drives both, so the raw correlation is spurious.
    let z: Vec<f64> = (0..200).map(|i| f64::from(i % 20)).collect();
    let noise =
        |i: usize, stream| (abmseed_core::sample(1, 0, i as u32, stream, 1000) as f64) / 1e3;
    let a: Vec<f64> = (0..200).map(|i| z[i] + noise(i, 1)).collect();
    let b: Vec<f64> = (0..200).map(|i| z[i] + noise(i, 2)).collect();
    let raw = partial_correlation(&a, &b, &[], false).unwrap();
    let partial = partial_correlation(&a, &b, std::slice::from_ref(&z), false).unwrap();
    assert!(raw.correlation > 0.95 && partial.correlation.abs() < 0.2);
    // Ranks make a monotone nonlinear relation exact.
    let cube: Vec<f64> = z.iter().map(|v| v.powi(3)).collect();
    let ranked = partial_correlation(&z, &cube, &[], true).unwrap();
    close(ranked.correlation, 1.0, 1e-12);
}

#[test]
fn rejects_unidentified_and_invalid_input() {
    let x = vec![vec![1.0, 2.0, 3.0, 4.0]];
    let y = [1.0, 0.0, 1.0, 0.0];
    let options = RegressionOptions::default();
    let collinear = [x[0].clone(), x[0].iter().map(|v| 2.0 * v + 1.0).collect()];
    assert!(ols(&collinear, &y, &options).is_err());
    assert!(logit(&collinear, &y, &options).is_err());
    assert!(ols(&[vec![5.0; 4]], &y, &options).is_err());
    assert!(ols(&[vec![0.1; 4]], &y, &options).is_err());
    assert!(ols(&[vec![1.0, f64::NAN, 2.0, 3.0]], &y, &options).is_err());
    assert!(ols(&[vec![1.0, 2.0]], &y, &options).is_err());
    assert!(ols(&x, &[1.0], &options).is_err());
    assert!(logit(&x, &[0.0, 2.0, 1.0, 0.0], &options).is_err());
    assert!(logit(&x, &[1.0; 4], &options).is_err());
    // Completely and quasi-completely separated outcomes.
    assert!(logit(&x, &[0.0, 0.0, 1.0, 1.0], &options).is_err());
    let tied = [vec![1.0, 2.0, 2.0, 3.0]];
    assert!(logit(&tied, &[0.0, 0.0, 1.0, 1.0], &options).is_err());
    let cluster = RegressionOptions {
        covariance: Covariance::Cluster,
        ..Default::default()
    };
    assert!(ols(&x, &y, &cluster).is_err());
    let one = RegressionOptions {
        clusters: Some(vec![1; 4]),
        ..cluster
    };
    assert!(ols(&x, &y, &one).is_err());
    assert!(partial_correlation(&x[0], &x[0], &x, false).is_err());
}

/// Cluster intervals cover the true slope about 95% of the time when errors
/// share a component within each of 40 clusters.
#[test]
fn cluster_intervals_cover_the_true_slope() {
    let uniform = |seed: u64, i: u32, stream| {
        (abmseed_core::draw(seed, 0, i, stream) >> 11) as f64 / (1u64 << 53) as f64
    };
    let normal = |seed, i, stream| {
        let u = 1.0 - uniform(seed, i, stream);
        let v = uniform(seed, i, stream + 1);
        (-2.0 * u.ln()).sqrt() * (std::f64::consts::TAU * v).cos()
    };
    let (trials, mut covered) = (3000, 0);
    for seed in 0..trials {
        let cluster: Vec<u32> = (0..400).map(|i| i % 40).collect();
        let x: Vec<f64> = (0..400)
            .map(|i| normal(seed, i, 1) + normal(seed, i % 40, 3))
            .collect();
        let y: Vec<f64> = (0..400)
            .map(|i| 1.0 + 0.5 * x[i as usize] + normal(seed, i % 40, 5) + normal(seed, i, 7))
            .collect();
        let options = RegressionOptions {
            covariance: Covariance::Cluster,
            clusters: Some(cluster),
            ..Default::default()
        };
        let fit = ols(&[x], &y, &options).unwrap();
        let half = student_t_critical(0.95, fit.df.unwrap()).unwrap() * fit.std_errors[1];
        covered += u32::from((fit.coefficients[1] - 0.5).abs() <= half);
    }
    let coverage = f64::from(covered) / trials as f64;
    println!("coverage {coverage}");
    assert!((0.93..=0.965).contains(&coverage), "{coverage}");
}
