//! Calibrating the sample housing model to observed series.
//!
//! - [`apply`] sets a named model parameter, so a generic
//!   [`abmseed_calibration::ParameterSpace`] can drive the model;
//!   [`default_space`] lists the behavioural parameters with suggested
//!   ranges.
//! - [`simulate`] runs the model on several seeds and returns per-period
//!   means of the series that public statistics report, named
//!   `{region}.{metric}`: `price_index`, `sales`, `new_listings`,
//!   `inventory`, `sale_to_list`, `time_on_market`.
//! - [`mlit`] turns transaction-price CSV rows into a quarterly price-index
//!   target per region.
//!
//! The model and its defaults are illustrative; calibrating it to a real
//! market is an experiment, not a validated forecast. Check identification
//! with synthetic recovery (`examples/calibrate_housing.rs`) before reading
//! meaning into fitted values.
use std::collections::BTreeMap;

use abmseed_calibration::{Parameter, ParameterSpace, Simulated};
use abmseed_market::PriceRule;
use abmseed_market::scenario::Scenario;

use crate::{HousingConfig, HousingMarket, Observation};

/// Parameters [`apply`] understands, with suggested search ranges.
pub fn default_space() -> ParameterSpace {
    ParameterSpace::new(vec![
        Parameter::new("demand_scale", 0.5, 1.5),
        Parameter::new("investor_scale", 0.0, 2.0),
        Parameter::new("resale_hazard_bps", 20.0, 200.0),
        Parameter::new("list_markup_bps", 0.0, 1_500.0),
        Parameter::new("seller_discount_bps", 200.0, 2_000.0),
        Parameter::new("buyer_power_bps", 0.0, 10_000.0),
        Parameter::new("markdown_bps", 0.0, 500.0),
        Parameter::new("max_payment_share_bps", 1_500.0, 4_000.0),
        Parameter::new("expectation_weight_bps", 0.0, 15_000.0),
        Parameter::new("investor_exit_margin_bps", 0.0, 3_000.0),
        Parameter::new("construction_cost_scale", 0.6, 1.2),
    ])
    .expect("the default space is valid")
}

fn bps(value: f64) -> Result<u32, String> {
    if !(0.0..=10_000.0).contains(&value) {
        return Err(format!("{value} is outside 0..=10000 basis points"));
    }
    Ok(value.round() as u32)
}

fn scaled(base: u32, factor: f64) -> u32 {
    (f64::from(base) * factor).round().max(0.0) as u32
}

/// Set the parameter `name` to `value` in `config`. Scale parameters
/// multiply the per-region values of `base`, so repeated calls do not
/// compound.
pub fn apply(
    config: &mut HousingConfig,
    base: &HousingConfig,
    name: &str,
    value: f64,
) -> Result<(), String> {
    if !value.is_finite() {
        return Err(format!("{name} must be finite"));
    }
    match name {
        "demand_scale" | "investor_scale" | "construction_cost_scale" => {
            if value < 0.0 {
                return Err(format!("{name} must be nonnegative"));
            }
            for (region, original) in config.regions.iter_mut().zip(&base.regions) {
                match name {
                    "demand_scale" => {
                        region.households_per_tick = scaled(original.households_per_tick, value)
                    }
                    "investor_scale" => {
                        region.investors_per_tick = scaled(original.investors_per_tick, value)
                    }
                    _ => {
                        region.construction_cost_bps =
                            scaled(original.construction_cost_bps, value).max(1)
                    }
                }
            }
        }
        "resale_hazard_bps" => config.resale_hazard_bps = bps(value)?,
        "list_markup_bps" => config.list_markup_bps = bps(value)?,
        "seller_discount_bps" => config.seller_discount_bps = bps(value)?,
        "max_payment_share_bps" => config.max_payment_share_bps = bps(value)?,
        "max_loan_to_value_bps" => config.max_loan_to_value_bps = bps(value)?,
        "investor_exit_margin_bps" => config.investor_exit_margin_bps = bps(value)?,
        "expectation_weight_bps" => {
            if !(0.0..=100_000.0).contains(&value) {
                return Err("expectation_weight_bps must be in 0..=100000".into());
            }
            config.expectation_weight_bps = value.round() as u32;
        }
        "expectation_cap_bps" => config.expectation_cap_bps = bps(value)?,
        "buyer_power_bps" => {
            config.market.price_rule = PriceRule::Bargaining {
                buyer_power_bps: bps(value)?,
            }
        }
        "markdown_bps" => config.market.markdown_bps = bps(value)?,
        _ => return Err(format!("unknown parameter {name}")),
    }
    Ok(())
}

