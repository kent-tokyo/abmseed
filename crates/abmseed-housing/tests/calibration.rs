//! Synthetic recovery: calibration must find known parameter values from
//! series the model generated with other seeds.
use abmseed_calibration::{
    CalibrationOptions, Normalization, ParameterSpace, TargetSet, calibrate,
};
use abmseed_housing::calibration::{Periods, configure, default_space, mlit, series, simulate};
use abmseed_housing::{HousingConfig, HousingMarket};
use abmseed_market::scenario::{Path, Scenario};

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

#[test]
fn mlit_rejects_bad_settings_and_skips_unusable_rows() {
    let header = "種類,市区町村名,取引価格（総額）,面積（㎡）,取引時期\n";
    let huge = "9".repeat(400);
    let csv = format!(
        "{header}中古,a,7000,70,2024年第1四半期\n\
         中古,a,0,70,2024年第1四半期\n\
         中古,a,{huge},70,2024年第1四半期\n\
         中古,a,7000,{huge},2024年第1四半期\n\
         中古,a,7000,70,4294967295年第4四半期\n"
    );
    let import = |area: f64, start: (u32, u32)| {
        mlit::price_index_targets(
            &csv,
            &mlit::DEFAULT_COLUMNS,
            "中古",
            |m| Some(m.to_string()),
            area,
            start,
        )
    };
    for area in [0.0, -70.0, f64::NAN, f64::INFINITY] {
        assert!(import(area, (2024, 1)).is_err(), "area {area}");
    }
    for quarter in [0, 5] {
        assert!(import(70.0, (2024, quarter)).is_err(), "quarter {quarter}");
    }
    assert!(import(f64::MAX, (2024, 1)).is_err(), "overflowing product");
    let (set, report) = import(70.0, (2024, 1)).unwrap();
    assert_eq!((report.rows, report.used, report.unparsed), (5, 2, 3));
    assert!(
        set.series["a.price_index"]
            .points
            .values()
            .all(|v| v.is_finite() && *v > 0.0)
    );
}

#[test]
fn unknown_scenario_keys_and_config_fields_are_errors() {
    let scenario = Scenario::new("typo").with("annual_rate_bp", Path::constant(250));
    let error = HousingMarket::new(HousingConfig::default(), scenario, 1)
        .err()
        .unwrap();
    assert!(error.contains("annual_rate_bps"), "{error}");

    let json = serde_json::to_value(HousingConfig::default()).unwrap();
    assert!(serde_json::from_value::<HousingConfig>(json.clone()).is_ok());
    for pointer in ["", "/regions/0", "/market", "/market/price_rule", "/income"] {
        let mut bad = json.clone();
        bad.pointer_mut(pointer).unwrap()["typo_bps"] = 1.into();
        assert!(
            serde_json::from_value::<HousingConfig>(bad).is_err(),
            "{pointer}"
        );
    }
    for text in [
        r#"{"name":"a","paths":{},"extra":1}"#,
        r#"{"name":"a","paths":{"demand_bps":{"initial":1,"chnages":[]}}}"#,
        r#"{"name":"a","paths":{"demand_bps":{"initial":1,"changes":[{"at":1,"value":2,"rmap":3}]}}}"#,
    ] {
        assert!(serde_json::from_str::<Scenario>(text).is_err(), "{text}");
    }
}
