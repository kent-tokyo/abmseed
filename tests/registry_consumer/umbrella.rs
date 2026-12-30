//! The same program as `housing.rs`, written against the umbrella `abmseed`
//! crate with the `full` feature. `verify-published.yml` checks that both print
//! the same output.
use abmseed::calibration::{Parameter, ParameterSpace, morris, sobol};
use abmseed::housing::calibration::{Periods, configure, simulate};
use abmseed::housing::{ANNUAL_RATE, HousingConfig};
use abmseed::market::scenario::{Path, Scenario};

fn main() {
    let shock = Scenario::new("rate rise").with(ANNUAL_RATE, Path::constant(150).step(18, 300));
    let periods = Periods {
        burn_in: 6,
        months: 3,
        count: 8,
    };
    let base = HousingConfig::default();
    let tuned = configure(&base, &["demand_scale"], &[1.1]).expect("valid parameter");
    let series = simulate(&tuned, &shock, &[1, 2, 3], periods).expect("simulation runs");
    let space = ParameterSpace::new(vec![
        Parameter::new("a", 0.0, 1.0),
        Parameter::new("b", -1.0, 1.0),
    ])
    .expect("valid space");
    let model = |x: &[f64]| vec![x[0] * x[0] + 0.5 * x[1], x[0] * x[1]];
    let indices = sobol(&space, 256, 20, 7, model).expect("sobol runs");
    let effects = morris(&space, 8, 4, 7, model).expect("morris runs");
    let out = serde_json::json!({"series": series, "sobol": indices, "morris": effects});
    println!("{}", serde_json::to_string(&out).expect("serializable"));
}
