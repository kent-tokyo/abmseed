//! Model outputs and Sobol indices for the SciPy cross-check.
//! Run: `cargo run -p abmseed-calibration --example sobol_scipy > target/sobol.json`
//! then `python3 scripts/check-sobol-scipy.py target/sobol.json`.
use abmseed_calibration::{Parameter, ParameterSpace, SobolDesign, sobol_from_outputs};
use serde_json::json;
use std::f64::consts::PI;

fn model(x: &[f64]) -> Vec<f64> {
    // Ishigami (a = 7, b = 0.1) and a second output with an interaction.
    vec![
        x[0].sin() + 7.0 * x[1].sin().powi(2) + 0.1 * x[2].powi(4) * x[0].sin(),
        x[0] * x[1] + x[2].cos(),
    ]
}

fn main() {
    let space = ParameterSpace::new(
        ["x1", "x2", "x3"]
            .iter()
            .map(|n| Parameter::new(*n, -PI, PI))
            .collect(),
    )
    .unwrap();
    let design = SobolDesign::new(&space, 1024, 2026).unwrap();
    let eval = |m: &[Vec<f64>]| m.iter().map(|x| model(x)).collect::<Vec<_>>();
    let (f_a, f_b) = (eval(&design.a), eval(&design.b));
    let f_ab: Vec<_> = design.ab.iter().map(|m| eval(m)).collect();
    let indices = sobol_from_outputs(&space, &f_a, &f_b, &f_ab, 0, 0).unwrap();
    let out = json!({"f_a": f_a, "f_b": f_b, "f_ab": f_ab, "indices": indices});
    println!("{out}");
}
