//! Scenario comparison for external shocks.
//!
//! A [`Scenario`] names a set of parameter [`Path`]s over ticks, such as a
//! funding rate, a demand multiplier, or a tax rate. The engine does not know
//! what the parameters mean: a domain model reads them each tick and turns
//! them into reservation prices, entry, or supply. [`run_scenarios`] runs
//! every scenario with the same seeds (common random numbers), and
//! [`compare`] reports the paired difference of a metric against a
//! baseline with a bootstrap interval and the distribution of relative
//! changes, so questions such as "how likely is a fall of 10% or more" are
//! answered per seed rather than from averages.
use std::collections::BTreeMap;
use std::ops::Range;

use serde::{Deserialize, Serialize};

use crate::{Price, SearchMarket};

/// One change of a [`Path`]: from tick `at`, move to `value`, linearly over
/// `ramp` ticks (0 for an immediate step).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PathChange {
    pub at: u64,
    pub value: u64,
    #[serde(default)]
    pub ramp: u64,
}

/// Integer parameter over time: piecewise constant with optional linear
/// ramps. Integers keep scenarios exact across platforms; use the unit that
/// suits the parameter (ppm per tick for rates, basis points for shares).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Path {
    pub initial: u64,
    #[serde(default)]
    pub changes: Vec<PathChange>,
}

impl Path {
    pub fn constant(value: u64) -> Self {
        Self {
            initial: value,
            changes: Vec::new(),
        }
    }

    /// Add an immediate step to `value` at tick `at`.
    pub fn step(mut self, at: u64, value: u64) -> Self {
        self.changes.push(PathChange { at, value, ramp: 0 });
        self
    }

    /// Add a linear move to `value` starting at tick `at` and reached at
    /// tick `at + ramp`.
    pub fn ramp(mut self, at: u64, ramp: u64, value: u64) -> Self {
        self.changes.push(PathChange { at, value, ramp });
        self
    }

    /// Changes must be in time order and must not overlap.
    pub fn validate(&self) -> Result<(), &'static str> {
        let mut free_from = 0u64;
        for change in &self.changes {
            if change.at < free_from {
                return Err("path changes must be in time order and must not overlap");
            }
            free_from = change
                .at
                .checked_add(change.ramp)
                .ok_or("path ramp overflow")?;
        }
        Ok(())
    }

    /// Value in effect at `tick`. Ramps round toward the earlier value.
    pub fn value_at(&self, tick: u64) -> u64 {
        let mut value = self.initial;
        for change in &self.changes {
            if tick < change.at {
                break;
            }
            let elapsed = tick - change.at;
            if change.ramp == 0 || elapsed >= change.ramp {
                value = change.value;
            } else {
                let from = i128::from(value);
                let delta = i128::from(change.value) - from;
                let moved = delta * i128::from(elapsed) / i128::from(change.ramp);
                value = (from + moved) as u64;
                break;
            }
        }
        value
    }
}

/// A named set of parameter paths.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Scenario {
    pub name: String,
    pub paths: BTreeMap<String, Path>,
}

impl Scenario {
    pub fn new(name: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            paths: BTreeMap::new(),
        }
    }

    /// Set the path of parameter `key`.
    pub fn with(mut self, key: impl Into<String>, path: Path) -> Self {
        self.paths.insert(key.into(), path);
        self
    }

    pub fn validate(&self) -> Result<(), &'static str> {
        self.paths.values().try_for_each(Path::validate)
    }

    /// Value of `key` at `tick`, or `None` when the scenario has no such
    /// parameter.
    pub fn value(&self, key: &str, tick: u64) -> Option<u64> {
        self.paths.get(key).map(|path| path.value_at(tick))
    }

    /// Value of `key` at `tick`, or `default` when the scenario leaves the
    /// parameter unspecified.
    pub fn value_or(&self, key: &str, tick: u64, default: u64) -> u64 {
        self.value(key, tick).unwrap_or(default)
    }
}

/// Outcome measures over a window of ticks. Means over an empty set of
/// trades are `None`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MarketSummary {
    pub ticks: u64,
    pub sales: u64,
    pub mean_price: Option<f64>,
    pub median_price: Option<f64>,
    pub mean_time_on_market: Option<f64>,
    /// Mean of price / ask at sale (negotiation discount).
    pub mean_sale_to_ask: Option<f64>,
    /// Mean of price / initial ask (negotiation plus markdowns).
    pub mean_sale_to_initial_ask: Option<f64>,
    /// Share of sales whose ask had been cut before the sale.
    pub marked_down_share: Option<f64>,
    pub expirations: u64,
    pub withdrawals: u64,
    /// Listings and buyers left when the summary was taken.
    pub active_listings: u64,
    pub waiting_buyers: u64,
}

