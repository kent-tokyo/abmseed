//! Consumer of the published abmseed-housing, abmseed-market and
//! abmseed-calibration crates. `verify-published.yml` builds it once against
//! crates.io and once against the tagged source and compares the output.
use abmseed_calibration::{Parameter, ParameterSpace, morris, sobol};
use abmseed_housing::calibration::{Periods, configure, simulate};
use abmseed_housing::{ANNUAL_RATE, HousingConfig};
use abmseed_market::scenario::{Path, Scenario};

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
