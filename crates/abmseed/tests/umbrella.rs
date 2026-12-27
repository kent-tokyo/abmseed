//! The umbrella modules work together through one dependency, and share their
//! types with the member crates.
use abmseed::calibration::{Parameter, ParameterSpace, morris};
use abmseed::housing::{ANNUAL_RATE, HousingConfig, HousingMarket};
use abmseed::market::scenario::{Path, Scenario};
use abmseed::models::Schelling;
use abmseed::{Model, compare_models, mean_t_interval};

#[test]
fn built_in_models_run_through_the_root_api() {
    let seeds = [1, 2, 3];
    let pairs = compare_models(
        &seeds,
        5,
        |seed, treated| Schelling::new(16, 16, 80, if treated { 40 } else { 30 }, seed),
        |stats| Some(f64::from(stats.moves)),
    )
    .unwrap();
    assert_eq!(pairs.iter().map(|p| p.seed).collect::<Vec<_>>(), seeds);

    // One `Model` trait: the root's and the member crates' are the same.
    fn step_with_core<M: abmseed_core::Model>(model: &mut M) -> M::Output {
        model.run(1)
    }
    let mut town = Schelling::new(16, 16, 80, 30, 1).unwrap();
    let mut same = Schelling::new(16, 16, 80, 30, 1).unwrap();
    assert_eq!(
        step_with_core(&mut town).moves,
        Model::run(&mut same, 1).moves
    );
}

#[test]
fn housing_uses_the_market_module_types() {
    let shock = Scenario::new("rate rise").with(ANNUAL_RATE, Path::constant(150).step(2, 300));
    let mut model = HousingMarket::new(HousingConfig::default(), shock, 1).unwrap();
    model.run(3).unwrap();
    assert_eq!(model.observations().len(), 3);
}

#[test]
fn calibration_and_statistics_are_available() {
    let space = ParameterSpace::new(vec![Parameter::new("a", 0.0, 1.0)]).unwrap();
    assert!(morris(&space, 4, 4, 7, |x: &[f64]| vec![2.0 * x[0]]).is_ok());
    assert!(mean_t_interval(&[1.0, 2.0, 3.0], 0.95).is_some());
}
