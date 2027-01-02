//! Descriptive distribution, inequality and poverty measures.
//!
//! Values are nonnegative individual observations with equal weight, at most
//! `1e100`. Every function returns `Err` for invalid input and `Ok(None)` when
//! the measure is undefined, infinite, or too small for an `f64`. Inputs are
//! read as the decimals they print as, and intermediates carry about 32 digits.
use crate::wide::{Wide, split_position};
use std::collections::BTreeMap;

type Measure = Result<Option<f64>, &'static str>;

/// One point of a Lorenz curve: population share, then cumulative outcome.
pub type CurvePoint = (Option<f64>, Option<f64>);

/// One group's part of a [`TheilDecomposition`].
#[derive(Clone, Debug, PartialEq)]
pub struct TheilGroup {
    pub group: String,
    pub count: usize,
    /// Share of the overall total held by this group.
    pub share: Option<f64>,
    pub mean: Option<f64>,
    /// Theil T inside the group; `None` when the group total is zero.
    pub theil: Option<f64>,
    /// Contribution to the within-group component.
    pub within: Option<f64>,
}

/// Theil T split into within-group and between-group components.
#[derive(Clone, Debug, PartialEq)]
pub struct TheilDecomposition {
    pub total: Option<f64>,
    pub within: Option<f64>,
    pub between: Option<f64>,
    /// Groups in label order.
    pub groups: Vec<TheilGroup>,
}

/// Sorted observations with their sum.
struct Sample {
    values: Vec<Wide>,
    total: Wide,
}

impl Sample {
    fn new(values: &[f64]) -> Result<Self, &'static str> {
        if values.is_empty() {
            return Err("expected at least one value");
        }
        if values.iter().any(|v| !(0.0..=1e100).contains(v)) {
            return Err("values must be finite, nonnegative and at most 1e100");
        }
        // Sorting makes every result independent of the input order.
        let mut sorted = values.to_vec();
        sorted.sort_by(f64::total_cmp);
        Ok(Self::sorted(
            sorted.into_iter().map(Wide::decimal).collect(),
        ))
    }

    fn sorted(values: Vec<Wide>) -> Self {
        let total = values.iter().copied().sum();
        Self { values, total }
    }

    fn size(&self) -> Wide {
        Wide::count(self.values.len())
    }

    fn mean(&self) -> Wide {
        self.total / self.size()
    }

    fn has_zero(&self) -> bool {
        self.values[0].is_zero()
    }

    /// Average of `term(value)`.
    fn average(&self, term: impl Fn(Wide) -> Wide) -> Wide {
        self.values.iter().map(|&x| term(x)).sum::<Wide>() / self.size()
    }

    fn variance(&self, ddof: usize) -> Wide {
        let mean = self.mean();
        let squares: Wide = self
            .values
            .iter()
            .map(|&x| {
                let deviation = x.minus(mean);
                deviation * deviation
            })
            .sum();
        squares / Wide::count(self.values.len() - ddof)
    }

    fn quantile(&self, probability: f64) -> Wide {
        let last = self.values.len() - 1;
        let (index, fraction) = split_position(probability, last);
        if index >= last {
            return self.values[last];
        }
        let low = self.values[index];
        low + fraction * (self.values[index + 1] - low)
    }

    /// Share of the total held by the poorest or richest `fraction`.
    fn share(&self, fraction: f64, richest: bool) -> Option<Wide> {
        if self.total.is_zero() {
            return None;
        }
        let size = self.values.len();
        let (count, rest) = split_position(fraction, size);
        let at = |i: usize| self.values[if richest { size - 1 - i } else { i }];
        let mut amount: Wide = (0..count).map(at).sum();
        if count < size {
            amount = amount + rest * at(count);
        }
        Some(amount / self.total)
    }

    /// Half the relative mean deviation times two.
    fn relative_deviation(&self) -> Option<Wide> {
        let mean = self.mean();
        (!mean.is_zero()).then(|| self.average(|x| x.minus(mean).abs()) / mean)
    }

    fn theil(&self) -> Option<Wide> {
        let mean = self.mean();
        // Subtracting x - mean, which averages to zero, makes each term
        // nonnegative, so nearly equal values do not cancel.
        (!mean.is_zero()).then(|| {
            self.average(|x| {
                if x.is_zero() {
                    mean
                } else {
                    x * x.ln_ratio(mean) - x.minus(mean)
                }
            }) / mean
        })
    }

    /// Average of `exp(power * ln(x / mean)) - 1`, for positive values.
    fn relative_moment(&self, power: Wide) -> Wide {
        let mean = self.mean();
        self.average(|x| {
            if x.is_zero() {
                // 0^power for a positive power, with the same linear term.
                return power - Wide::ONE;
            }
            (power * x.ln_ratio(mean)).exp_m1() - power * (x.minus(mean) / mean)
        })
    }

    fn mean_log_deviation(&self) -> Option<Wide> {
        let mean = self.mean();
        (!mean.is_zero() && !self.has_zero())
            .then(|| self.average(|x| x.minus(mean) / mean - x.ln_ratio(mean)))
    }

    fn poverty(&self, line: f64, power: Wide) -> Result<Wide, &'static str> {
        let line = poverty_line(line)?;
        Ok(self.average(|x| {
            if x < line {
                ((line - x) / line).pow(power)
            } else {
                Wide::ZERO
            }
        }))
    }
}

