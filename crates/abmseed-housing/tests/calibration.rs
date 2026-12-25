//! Synthetic recovery: calibration must find known parameter values from
//! series the model generated with other seeds.
use abmseed_calibration::{
    CalibrationOptions, Normalization, ParameterSpace, TargetSet, calibrate,
};
use abmseed_housing::calibration::{Periods, configure, default_space, series, simulate};
use abmseed_housing::{HousingConfig, HousingMarket};
use abmseed_market::scenario::Scenario;

fn small() -> HousingConfig {
    let mut config = HousingConfig::default();
    config.regions.truncate(2);
    for region in &mut config.regions {
        region.initial_owners /= 2;
    }
    config
}

#[test]
fn calibration_recovers_known_parameters() {
    let base = small();
    let scenario = Scenario::new("flat");
    let periods = Periods {
        burn_in: 6,
        months: 3,
        count: 6,
    };
    let names = ["demand_scale", "resale_hazard_bps"];
    let truth = [1.2, 120.0];
    let observed = simulate(
        &configure(&base, &names, &truth).unwrap(),
        &scenario,
        &[901, 902, 903, 904],
        periods,
    )
    .unwrap();
    let targets = TargetSet::from_simulated(&observed, |name| {
        if name.ends_with(".price_index")
            || name.ends_with(".sale_to_list")
            || name.ends_with(".time_on_market")
        {
            Normalization::Level
        } else {
            Normalization::Mean
        }
    });
    let full = default_space();
    let space = ParameterSpace::new(
        names
            .iter()
            .map(|n| {
                full.parameters
                    .iter()
                    .find(|p| p.name == *n)
                    .unwrap()
                    .clone()
            })
            .collect(),
    )
    .unwrap();
    let loss = |x: &[f64]| {
        let config = configure(&base, &names, x).unwrap();
        targets
            .loss(&simulate(&config, &scenario, &[1, 2], periods).unwrap())
            .unwrap()
            .total
    };
    let options = CalibrationOptions {
        initial_points: 9,
        refinement_rounds: 6,
        initial_step: 0.125,
        design_seed: 1,
        ..Default::default()
    };
    let result = calibrate(&space, options, loss).unwrap();
    assert!(
        result.best.loss < loss(&[1.0, 80.0]),
        "calibration must beat the defaults"
    );
    for ((p, t), r) in space.parameters.iter().zip(truth).zip(&result.best.values) {
        let error = (r - t).abs() / (p.max - p.min);
        assert!(error < 0.15, "{} recovered {r}, truth {t}", p.name);
    }
}

#[test]
fn series_follow_the_observations() {
    let config = small();
    let periods = Periods {
        burn_in: 2,
        months: 3,
        count: 3,
    };
    let mut model = HousingMarket::new(config.clone(), Scenario::new("flat"), 5).unwrap();
    model.run(periods.total_months()).unwrap();
    let s = series(&config, model.observations(), periods);
    for (r, region) in config.regions.iter().enumerate() {
        for p in 0..3u64 {
            let months: Vec<_> = model.observations()[(2 + 3 * p) as usize..(5 + 3 * p) as usize]
                .iter()
                .map(|o| &o.regions[r])
                .collect();
            let sales: u32 = months.iter().map(|m| m.sales).sum();
            assert_eq!(s[&format!("{}.sales", region.name)][&p], f64::from(sales));
            let index = months.iter().map(|m| m.index as f64).sum::<f64>() / 3.0;
            assert_eq!(s[&format!("{}.price_index", region.name)][&p], index);
            assert_eq!(
                s.get(&format!("{}.sale_to_list", region.name))
                    .and_then(|m| m.get(&p))
                    .is_some(),
                sales > 0
            );
        }
    }
    // Averaging one seed gives the run itself.
    assert_eq!(
        simulate(&config, &Scenario::new("flat"), &[5], periods).unwrap(),
        s
    );
}