/// `base` with every named value applied.
pub fn configure(
    base: &HousingConfig,
    names: &[&str],
    values: &[f64],
) -> Result<HousingConfig, String> {
    if names.len() != values.len() {
        return Err("names and values must have the same length".into());
    }
    let mut config = base.clone();
    for (name, &value) in names.iter().zip(values) {
        apply(&mut config, base, name, value)?;
    }
    config.validate()?;
    Ok(config)
}

/// Period layout of simulated series.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Periods {
    /// Months simulated before period 0, so the model forgets its start.
    pub burn_in: u64,
    /// Months per period: 1 for monthly, 3 for quarterly data.
    pub months: u64,
    /// Number of periods.
    pub count: u64,
}

impl Periods {
    pub fn total_months(&self) -> u64 {
        self.months
            .saturating_mul(self.count)
            .saturating_add(self.burn_in)
    }
}

/// Longest run accepted from untrusted input. Every month keeps an
/// observation, so an unbounded horizon exhausts memory.
pub const MAX_MONTHS: u64 = 100_000;

/// Reject a run longer than [`MAX_MONTHS`].
pub fn check_horizon(months: u64) -> Result<(), &'static str> {
    if months > MAX_MONTHS {
        return Err("at most 100000 months");
    }
    Ok(())
}

/// Per-period series of one run. Flows (sales, new listings) are summed
/// over the months of a period; the index and inventory are means;
/// sale-to-list and time on market are sales-weighted means and are left
/// out of periods without sales.
pub fn series(config: &HousingConfig, observations: &[Observation], periods: Periods) -> Simulated {
    let mut out = Simulated::new();
    for (r, region) in config.regions.iter().enumerate() {
        let mut put = |metric: &str, period: u64, value: f64| {
            out.entry(format!("{}.{metric}", region.name))
                .or_default()
                .insert(period, value);
        };
        for p in 0..periods.count {
            let start = periods.burn_in + p * periods.months;
            let months: Vec<_> = observations
                .iter()
                .filter(|o| (start..start + periods.months).contains(&o.tick))
                .map(|o| &o.regions[r])
                .collect();
            if months.is_empty() {
                continue;
            }
            let n = months.len() as f64;
            let sales: u32 = months.iter().map(|m| m.sales).sum();
            put(
                "price_index",
                p,
                months.iter().map(|m| m.index as f64).sum::<f64>() / n,
            );
            put(
                "inventory",
                p,
                months
                    .iter()
                    .map(|m| f64::from(m.active_listings))
                    .sum::<f64>()
                    / n,
            );
            put("sales", p, f64::from(sales));
            put(
                "new_listings",
                p,
                months
                    .iter()
                    .map(|m| f64::from(m.resale_listings + m.new_builds))
                    .sum(),
            );
            if sales > 0 {
                let weighted = |f: fn(&crate::RegionObservation) -> Option<f64>| {
                    months
                        .iter()
                        .filter_map(|m| f(m).map(|v| v * f64::from(m.sales)))
                        .sum::<f64>()
                        / f64::from(sales)
                };
                put("sale_to_list", p, weighted(|m| m.mean_sale_to_list));
                put("time_on_market", p, weighted(|m| m.mean_time_on_market));
            }
        }
    }
    out
}

/// Mean series over `seeds`. A period missing in some runs is averaged
/// over the runs that have it.
pub fn simulate(
    config: &HousingConfig,
    scenario: &Scenario,
    seeds: &[u64],
    periods: Periods,
) -> Result<Simulated, String> {
    check_horizon(periods.total_months())?;
    check_horizon(periods.count)?;
    let runs = abmseed::sweep(seeds, |seed| -> Result<Simulated, String> {
        let mut model = HousingMarket::new(config.clone(), scenario.clone(), seed)?;
        model.run(periods.total_months())?;
        Ok(series(config, model.observations(), periods))
    });
    let mut sums: BTreeMap<String, BTreeMap<u64, (f64, f64)>> = BTreeMap::new();
    for run in runs {
        for (name, points) in run? {
            let entry = sums.entry(name).or_default();
            for (p, v) in points {
                let (sum, n) = entry.entry(p).or_insert((0.0, 0.0));
                *sum += v;
                *n += 1.0;
            }
        }
    }
    Ok(sums
        .into_iter()
        .map(|(k, v)| (k, v.into_iter().map(|(p, (s, n))| (p, s / n)).collect()))
        .collect())
}

