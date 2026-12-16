//! Mortgage-rate scenarios A-F on the sample housing market.
//!
//! Every scenario runs on the same 32 seeds, so differences are paired. The
//! rate changes at month 24; outcomes are measured over months 48-72.
//! Parameters are illustrative and not calibrated to any real market.
//!
//! Run with `cargo run --release -p abmseed-housing --features parallel --example housing_scenarios`.
use abmseed_housing::{ANNUAL_RATE, HousingConfig, HousingMarket};
use abmseed_market::scenario::{Metrics, Path, Scenario, compare, run_scenarios};

const SHOCK: u64 = 24;
const MONTHS: u64 = 72;
const WINDOW: std::ops::Range<u64> = 48..72;
const BASE_BPS: u64 = 150;

fn run(scenario: &Scenario, seed: u64) -> Metrics {
    let config = HousingConfig::default();
    let names: Vec<String> = config.regions.iter().map(|r| r.name.clone()).collect();
    let mut model = HousingMarket::new(config, scenario.clone(), seed).unwrap();
    model.run(MONTHS).unwrap();
    let mut metrics = Metrics::new();
    let window: Vec<_> = model
        .observations()
        .iter()
        .filter(|o| WINDOW.contains(&o.tick))
        .collect();
    let after: Vec<_> = model
        .observations()
        .iter()
        .filter(|o| o.tick >= SHOCK)
        .collect();
    for (r, name) in names.iter().enumerate() {
        let mut put = |key: &str, value: f64| metrics.insert(format!("{name}.{key}"), value);
        let last = &window.last().unwrap().regions[r];
        put("index", last.index as f64);
        put("inventory", last.active_listings as f64);
        let sales: u32 = window.iter().map(|o| o.regions[r].sales).sum();
        put("sales", f64::from(sales));
        let tom: f64 = window
            .iter()
            .filter_map(|o| {
                o.regions[r]
                    .mean_time_on_market
                    .map(|m| m * f64::from(o.regions[r].sales))
            })
            .sum();
        put("time_on_market", tom / f64::from(sales.max(1)));
        put(
            "investor_exits",
            after
                .iter()
                .map(|o| f64::from(o.regions[r].investor_exits))
                .sum(),
        );
        put(
            "shifted_in",
            window
                .iter()
                .map(|o| f64::from(o.regions[r].shifted_in))
                .sum(),
        );
    }
    metrics
}

fn main() {
    let up = |bps: u64| Path::constant(BASE_BPS).step(SHOCK, BASE_BPS + bps);
    let scenarios = [
        Scenario::new("A unchanged").with(ANNUAL_RATE, Path::constant(BASE_BPS)),
        Scenario::new("B +0.25pt").with(ANNUAL_RATE, up(25)),
        Scenario::new("C +0.50pt").with(ANNUAL_RATE, up(50)),
        Scenario::new("D +1.00pt").with(ANNUAL_RATE, up(100)),
        Scenario::new("E +2.00pt").with(ANNUAL_RATE, up(200)),
        Scenario::new("F +1.00pt, cut").with(ANNUAL_RATE, up(100).ramp(SHOCK + 12, 6, BASE_BPS)),
    ];
    let seeds: Vec<u64> = (0..32).collect();
    let runs = run_scenarios(&scenarios, &seeds, run).unwrap();
    let regions: Vec<String> = HousingConfig::default()
        .regions
        .iter()
        .map(|r| r.name.clone())
        .collect();
    println!(
        "Rate change at month {SHOCK}; months {}-{}; {} paired seeds; change vs A",
        WINDOW.start,
        WINDOW.end,
        seeds.len()
    );
    for treatment in &runs[1..] {
        println!("{}", treatment.scenario);
        for name in &regions {
            let c = |m: &str| compare(&runs[0], treatment, &format!("{name}.{m}"), 7).unwrap();
            let index = c("index");
            println!(
                "  {name:<7} index {:+6.1}% [{:+.1}, {:+.1}]  P(-10% or more) {:3.0}%  time on market {:+5.2}  inventory {:+6.0}  investor exits {:+5.0}  demand shifted in {:+5.0}",
                100.0 * index.mean_difference / index.baseline_mean,
                100.0 * index.lower / index.baseline_mean,
                100.0 * index.upper / index.baseline_mean,
                100.0 * index.share_at_most(-0.10).unwrap(),
                c("time_on_market").mean_difference,
                c("inventory").mean_difference,
                c("investor_exits").mean_difference,
                c("shifted_in").mean_difference,
            );
        }
    }
}
