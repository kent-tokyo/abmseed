//! Browser bindings for the sample housing-market model.
//!
//! The page in `index.html` sends a JSON [`Settings`] object to [`simulate`]
//! and draws the JSON [`Report`] it gets back. Every run pairs a baseline
//! with the shocked scenario on the same seeds, so the two arms are
//! identical until the shock month and differences after it come from the
//! shock alone. The model's parameters are illustrative, not calibrated.
#![forbid(unsafe_code)]

use abmseed_housing::{
    ANNUAL_RATE, DEMAND, HousingConfig, HousingMarket, INCOME, Observation, RegionObservation,
};
use abmseed_market::scenario::{Path, Scenario};
use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

const UNCHANGED: i64 = 10_000;
/// Months at the end of the horizon summarised in [`RegionSummary`].
pub const SUMMARY_MONTHS: u64 = 12;

/// What the page lets a reader change. Missing fields take their defaults.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Settings {
    /// First seed; runs use `seed..seed + runs`.
    pub seed: u64,
    /// Paired runs averaged in the report, 1 to 32.
    pub runs: u32,
    /// Simulated months, 24 to 240.
    pub months: u64,
    /// Month at which the scenario starts to differ from the baseline.
    pub shock_month: u64,
    /// Change in the annual mortgage rate, basis points (-150 to 500).
    pub rate_change_bps: i64,
    /// Months over which the rate change phases in; 0 is a step.
    pub rate_ramp_months: u64,
    /// Change in household and investor arrivals, basis points (-5000 to 5000).
    pub demand_change_bps: i64,
    /// Change in household income, basis points (-3000 to 3000).
    pub income_change_bps: i64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            seed: 1,
            runs: 4,
            months: 96,
            shock_month: 24,
            rate_change_bps: 100,
            rate_ramp_months: 0,
            demand_change_bps: 0,
            income_change_bps: 0,
        }
    }
}

impl Settings {
    pub fn validate(&self) -> Result<(), String> {
        let check = |ok: bool, message: &str| if ok { Ok(()) } else { Err(message.to_string()) };
        check((1..=32).contains(&self.runs), "runs must be 1 to 32")?;
        check(
            (24..=240).contains(&self.months),
            "months must be 24 to 240",
        )?;
        check(
            (1..self.months).contains(&self.shock_month),
            "shock_month must fall inside the horizon",
        )?;
        check(
            self.seed.checked_add(u64::from(self.runs)).is_some(),
            "seed is too large",
        )?;
        check(
            (-150..=500).contains(&self.rate_change_bps),
            "rate_change_bps must be -150 to 500",
        )?;
        check(
            self.rate_ramp_months <= 36,
            "rate_ramp_months must be 0 to 36",
        )?;
        check(
            (-5_000..=5_000).contains(&self.demand_change_bps),
            "demand_change_bps must be -5000 to 5000",
        )?;
        check(
            (-3_000..=3_000).contains(&self.income_change_bps),
            "income_change_bps must be -3000 to 3000",
        )
    }

    /// The shocked scenario. The baseline is [`Scenario::new`] with no paths.
    pub fn scenario(&self, base_rate_bps: u64) -> Scenario {
        let rate = base_rate_bps.saturating_add_signed(self.rate_change_bps);
        let at = self.shock_month;
        let shift = |change: i64| (UNCHANGED + change) as u64;
        Scenario::new("scenario")
            .with(
                ANNUAL_RATE,
                Path::constant(base_rate_bps).ramp(at, self.rate_ramp_months, rate),
            )
            .with(
                DEMAND,
                Path::constant(UNCHANGED as u64).step(at, shift(self.demand_change_bps)),
            )
            .with(
                INCOME,
                Path::constant(UNCHANGED as u64).step(at, shift(self.income_change_bps)),
            )
    }
}

/// Monthly series for one region, averaged over runs.
#[derive(Debug, Clone, Default, PartialEq, Serialize)]
pub struct RegionSeries {
    /// Price index, 100 = the baseline's mean index in the month before the shock.
    pub index: Vec<f64>,
    pub sales: Vec<f64>,
    /// Active listings at the end of the month.
    pub inventory: Vec<f64>,
    /// Sales-weighted mean months on market; `null` in a month without sales.
    pub time_on_market: Vec<Option<f64>>,
    pub investor_exits: Vec<f64>,
    /// Households who moved their search into this region.
    pub shifted_in: Vec<f64>,
}

/// One arm of the experiment.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Arm {
    /// Annual mortgage rate, basis points.
    pub rate_bps: Vec<u64>,
    pub regions: Vec<RegionSeries>,
}