fn out(value: Option<Wide>) -> Measure {
    Ok(value.and_then(Wide::to_f64))
}

fn probability(value: f64) -> Result<f64, &'static str> {
    if (0.0..=1.0).contains(&value) {
        Ok(value)
    } else {
        Err("probability must be in [0, 1]")
    }
}

fn interval(lower: f64, upper: f64) -> Result<(), &'static str> {
    if probability(lower)? < probability(upper)? {
        Ok(())
    } else {
        Err("lower probability must be less than upper")
    }
}

fn poverty_line(line: f64) -> Result<Wide, &'static str> {
    if line > 0.0 && line <= 1e100 {
        Ok(Wide::decimal(line))
    } else {
        Err("poverty line must be positive and at most 1e100")
    }
}

/// Sum of observations.
pub fn total(values: &[f64]) -> Measure {
    out(Some(Sample::new(values)?.total))
}

/// Arithmetic mean.
pub fn mean(values: &[f64]) -> Measure {
    out(Some(Sample::new(values)?.mean()))
}

/// Linearly interpolated median.
pub fn median(values: &[f64]) -> Measure {
    quantile(values, 0.5)
}

/// Quantile with linear interpolation at rank `(n - 1) * probability`.
pub fn quantile(values: &[f64], p: f64) -> Measure {
    let sample = Sample::new(values)?;
    out(Some(sample.quantile(probability(p)?)))
}

fn checked_variance(values: &[f64], ddof: usize) -> Result<Option<Wide>, &'static str> {
    let sample = Sample::new(values)?;
    if ddof > 1 {
        return Err("ddof must be 0 or 1");
    }
    Ok((values.len() > ddof).then(|| sample.variance(ddof)))
}

/// Population (`ddof = 0`) or sample (`ddof = 1`) variance.
pub fn variance(values: &[f64], ddof: usize) -> Measure {
    out(checked_variance(values, ddof)?)
}

/// Population (`ddof = 0`) or sample (`ddof = 1`) standard deviation.
pub fn standard_deviation(values: &[f64], ddof: usize) -> Measure {
    out(checked_variance(values, ddof)?.map(Wide::sqrt))
}

/// Population standard deviation divided by the mean.
pub fn coefficient_of_variation(values: &[f64]) -> Measure {
    let sample = Sample::new(values)?;
    let mean = sample.mean();
    out((!mean.is_zero()).then(|| sample.variance(0).sqrt() / mean))
}

/// Fraction of observations equal to zero.
pub fn zero_fraction(values: &[f64]) -> Measure {
    let sample = Sample::new(values)?;
    out(Some(sample.average(|x| {
        if x.is_zero() { Wide::ONE } else { Wide::ZERO }
    })))
}