impl MarketSummary {
    /// Summarize trades and withdrawals whose tick lies in `ticks`, plus the
    /// market's current inventory.
    pub fn window(market: &SearchMarket, ticks: Range<u64>) -> Self {
        let trades: Vec<_> = market
            .trades()
            .iter()
            .filter(|t| ticks.contains(&t.tick))
            .collect();
        let n = trades.len();
        let mean = |f: &dyn Fn(&crate::Trade) -> f64| {
            (n > 0).then(|| trades.iter().map(|t| f(t)).sum::<f64>() / n as f64)
        };
        let ratio = |a: Price, b: Price| if b == 0 { 1.0 } else { a as f64 / b as f64 };
        let mut prices: Vec<Price> = trades.iter().map(|t| t.price).collect();
        prices.sort_unstable();
        let median_price = (n > 0).then(|| {
            if n % 2 == 1 {
                prices[n / 2] as f64
            } else {
                (prices[n / 2 - 1] as f64 + prices[n / 2] as f64) / 2.0
            }
        });
        let withdrawals = market
            .withdrawals()
            .iter()
            .filter(|w| ticks.contains(&w.tick));
        let expirations = withdrawals.clone().filter(|w| w.expired).count() as u64;
        Self {
            ticks: ticks.end.saturating_sub(ticks.start),
            sales: n as u64,
            mean_price: mean(&|t| t.price as f64),
            median_price,
            mean_time_on_market: mean(&|t| t.time_on_market as f64),
            mean_sale_to_ask: mean(&|t| ratio(t.price, t.ask)),
            mean_sale_to_initial_ask: mean(&|t| ratio(t.price, t.initial_ask)),
            marked_down_share: mean(&|t| f64::from(u8::from(t.ask < t.initial_ask))),
            expirations,
            withdrawals: withdrawals.count() as u64 - expirations,
            active_listings: market.listings().len() as u64,
            waiting_buyers: market.buyers().len() as u64,
        }
    }

    /// Named metrics for [`run_scenarios`]; undefined means are left out.
    pub fn metrics(&self) -> Metrics {
        let mut metrics = Metrics::new();
        let mut put = |key: &str, value: Option<f64>| {
            if let Some(value) = value {
                metrics.insert(key.to_string(), value);
            }
        };
        put("sales", Some(self.sales as f64));
        put("mean_price", self.mean_price);
        put("median_price", self.median_price);
        put("mean_time_on_market", self.mean_time_on_market);
        put("mean_sale_to_ask", self.mean_sale_to_ask);
        put("mean_sale_to_initial_ask", self.mean_sale_to_initial_ask);
        put("marked_down_share", self.marked_down_share);
        put("expirations", Some(self.expirations as f64));
        put("withdrawals", Some(self.withdrawals as f64));
        put("active_listings", Some(self.active_listings as f64));
        put("waiting_buyers", Some(self.waiting_buyers as f64));
        metrics
    }
}

/// Named outcome measures of one run.
pub type Metrics = BTreeMap<String, f64>;

/// Every run of one scenario, in seed order.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct ScenarioRuns {
    pub scenario: String,
    pub seeds: Vec<u64>,
    pub metrics: Vec<Metrics>,
}

impl ScenarioRuns {
    /// Values of one metric across seeds; `None` where a run lacks it.
    pub fn values(&self, metric: &str) -> Vec<Option<f64>> {
        self.metrics
            .iter()
            .map(|m| m.get(metric).copied())
            .collect()
    }
}

/// Run every scenario with every seed. Each scenario sees the same seeds,
/// so differences between scenarios are not blurred by different random
/// draws. With the `parallel` feature, replicas run on Rayon; results are
/// identical and in input order either way.
pub fn run_scenarios(
    scenarios: &[Scenario],
    seeds: &[u64],
    run: impl Fn(&Scenario, u64) -> Metrics + Sync + Send,
) -> Result<Vec<ScenarioRuns>, &'static str> {
    scenarios.iter().try_for_each(Scenario::validate)?;
    let results = abmseed_core::sweep_parameters(scenarios, seeds, run);
    Ok(scenarios
        .iter()
        .zip(results)
        .map(|(scenario, metrics)| ScenarioRuns {
            scenario: scenario.name.clone(),
            seeds: seeds.to_vec(),
            metrics,
        })
        .collect())
}

/// Paired comparison of one metric between a treatment and a baseline.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Comparison {
    pub metric: String,
    pub baseline: String,
    pub treatment: String,
    /// Seeds where both runs report the metric.
    pub pairs: usize,
    pub baseline_mean: f64,
    pub treatment_mean: f64,
    /// Mean of treatment minus baseline, with a 95% paired bootstrap
    /// percentile interval.
    pub mean_difference: f64,
    pub lower: f64,
    pub upper: f64,
    /// Per-seed relative change (treatment / baseline - 1), in seed order,
    /// for seeds with a non-zero baseline.
    pub relative_changes: Vec<f64>,
}