/// Import of transaction-price CSV files in the layout of Japan's MLIT
/// real-estate transaction price data (不動産取引価格情報).
pub mod mlit {
    use std::collections::BTreeMap;

    use abmseed_calibration::{Normalization, TargetSeries, TargetSet};

    /// Split one CSV line, honouring double quotes.
    fn fields(line: &str) -> Vec<String> {
        let mut out = Vec::new();
        let mut field = String::new();
        let mut quoted = false;
        let mut chars = line.chars().peekable();
        while let Some(c) = chars.next() {
            match c {
                '"' if quoted && chars.peek() == Some(&'"') => {
                    field.push('"');
                    chars.next();
                }
                '"' => quoted = !quoted,
                ',' if !quoted => out.push(std::mem::take(&mut field)),
                _ => field.push(c),
            }
        }
        out.push(field);
        out
    }

    /// Parse a period such as `2024年第1四半期` into (year, quarter).
    pub fn quarter(text: &str) -> Option<(u32, u32)> {
        let (year, rest) = text.trim().split_once('年')?;
        let digit = rest
            .chars()
            .find(|c| c.is_ascii_digit() || ('１'..='４').contains(c))?;
        let q = match digit {
            '１' => 1,
            '２' => 2,
            '３' => 3,
            '４' => 4,
            d => d.to_digit(10)?,
        };
        (1..=4)
            .contains(&q)
            .then_some((year.trim().parse().ok()?, q))
    }

    fn number(text: &str) -> Option<f64> {
        let cleaned: String = text
            .chars()
            .filter(|c| c.is_ascii_digit() || *c == '.')
            .collect();
        if cleaned.is_empty() || cleaned.len() != text.trim().replace(',', "").len() {
            return None;
        }
        cleaned.parse().ok()
    }