/// Scenario minus baseline over the last [`SUMMARY_MONTHS`] months.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct RegionSummary {
    pub region: String,
    /// Mean paired change of the window's mean index, percent.
    pub index_change_pct: f64,
    /// Smallest and largest paired change among runs, percent.
    pub index_change_min_pct: f64,
    pub index_change_max_pct: f64,
    /// Change in total sales over the window, percent of the baseline.
    pub sales_change_pct: Option<f64>,
    /// Change in mean active listings over the window.
    pub inventory_change: f64,
    /// Change in investor exits from the shock month to the end.
    pub investor_exits_change: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Report {
    pub settings: Settings,
    pub regions: Vec<String>,
    /// First month of the summary window.
    pub summary_from: u64,
    pub baseline: Arm,
    pub scenario: Arm,
    pub summary: Vec<RegionSummary>,
}

fn run(config: &HousingConfig, scenario: Scenario, seed: u64, months: u64) -> Vec<Observation> {
    let mut model =
        HousingMarket::new(config.clone(), scenario, seed).expect("default config is valid");
    model.run(months).expect("default config runs");
    model.observations().to_vec()
}

fn average(runs: &[Vec<Observation>], regions: usize, months: usize, base: f64) -> Arm {
    let n = runs.len() as f64;
    let mut out = vec![RegionSeries::default(); regions];
    for (r, series) in out.iter_mut().enumerate() {
        for t in 0..months {
            let sum = |f: &dyn Fn(&RegionObservation) -> f64| {
                runs.iter().map(|run| f(&run[t].regions[r])).sum::<f64>()
            };
            series
                .index
                .push(100.0 * sum(&|o| o.index as f64) / n / base);
            let sales = sum(&|o| f64::from(o.sales));
            series.sales.push(sales / n);
            series
                .inventory
                .push(sum(&|o| f64::from(o.active_listings)) / n);
            let weighted = sum(&|o| o.mean_time_on_market.unwrap_or(0.0) * f64::from(o.sales));
            series
                .time_on_market
                .push((sales > 0.0).then_some(weighted / sales));
            series
                .investor_exits
                .push(sum(&|o| f64::from(o.investor_exits)) / n);
            series
                .shifted_in
                .push(sum(&|o| f64::from(o.shifted_in)) / n);
        }
    }
    Arm {
        rate_bps: runs[0].iter().map(|o| o.annual_rate_bps).collect(),
        regions: out,
    }
}

/// Run the paired experiment.
pub fn simulate(settings: &Settings) -> Result<Report, String> {
    settings.validate()?;
    let config = HousingConfig::default();
    let regions: Vec<String> = config.regions.iter().map(|r| r.name.clone()).collect();
    let months = settings.months as usize;
    let shocked = settings.scenario(config.base_annual_rate_bps);
    let mut baseline = Vec::new();
    let mut scenario = Vec::new();
    for seed in settings.seed..settings.seed + u64::from(settings.runs) {
        baseline.push(run(
            &config,
            Scenario::new("baseline"),
            seed,
            settings.months,
        ));
        scenario.push(run(&config, shocked.clone(), seed, settings.months));
    }
    let from = settings
        .shock_month
        .max(settings.months.saturating_sub(SUMMARY_MONTHS)) as usize;
    let window = from..months;
    let width = window.len() as f64;
    let before = settings.shock_month as usize - 1;
    let mut summary = Vec::new();
    let mut bases = Vec::new();
    for (r, name) in regions.iter().enumerate() {
        let base = baseline
            .iter()
            .map(|run| run[before].regions[r].index as f64)
            .sum::<f64>()
            / baseline.len() as f64;
        bases.push(base.max(1.0));
        let total = |run: &Vec<Observation>,
                     range: std::ops::Range<usize>,
                     f: &dyn Fn(&RegionObservation) -> f64| {
            run[range].iter().map(|o| f(&o.regions[r])).sum::<f64>()
        };
        let changes: Vec<f64> = baseline
            .iter()
            .zip(&scenario)
            .map(|(b, s)| {
                let index = |run| total(run, window.clone(), &|o| o.index as f64);
                100.0 * (index(s) - index(b)) / index(b).max(1.0)
            })
            .collect();
        let mean_total = |runs: &[Vec<Observation>],
                          range: std::ops::Range<usize>,
                          f: &dyn Fn(&RegionObservation) -> f64| {
            runs.iter()
                .map(|run| total(run, range.clone(), f))
                .sum::<f64>()
                / runs.len() as f64
        };
        let sales = |runs| mean_total(runs, window.clone(), &|o| f64::from(o.sales));
        let inventory =
            |runs| mean_total(runs, window.clone(), &|o| f64::from(o.active_listings)) / width;
        let after = settings.shock_month as usize..months;
        let exits = |runs| mean_total(runs, after.clone(), &|o| f64::from(o.investor_exits));
        summary.push(RegionSummary {
            region: name.clone(),
            index_change_pct: changes.iter().sum::<f64>() / changes.len() as f64,
            index_change_min_pct: changes.iter().copied().fold(f64::INFINITY, f64::min),
            index_change_max_pct: changes.iter().copied().fold(f64::NEG_INFINITY, f64::max),
            sales_change_pct: (sales(&baseline) > 0.0)
                .then(|| 100.0 * (sales(&scenario) - sales(&baseline)) / sales(&baseline)),
            inventory_change: inventory(&scenario) - inventory(&baseline),
            investor_exits_change: exits(&scenario) - exits(&baseline),
        });
    }
    let arm = |runs: &[Vec<Observation>]| {
        let mut arm = average(runs, regions.len(), months, 1.0);
        for (series, base) in arm.regions.iter_mut().zip(&bases) {
            series.index.iter_mut().for_each(|v| *v /= base);
        }
        arm
    };
    Ok(Report {
        settings: settings.clone(),
        regions: regions.clone(),
        summary_from: from as u64,
        baseline: arm(&baseline),
        scenario: arm(&scenario),
        summary,
    })
}