fn curve(sample: &Sample, denominator: Wide) -> Vec<CurvePoint> {
    let mut cumulative = Wide::ZERO;
    let points = sample.values.iter().enumerate().map(|(i, &value)| {
        cumulative = cumulative + value;
        (
            (Wide::count(i + 1) / sample.size()).to_f64(),
            (cumulative / denominator).to_f64(),
        )
    });
    std::iter::once((Some(0.0), Some(0.0)))
        .chain(points)
        .collect()
}

/// Cumulative population and outcome shares, starting at `(0, 0)`.
pub fn lorenz_curve(values: &[f64]) -> Result<Option<Vec<CurvePoint>>, &'static str> {
    let sample = Sample::new(values)?;
    Ok((!sample.total.is_zero()).then(|| curve(&sample, sample.total)))
}

/// Cumulative population share and outcome per person, starting at `(0, 0)`.
pub fn generalized_lorenz_curve(values: &[f64]) -> Result<Vec<CurvePoint>, &'static str> {
    let sample = Sample::new(values)?;
    Ok(curve(&sample, sample.size()))
}

/// Finite-population Gini coefficient, without small-sample correction.
pub fn gini(values: &[f64]) -> Measure {
    let sample = Sample::new(values)?;
    if sample.total.is_zero() {
        return Ok(None);
    }
    // Pairing the i-th poorest with the i-th richest keeps every term nonnegative.
    let size = values.len();
    let spread: Wide = (0..size / 2)
        .map(|i| Wide::count(size - 1 - 2 * i) * (sample.values[size - 1 - i] - sample.values[i]))
        .sum();
    out(Some(spread / (sample.size() * sample.total)))
}

/// Hoover index: half the relative mean deviation.
pub fn hoover(values: &[f64]) -> Measure {
    out(Sample::new(values)?.relative_deviation().map(Wide::half))
}

/// Mean absolute deviation from the mean, divided by the mean.
pub fn relative_mean_deviation(values: &[f64]) -> Measure {
    out(Sample::new(values)?.relative_deviation())
}

/// Theil T index.
pub fn theil_t(values: &[f64]) -> Measure {
    out(Sample::new(values)?.theil())
}

/// Mean log deviation; infinite, so `None`, when any value is zero.
pub fn mean_log_deviation(values: &[f64]) -> Measure {
    out(Sample::new(values)?.mean_log_deviation())
}

/// Generalized entropy index of order `alpha` in `[-5, 5]`.
pub fn generalized_entropy(values: &[f64], alpha: f64) -> Measure {
    let sample = Sample::new(values)?;
    if !(-5.0..=5.0).contains(&alpha) {
        return Err("alpha must be in [-5, 5]");
    }
    if sample.total.is_zero() || (alpha < 0.0 && sample.has_zero()) {
        return Ok(None);
    }
    if alpha == 1.0 {
        return out(sample.theil());
    }
    if alpha == 0.0 {
        return out(sample.mean_log_deviation());
    }
    let order = Wide::decimal(alpha);
    let excess = order - Wide::ONE;
    let moment = if alpha > 0.5 {
        // mean(r^a) - 1 = mean(r * (r^(a - 1) - 1)), which stays accurate near one.
        let mean = sample.mean();
        sample.average(|x| {
            let linear = excess * (x.minus(mean) / mean);
            if x.is_zero() {
                -linear
            } else {
                (x / mean) * (excess * x.ln_ratio(mean)).exp_m1() - linear
            }
        })
    } else {
        sample.relative_moment(order)
    };
    out(Some(moment / (order * excess)))
}

/// Atkinson index with inequality aversion `epsilon` in `[0, 10]`.
pub fn atkinson(values: &[f64], epsilon: f64) -> Measure {
    let sample = Sample::new(values)?;
    if !(0.0..=10.0).contains(&epsilon) {
        return Err("epsilon must be in [0, 10]");
    }
    if sample.total.is_zero() {
        return Ok(None);
    }
    if epsilon == 0.0 {
        return Ok(Some(0.0));
    }
    if epsilon >= 1.0 && sample.has_zero() {
        return Ok(Some(1.0));
    }
    let log_equivalent = if epsilon == 1.0 {
        sample.mean_log_deviation().map_or(Wide::ZERO, |x| -x)
    } else {
        let power = Wide::ONE - Wide::decimal(epsilon);
        let moment = sample.relative_moment(power);
        if moment < Wide::exact(-0.5) {
            // Mostly cancelled: average the powers themselves instead.
            let mean = sample.mean();
            let powers = sample.average(|x| {
                if x.is_zero() {
                    Wide::ZERO
                } else {
                    (power * x.ln_ratio(mean)).exp()
                }
            });
            powers.ln() / power
        } else {
            moment.ln_1p() / power
        }
    };
    let index = -log_equivalent.exp_m1();
    out(Some(index.max(Wide::ZERO).min(Wide::ONE)))
}