    /// Columns looked up by header name.
    pub struct Columns<'a> {
        pub kind: &'a str,
        pub municipality: &'a str,
        pub price: &'a str,
        pub area: &'a str,
        pub period: &'a str,
    }

    /// Header names of the MLIT CSV download. Check them against your file:
    /// the source has changed its layout before.
    pub const DEFAULT_COLUMNS: Columns<'static> = Columns {
        kind: "種類",
        municipality: "市区町村名",
        price: "取引価格（総額）",
        area: "面積（㎡）",
        period: "取引時期",
    };

    /// Summary of an import, to check what was skipped.
    #[derive(Debug, Clone, Default, PartialEq, Eq)]
    pub struct ImportReport {
        pub rows: usize,
        pub used: usize,
        pub other_kind: usize,
        pub unmapped_region: usize,
        pub unparsed: usize,
    }

    /// Quarterly `{region}.price_index` targets: the median price per
    /// square metre of rows of `kind` (for example `中古マンション等`),
    /// times `typical_area_m2`, so the series is the price of a typical
    /// unit like the model's index. `region_of` maps a municipality name to
    /// a model region (`None` drops the row). Period 0 is
    /// `start` = (year, quarter). The input must be UTF-8; convert
    /// Shift_JIS downloads first (for example with `iconv -f SHIFT_JIS`).
    pub fn price_index_targets(
        csv: &str,
        columns: &Columns,
        kind: &str,
        region_of: impl Fn(&str) -> Option<String>,
        typical_area_m2: f64,
        start: (u32, u32),
    ) -> Result<(TargetSet, ImportReport), String> {
        let mut lines = csv.lines().filter(|l| !l.trim().is_empty());
        let header = fields(
            lines
                .next()
                .ok_or("empty CSV")?
                .trim_start_matches('\u{feff}'),
        );
        let find = |name: &str| {
            header
                .iter()
                .position(|h| h.trim() == name)
                .ok_or_else(|| format!("missing column {name}"))
        };
        let (k, m, p, a, t) = (
            find(columns.kind)?,
            find(columns.municipality)?,
            find(columns.price)?,
            find(columns.area)?,
            find(columns.period)?,
        );
        let mut report = ImportReport::default();
        let mut groups: BTreeMap<(String, u64), Vec<f64>> = BTreeMap::new();
        for line in lines {
            report.rows += 1;
            let f = fields(line);
            let get = |i: usize| f.get(i).map_or("", |s| s.trim());
            if get(k) != kind {
                report.other_kind += 1;
                continue;
            }
            let Some(region) = region_of(get(m)) else {
                report.unmapped_region += 1;
                continue;
            };
            let parsed = (number(get(p)), number(get(a)), quarter(get(t)));
            let (Some(price), Some(area), Some((year, q))) = parsed else {
                report.unparsed += 1;
                continue;
            };
            let index = i64::from(year * 4 + q) - i64::from(start.0 * 4 + start.1);
            if area <= 0.0 || index < 0 {
                report.unparsed += 1;
                continue;
            }
            groups
                .entry((region, index as u64))
                .or_default()
                .push(price / area);
            report.used += 1;
        }
        let mut set = TargetSet::default();
        for ((region, period), mut unit_prices) in groups {
            unit_prices.sort_by(f64::total_cmp);
            let n = unit_prices.len();
            let median = if n % 2 == 1 {
                unit_prices[n / 2]
            } else {
                (unit_prices[n / 2 - 1] + unit_prices[n / 2]) / 2.0
            };
            set.series
                .entry(format!("{region}.price_index"))
                .or_insert_with(|| TargetSeries {
                    normalization: Normalization::Level,
                    weight: 1.0,
                    points: BTreeMap::new(),
                })
                .points
                .insert(period, median * typical_area_m2);
        }
        Ok((set, report))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn apply_rejects_unknown_and_out_of_range_values() {
        let base = HousingConfig::default();
        let mut config = base.clone();
        assert!(apply(&mut config, &base, "nope", 1.0).is_err());
        assert!(apply(&mut config, &base, "seller_discount_bps", 20_000.0).is_err());
        apply(&mut config, &base, "demand_scale", 2.0).unwrap();
        apply(&mut config, &base, "demand_scale", 2.0).unwrap();
        assert_eq!(
            config.regions[0].households_per_tick,
            base.regions[0].households_per_tick * 2
        );
        for name in default_space().names() {
            apply(
                &mut config,
                &base,
                name,
                default_space()
                    .parameters
                    .iter()
                    .find(|p| p.name == name)
                    .unwrap()
                    .min,
            )
            .unwrap();
        }
    }

    #[test]
    fn mlit_rows_become_quarterly_medians() {
        let csv = "\u{feff}種類,市区町村名,取引価格（総額）,面積（㎡）,取引時期\n\
                   中古マンション等,千代田区,\"60,000,000\",60,2024年第1四半期\n\
                   中古マンション等,千代田区,40000000,50,2024年第1四半期\n\
                   中古マンション等,千代田区,30000000,50,2024年第１四半期\n\
                   中古マンション等,八王子市,20000000,70,2024年第2四半期\n\
                   宅地(土地),千代田区,90000000,100,2024年第1四半期\n\
                   中古マンション等,不明,1,1,2024年第1四半期\n\
                   中古マンション等,千代田区,1,2000㎡以上,2024年第1四半期\n";
        let region = |m: &str| match m {
            "千代田区" => Some("center".to_string()),
            "八王子市" => Some("suburb".to_string()),
            _ => None,
        };
        let (set, report) = mlit::price_index_targets(
            csv,
            &mlit::DEFAULT_COLUMNS,
            "中古マンション等",
            region,
            60.0,
            (2024, 1),
        )
        .unwrap();
        assert_eq!(
            set.series["center.price_index"].points[&0],
            800_000.0 * 60.0
        );
        assert_eq!(
            set.series["suburb.price_index"].points[&1],
            20_000_000.0 / 70.0 * 60.0
        );
        assert_eq!(
            (
                report.rows,
                report.used,
                report.other_kind,
                report.unmapped_region,
                report.unparsed
            ),
            (7, 4, 1, 1, 1)
        );
        assert_eq!(mlit::quarter("2023年第4四半期"), Some((2023, 4)));
        assert_eq!(mlit::quarter("2023年"), None);
    }
}
