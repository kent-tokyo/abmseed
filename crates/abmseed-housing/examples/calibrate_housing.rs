//! Calibration workflow on synthetic data: screen, calibrate, check
//! recovery.
//!
//! 1. Generate "observed" quarterly series from the model with known
//!    parameter values (the truth) and seeds the calibration never sees.
//! 2. Screen which parameters move the series (Morris elementary effects
//!    on the loss).
//! 3. Calibrate the most influential parameters from a Latin hypercube
//!    plus pattern search, averaging several seeds per candidate.
//! 4. Compare the recovered values with the truth.
//!
//! With real data, step 1 is replaced by imported targets (for example
//! `calibration::mlit::price_index_targets` or a long-format CSV read with
//! `TargetSet::from_csv`). If synthetic recovery fails for a parameter, real
//! data cannot identify it either.
//!
//! Run with `cargo run --release -p abmseed-housing --features parallel --example calibrate_housing`.
use abmseed_calibration::{
    CalibrationOptions, Normalization, Parameter, ParameterSpace, TargetSet, calibrate, morris,
};
use abmseed_housing::HousingConfig;
use abmseed_housing::calibration::{Periods, configure, default_space, simulate};
use abmseed_market::scenario::{Path, Scenario};

fn main() {
    let base = HousingConfig::default();
    // The truth has a rate rise in month 30, as an observed history would.
    let scenario = Scenario::new("history").with(
        abmseed_housing::ANNUAL_RATE,
        Path::constant(150).step(30, 250),
    );
    let periods = Periods {
        burn_in: 12,
        months: 3,
        count: 12,
    };
    let truth_names = [
        "demand_scale",
        "resale_hazard_bps",
        "seller_discount_bps",
        "buyer_power_bps",
    ];
    let truth_values = [1.15, 110.0, 500.0, 4_000.0];
    let truth = configure(&base, &truth_names, &truth_values).unwrap();
    let observed = simulate(
        &truth,
        &scenario,
        &[1_001, 1_002, 1_003, 1_004, 1_005, 1_006],
        periods,
    )
    .unwrap();
    // Counts are compared by shape (the model's scale is arbitrary); prices
    // and ratios by level.
    let targets = TargetSet::from_simulated(&observed, |name| {
        if name.ends_with(".sales")
            || name.ends_with(".new_listings")
            || name.ends_with(".inventory")
        {
            Normalization::Mean
        } else {
            Normalization::Level
        }
    });
    let seeds = [1, 2, 3];
    let loss_at = |space: &ParameterSpace, values: &[f64]| -> f64 {
        let names = space.names();
        match configure(&base, &names, values)
            .and_then(|c| simulate(&c, &scenario, &seeds, periods))
        {
            Ok(sim) => targets.loss(&sim).map_or(f64::INFINITY, |r| r.total),
            Err(_) => f64::INFINITY,
        }
    };

    // 2. Screening over the full default space.
    let full = default_space();
    let effects = morris(&full, 8, 4, 7, |x| vec![loss_at(&full, x)]).unwrap();
    let mut ranked: Vec<_> = effects.iter().collect();
    ranked.sort_by(|a, b| b.mu_star.total_cmp(&a.mu_star));
    println!("Morris screening of the loss (mu* = importance, sigma = non-linearity):");
    for e in &ranked {
        println!(
            "  {:<26} mu* {:7.4}  sigma {:7.4}",
            e.parameter, e.mu_star, e.sigma
        );
    }

    // 3. Calibrate the parameters used for the truth.
    let space = ParameterSpace::new(
        truth_names
            .iter()
            .map(|n| {
                full.parameters
                    .iter()
                    .find(|p| p.name == *n)
                    .unwrap()
                    .clone()
            })
            .collect::<Vec<Parameter>>(),
    )
    .unwrap();
    let options = CalibrationOptions {
        initial_points: 24,
        refinement_rounds: 10,
        initial_step: 0.125,
        design_seed: 3,
        ..Default::default()
    };
    let result = calibrate(&space, options, |x| loss_at(&space, x)).unwrap();
    let default_values: Vec<f64> = vec![1.0, 80.0, 700.0, 3_000.0];
    println!(
        "\nLoss: default {:.4}, truth {:.4}, calibrated {:.4} ({} evaluations x {} seeds)",
        loss_at(&space, &default_values),
        loss_at(&space, &truth_values),
        result.best.loss,
        result.evaluations.len(),
        seeds.len()
    );
    println!(
        "{:<22} {:>10} {:>10} {:>12}",
        "parameter", "truth", "recovered", "error/range"
    );
    for ((p, t), r) in space
        .parameters
        .iter()
        .zip(truth_values)
        .zip(&result.best.values)
    {
        println!(
            "{:<22} {:>10.2} {:>10.2} {:>11.1}%",
            p.name,
            t,
            r,
            100.0 * (r - t).abs() / (p.max - p.min)
        );
    }
}