/// Share of the total held by the poorest `fraction` of the population.
pub fn bottom_share(values: &[f64], fraction: f64) -> Measure {
    let sample = Sample::new(values)?;
    out(sample.share(probability(fraction)?, false))
}

/// Share of the total held by the richest `fraction` of the population.
pub fn top_share(values: &[f64], fraction: f64) -> Measure {
    let sample = Sample::new(values)?;
    out(sample.share(probability(fraction)?, true))
}

/// Top 10% share divided by bottom 40% share.
pub fn palma_ratio(values: &[f64]) -> Measure {
    let sample = Sample::new(values)?;
    let shares = sample.share(0.1, true).zip(sample.share(0.4, false));
    out(shares
        .filter(|(_, bottom)| !bottom.is_zero())
        .map(|(top, bottom)| top / bottom))
}

/// Upper quantile divided by lower quantile.
pub fn percentile_ratio(values: &[f64], lower: f64, upper: f64) -> Measure {
    let sample = Sample::new(values)?;
    interval(lower, upper)?;
    let low = sample.quantile(lower);
    out((!low.is_zero()).then(|| sample.quantile(upper) / low))
}

/// Maximum minus minimum.
pub fn income_range(values: &[f64]) -> Measure {
    let sample = Sample::new(values)?;
    out(Some(sample.values[values.len() - 1] - sample.values[0]))
}

/// Upper quantile minus lower quantile.
pub fn interquantile_range(values: &[f64], lower: f64, upper: f64) -> Measure {
    let sample = Sample::new(values)?;
    interval(lower, upper)?;
    out(Some(sample.quantile(upper).minus(sample.quantile(lower))))
}

/// Number of observations strictly below a positive poverty line.
pub fn poverty_count(values: &[f64], line: f64) -> Result<usize, &'static str> {
    let sample = Sample::new(values)?;
    let line = poverty_line(line)?;
    Ok(sample.values.iter().filter(|&&x| x < line).count())
}

/// Foster-Greer-Thorbecke index of order `alpha` in `[0, 10]`.
///
/// Order 0 is the headcount ratio, 1 the poverty gap and 2 its square.
pub fn fgt_index(values: &[f64], line: f64, alpha: f64) -> Measure {
    let sample = Sample::new(values)?;
    if !(0.0..=10.0).contains(&alpha) {
        return Err("alpha must be in [0, 10]");
    }
    out(Some(sample.poverty(line, Wide::decimal(alpha))?))
}

/// Mean log shortfall below the line; `None` when any value is zero.
pub fn watts_poverty(values: &[f64], line: f64) -> Measure {
    let sample = Sample::new(values)?;
    let line = poverty_line(line)?;
    out((!sample.has_zero()).then(|| {
        sample.average(|x| {
            if x < line {
                line.ln_ratio(x)
            } else {
                Wide::ZERO
            }
        })
    }))
}