impl Comparison {
    /// Share of seeds whose relative change is at most `threshold`, such as
    /// -0.10 for "fell by 10% or more". `None` without relative changes.
    pub fn share_at_most(&self, threshold: f64) -> Option<f64> {
        let n = self.relative_changes.len();
        (n > 0).then(|| {
            self.relative_changes
                .iter()
                .filter(|&&r| r <= threshold)
                .count() as f64
                / n as f64
        })
    }

    /// Share of seeds whose relative change is at least `threshold`.
    pub fn share_at_least(&self, threshold: f64) -> Option<f64> {
        let n = self.relative_changes.len();
        (n > 0).then(|| {
            self.relative_changes
                .iter()
                .filter(|&&r| r >= threshold)
                .count() as f64
                / n as f64
        })
    }
}

/// Compare `metric` between runs that used the same seeds. Seeds where
/// either run lacks the metric are skipped.
pub fn compare(
    baseline: &ScenarioRuns,
    treatment: &ScenarioRuns,
    metric: &str,
    bootstrap_seed: u64,
) -> Result<Comparison, &'static str> {
    if baseline.seeds != treatment.seeds {
        return Err("scenarios must be run with the same seeds");
    }
    let pairs: Vec<(f64, f64)> = baseline
        .values(metric)
        .into_iter()
        .zip(treatment.values(metric))
        .filter_map(|(b, t)| Some((b?, t?)))
        .collect();
    if pairs.is_empty() {
        return Err("no seed reports the metric in both scenarios");
    }
    let differences: Vec<f64> = pairs.iter().map(|(b, t)| t - b).collect();
    let (mean_difference, lower, upper) =
        abmseed_core::paired_interval(&differences, bootstrap_seed)
            .ok_or("metric values must be finite")?;
    let n = pairs.len() as f64;
    Ok(Comparison {
        metric: metric.to_string(),
        baseline: baseline.scenario.clone(),
        treatment: treatment.scenario.clone(),
        pairs: pairs.len(),
        baseline_mean: pairs.iter().map(|p| p.0).sum::<f64>() / n,
        treatment_mean: pairs.iter().map(|p| p.1).sum::<f64>() / n,
        mean_difference,
        lower,
        upper,
        relative_changes: pairs
            .iter()
            .filter(|p| p.0 != 0.0)
            .map(|(b, t)| t / b - 1.0)
            .collect(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::MarketConfig;

    #[test]
    fn paths_step_and_ramp() {
        let path = Path::constant(100).step(5, 200).ramp(10, 4, 0);
        path.validate().unwrap();
        let values: Vec<u64> = [0, 4, 5, 9, 10, 11, 12, 13, 14, 99]
            .iter()
            .map(|&t| path.value_at(t))
            .collect();
        assert_eq!(values, [100, 100, 200, 200, 200, 150, 100, 50, 0, 0]);
        assert!(
            Path::constant(0)
                .ramp(5, 3, 1)
                .step(7, 2)
                .validate()
                .is_err()
        );
        assert!(Path::constant(0).step(5, 1).step(4, 2).validate().is_err());
        let scenario = Scenario::new("s").with("rate", path);
        assert_eq!(scenario.value("rate", 5), Some(200));
        assert_eq!(scenario.value_or("demand", 5, 7), 7);
    }

    #[test]
    fn summary_measures_a_window() {
        let mut market = SearchMarket::new(
            MarketConfig {
                markdown_bps: 1_000,
                ..Default::default()
            },
            0,
        )
        .unwrap();
        market.list(0, 100, 50).unwrap();
        market.list(1, 300, 50).unwrap();
        market.add_buyer(0, 100).unwrap();
        market.step().unwrap();
        market.add_buyer(1, 270).unwrap();
        market.step().unwrap();
        let s = MarketSummary::window(&market, 0..2);
        assert_eq!(
            (s.sales, s.mean_price, s.median_price),
            (2, Some(185.0), Some(185.0))
        );
        assert_eq!(s.mean_time_on_market, Some(0.5));
        assert_eq!(s.marked_down_share, Some(0.5));
        assert_eq!(s.mean_sale_to_initial_ask, Some(0.95));
        let empty = MarketSummary::window(&market, 5..9);
        assert_eq!((empty.sales, empty.mean_price), (0, None));
        assert!(!empty.metrics().contains_key("mean_price"));
    }

    #[test]
    fn identical_scenarios_compare_to_zero() {
        let scenarios = [Scenario::new("a"), Scenario::new("b")];
        let runs = run_scenarios(&scenarios, &[1, 2, 3], |_, seed| {
            Metrics::from([("x".to_string(), seed as f64)])
        })
        .unwrap();
        let c = compare(&runs[0], &runs[1], "x", 0).unwrap();
        assert_eq!((c.mean_difference, c.lower, c.upper), (0.0, 0.0, 0.0));
        assert_eq!(c.share_at_most(0.0), Some(1.0));
        assert!(compare(&runs[0], &runs[1], "y", 0).is_err());
    }
}
