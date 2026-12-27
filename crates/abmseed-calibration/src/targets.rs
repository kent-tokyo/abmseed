use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

/// How a series is compared.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Normalization {
    /// Compare levels directly, for prices and ratios in the same units.
    #[default]
    Level,
    /// Divide each series by its own mean over the compared periods, for
    /// counts whose scale differs between the model and the data (a model
    /// with fewer agents than the real market).
    Mean,
}

/// One observed series: values by period index.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct TargetSeries {
    #[serde(default)]
    pub normalization: Normalization,
    /// Weight of this series in the total loss.
    #[serde(default = "one")]
    pub weight: f64,
    pub points: BTreeMap<u64, f64>,
}

fn one() -> f64 {
    1.0
}

/// Simulated series: name → period → value.
pub type Simulated = BTreeMap<String, BTreeMap<u64, f64>>;

/// Loss of a simulation against a target set.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LossReport {
    /// Weighted mean of the per-series losses.
    pub total: f64,
    /// Root mean squared error of each series after normalization, divided
    /// by the mean absolute observed value, so series in different units
    /// are comparable.
    pub series: BTreeMap<String, f64>,
}

/// Observed series keyed by name, such as `center.price_index`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct TargetSet {
    pub series: BTreeMap<String, TargetSeries>,
}

impl TargetSet {
    /// Parse long-format CSV with the header `series,period,value` and an
    /// optional fourth column `weight` (per-series weight; the last value
    /// given for a series wins). Blank lines and lines starting with `#`
    /// are ignored. Fields must not contain commas.
    pub fn from_csv(text: &str) -> Result<Self, String> {
        let mut lines = text
            .lines()
            .enumerate()
            .filter(|(_, l)| !l.trim().is_empty() && !l.starts_with('#'));
        let (_, header) = lines.next().ok_or("empty CSV")?;
        let header: Vec<&str> = header.split(',').map(str::trim).collect();
        if header.len() < 3
            || header[..3] != ["series", "period", "value"]
            || header.get(3).is_some_and(|h| *h != "weight")
        {
            return Err("header must be series,period,value[,weight]".into());
        }
        let mut set = TargetSet::default();
        for (number, line) in lines {
            let fields: Vec<&str> = line.split(',').map(str::trim).collect();
            if fields.len() != header.len() {
                return Err(format!(
                    "line {}: expected {} fields",
                    number + 1,
                    header.len()
                ));
            }
            let period: u64 = fields[1]
                .parse()
                .map_err(|_| format!("line {}: bad period", number + 1))?;
            let value: f64 = fields[2]
                .parse()
                .map_err(|_| format!("line {}: bad value", number + 1))?;
            if !value.is_finite() {
                return Err(format!("line {}: value must be finite", number + 1));
            }
            let series = set
                .series
                .entry(fields[0].to_string())
                .or_insert_with(|| TargetSeries {
                    weight: 1.0,
                    ..Default::default()
                });
            if let Some(w) = fields.get(3) {
                series.weight = w
                    .parse()
                    .map_err(|_| format!("line {}: bad weight", number + 1))?;
            }
            if series.points.insert(period, value).is_some() {
                return Err(format!(
                    "line {}: duplicate period for {}",
                    number + 1,
                    fields[0]
                ));
            }
        }
        set.validate().map_err(str::to_string)?;
        Ok(set)
    }

    /// Write the set as long-format CSV.
    pub fn to_csv(&self) -> String {
        let mut out = String::from("series,period,value,weight\n");
        for (name, s) in &self.series {
            for (period, value) in &s.points {
                out.push_str(&format!("{name},{period},{value},{}\n", s.weight));
            }
        }
        out
    }

    pub fn validate(&self) -> Result<(), &'static str> {
        for s in self.series.values() {
            if !s.weight.is_finite() || s.weight < 0.0 {
                return Err("series weights must be finite and nonnegative");
            }
            if s.points.values().any(|v| !v.is_finite()) {
                return Err("target values must be finite");
            }
        }
        if !self
            .series
            .values()
            .any(|s| s.weight > 0.0 && !s.points.is_empty())
        {
            return Err("at least one weighted series with points is required");
        }
        Ok(())
    }

    /// Build a target set from simulated series, for synthetic recovery
    /// tests and for re-scoring.
    pub fn from_simulated(
        simulated: &Simulated,
        normalization: impl Fn(&str) -> Normalization,
    ) -> Self {
        let series = simulated
            .iter()
            .map(|(name, points)| {
                (
                    name.clone(),
                    TargetSeries {
                        normalization: normalization(name),
                        weight: 1.0,
                        points: points.clone(),
                    },
                )
            })
            .collect();
        Self { series }
    }

    /// Score `simulated` against the targets. Only periods present in both
    /// are compared; a weighted series with no overlap is an error, as is a
    /// non-finite simulated value.
    pub fn loss(&self, simulated: &Simulated) -> Result<LossReport, String> {
        let mut series = BTreeMap::new();
        let (mut total, mut weights) = (0.0, 0.0);
        for (name, target) in &self.series {
            if target.weight == 0.0 {
                continue;
            }
            let sim = simulated
                .get(name)
                .ok_or_else(|| format!("no simulated series {name}"))?;
            let pairs: Vec<(f64, f64)> = target
                .points
                .iter()
                .filter_map(|(p, &o)| sim.get(p).map(|&s| (s, o)))
                .collect();
            if pairs.is_empty() {
                return Err(format!("series {name} has no overlapping periods"));
            }
            if pairs.iter().any(|(s, _)| !s.is_finite()) {
                return Err(format!("series {name} has non-finite simulated values"));
            }
            let (mut s, mut o): (Vec<f64>, Vec<f64>) = pairs.into_iter().unzip();
            if target.normalization == Normalization::Mean {
                for v in [&mut s, &mut o] {
                    let mean = v.iter().sum::<f64>() / v.len() as f64;
                    if mean != 0.0 {
                        v.iter_mut().for_each(|x| *x /= mean);
                    }
                }
            }
            let rmse = abmseed_core::error_metrics(&s, &o)
                .map_err(str::to_string)?
                .rmse;
            let scale = o.iter().map(|x| x.abs()).sum::<f64>() / o.len() as f64;
            let value = if scale > 0.0 { rmse / scale } else { rmse };
            total += target.weight * value;
            weights += target.weight;
            series.insert(name.clone(), value);
        }
        Ok(LossReport {
            total: total / weights,
            series,
        })
    }
}