/// Split Theil T by group; `groups` holds one label per value.
///
/// Returns `None` when every value is zero.
pub fn theil_decomposition<S: AsRef<str>>(
    values: &[f64],
    groups: &[S],
) -> Result<Option<TheilDecomposition>, &'static str> {
    let sample = Sample::new(values)?;
    if groups.len() != values.len() || groups.iter().any(|g| g.as_ref().is_empty()) {
        return Err("one nonempty group label per value is required");
    }
    if sample.total.is_zero() {
        return Ok(None);
    }
    let mean = sample.mean();
    let mut members: BTreeMap<&str, Vec<f64>> = BTreeMap::new();
    for (group, &value) in groups.iter().zip(values) {
        members.entry(group.as_ref()).or_default().push(value);
    }
    let (mut within, mut between) = (Wide::ZERO, Wide::ZERO);
    let mut rows = Vec::with_capacity(members.len());
    for (label, subset) in members {
        let subset = Sample::new(&subset)?;
        let share = subset.total / sample.total;
        let group_mean = subset.mean();
        let theil = subset.theil();
        let contribution = theil.map_or(Wide::ZERO, |value| share * value);
        within = within + contribution;
        // As in `theil`, the subtracted terms add up to zero over the groups.
        let weight = subset.size() / sample.total;
        between = between
            + weight
                * if share.is_zero() {
                    mean
                } else {
                    group_mean * group_mean.ln_ratio(mean) - group_mean.minus(mean)
                };
        rows.push(TheilGroup {
            group: label.to_owned(),
            count: subset.values.len(),
            share: share.to_f64(),
            mean: group_mean.to_f64(),
            theil: theil.and_then(Wide::to_f64),
            within: contribution.to_f64(),
        });
    }
    Ok(Some(TheilDecomposition {
        total: sample.theil().and_then(Wide::to_f64),
        within: within.to_f64(),
        between: between.to_f64(),
        groups: rows,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn textbook_values() {
        let values = [3.0, 0.0, 2.0, 1.0];
        assert_eq!(gini(&values), Ok(Some(5.0 / 12.0)));
        assert_eq!(hoover(&values), Ok(Some(1.0 / 3.0)));
        assert_eq!(quantile(&values, 0.25), Ok(Some(0.75)));
        assert_eq!(bottom_share(&values, 0.4), Ok(Some(0.1)));
        assert_eq!(palma_ratio(&values), Ok(Some(2.0)));
        assert_eq!(fgt_index(&values, 2.0, 1.0), Ok(Some(0.375)));
        assert_eq!(atkinson(&[1.0, 4.0], 1.0), Ok(Some(0.2)));
        assert_eq!(mean_log_deviation(&values), Ok(None));
    }

    #[test]
    fn nearly_equal_values_do_not_cancel() {
        // For values 1 - d and 1 + d, Theil T is d^2 / 2 to leading order.
        let (low, high) = (1e16, 1e16 + 2.0);
        let expected = 0.5e-32;
        for index in [
            theil_t(&[low, high]),
            mean_log_deviation(&[low, high]),
            generalized_entropy(&[low, high], 3.0),
            generalized_entropy(&[low, high], -2.0),
            atkinson(&[low, high], 1.0),
        ] {
            let value = index.unwrap().unwrap();
            assert!((value / expected - 1.0).abs() < 1e-12, "{value:e}");
        }
        for equal in [0.1, 1.0 / 3.0, 7e99] {
            let values = [equal; 7];
            assert_eq!(theil_t(&values), Ok(Some(0.0)));
            assert_eq!(gini(&values), Ok(Some(0.0)));
            assert_eq!(standard_deviation(&values, 1), Ok(Some(0.0)));
            assert_eq!(atkinson(&values, 2.5), Ok(Some(0.0)));
        }
    }

    #[test]
    fn rejects_invalid_input() {
        assert!(mean(&[]).is_err());
        for bad in [-1.0, f64::NAN, f64::INFINITY, 1e101] {
            assert!(mean(&[bad]).is_err());
        }
        assert!(quantile(&[1.0], f64::NAN).is_err());
        assert!(variance(&[1.0], 2).is_err());
        assert!(percentile_ratio(&[1.0], 0.9, 0.1).is_err());
        assert!(poverty_count(&[1.0], 0.0).is_err());
        assert!(theil_decomposition(&[1.0, 2.0], &["a"]).is_err());
        assert!(theil_decomposition(&[1.0], &[""]).is_err());
    }

    #[test]
    fn decomposition_adds_up() {
        let split = theil_decomposition(&[0.0, 0.0, 1.0, 2.0], &["a", "a", "b", "b"])
            .unwrap()
            .unwrap();
        assert_eq!(split.groups[0].theil, None);
        assert_eq!(split.groups[0].within, Some(0.0));
        let parts = split.within.unwrap() + split.between.unwrap();
        assert!((split.total.unwrap() - parts).abs() < 1e-15);
    }
}