/// Default settings as JSON, for the page's initial controls.
#[wasm_bindgen]
pub fn default_settings() -> String {
    serde_json::to_string(&Settings::default()).expect("settings serialize")
}

/// Run [`simulate`] on JSON settings and return the JSON report.
#[wasm_bindgen]
pub fn simulate_json(settings: &str) -> Result<String, String> {
    let settings: Settings = serde_json::from_str(settings).map_err(|e| e.to_string())?;
    let report = simulate(&settings)?;
    serde_json::to_string(&report).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn small(change: i64) -> Settings {
        Settings {
            runs: 2,
            months: 48,
            shock_month: 12,
            rate_change_bps: change,
            ..Settings::default()
        }
    }

    #[test]
    fn arms_match_until_the_shock() {
        let report = simulate(&small(200)).unwrap();
        for (b, s) in report.baseline.regions.iter().zip(&report.scenario.regions) {
            assert_eq!(b.index[..12], s.index[..12]);
            assert_eq!(b.sales[..12], s.sales[..12]);
            assert_eq!(b.index.len(), 48);
        }
        assert_eq!(report.scenario.rate_bps[11], 150);
        assert_eq!(report.scenario.rate_bps[12], 350);
        assert!(report.baseline.rate_bps.iter().all(|&r| r == 150));
        assert_eq!(report.summary_from, 36);
        for series in &report.baseline.regions {
            assert!((series.index[11] - 100.0).abs() < 1e-9);
        }
    }

    #[test]
    fn no_shock_means_no_difference() {
        let report = simulate(&small(0)).unwrap();
        assert_eq!(report.baseline, report.scenario);
        for summary in &report.summary {
            assert_eq!(summary.index_change_pct, 0.0);
            assert_eq!(summary.inventory_change, 0.0);
        }
    }

    #[test]
    fn higher_rates_lower_prices() {
        let report = simulate(&small(300)).unwrap();
        let mean: f64 = report
            .summary
            .iter()
            .map(|s| s.index_change_pct)
            .sum::<f64>()
            / report.summary.len() as f64;
        assert!(mean < 0.0, "{:?}", report.summary);
    }

    #[test]
    fn json_round_trip_and_errors() {
        let report = simulate_json(r#"{"runs":1,"months":24,"shock_month":6}"#).unwrap();
        let value: serde_json::Value = serde_json::from_str(&report).unwrap();
        assert_eq!(value["regions"].as_array().unwrap().len(), 3);
        assert_eq!(value["settings"]["rate_change_bps"], 100);
        assert_eq!(
            serde_json::from_str::<Settings>(&default_settings()).unwrap(),
            Settings::default()
        );
        assert!(simulate_json(r#"{"unknown":1}"#).is_err());
        assert!(simulate_json(r#"{"runs":0}"#).unwrap_err().contains("runs"));
        assert!(simulate_json(r#"{"shock_month":96}"#).is_err());
        assert!(simulate_json(r#"{"rate_change_bps":-200}"#).is_err());
    }
}
