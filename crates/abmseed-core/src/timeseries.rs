//! Descriptive helpers for regularly sampled numeric observations.
//!
//! Inputs are nonempty and finite, with magnitude at most `1e100`; anything
//! else is an `Err`. An output is `None` where it is undefined, overflows an
//! `f64`, or is nonzero but too small for one. Aligned outputs have one entry
//! per observation. Inputs are read as the decimals they print as, and
//! intermediates carry about 32 digits.
use crate::wide::{SignedSum, Wide, split_position};

/// One aligned output per observation.
pub type Aligned = Vec<Option<f64>>;

type Series = Result<Aligned, &'static str>;
type Measure = Result<Option<f64>, &'static str>;

/// Least-squares line over the sample indices `0, 1, ...`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct LinearTrend {
    pub intercept: Option<f64>,
    pub slope: Option<f64>,
}

fn read(values: &[f64]) -> Result<Vec<Wide>, &'static str> {
    if values.is_empty() {
        return Err("expected at least one value");
    }
    if values.iter().any(|v| !(-1e100..=1e100).contains(v)) {
        return Err("values must be finite with magnitude at most 1e100");
    }
    Ok(values.iter().copied().map(Wide::decimal).collect())
}

fn out(values: impl IntoIterator<Item = Wide>) -> Aligned {
    values.into_iter().map(Wide::to_f64).collect()
}

fn mean(data: &[Wide]) -> Wide {
    SignedSum::of(data.iter().copied()) / Wide::count(data.len())
}

fn deviations(data: &[Wide]) -> Vec<Wide> {
    let mean = mean(data);
    data.iter().map(|&x| x.minus(mean)).collect()
}

fn squares(deviations: &[Wide]) -> Wide {
    deviations.iter().map(|&x| x * x).sum()
}

fn variance_of(data: &[Wide], ddof: usize) -> Option<Wide> {
    (data.len() > ddof).then(|| squares(&deviations(data)) / Wide::count(data.len() - ddof))
}

fn check_ddof(ddof: usize) -> Result<(), &'static str> {
    if ddof > 1 {
        return Err("ddof must be 0 or 1");
    }
    Ok(())
}

/// Apply `change(previous, current)` to observations `periods` apart.
fn changes(values: &[f64], periods: usize, change: impl Fn(Wide, Wide) -> Option<Wide>) -> Series {
    let data = read(values)?;
    if !(1..=data.len()).contains(&periods) {
        return Err("invalid lag");
    }
    let pairs = data.iter().zip(&data[periods..]);
    let mut result = vec![None; periods];
    result.extend(pairs.map(|(&old, &new)| change(old, new).and_then(Wide::to_f64)));
    Ok(result)
}

/// Difference from the observation `periods` earlier.
pub fn difference(values: &[f64], periods: usize) -> Series {
    changes(values, periods, |old, new| Some(new.minus(old)))
}

/// First differences repeated `order` times, for orders 1 to 10.
pub fn nth_difference(values: &[f64], order: usize) -> Series {
    let data = read(values)?;
    if !(1..=10).contains(&order) {
        return Err("order must be between 1 and 10");
    }
    // Signed binomial coefficients, newest observation first.
    let mut weights = vec![1.0];
    for j in 0..order {
        weights.push(-weights[j] * (order - j) as f64 / (j + 1) as f64);
    }
    let mut result = vec![None; order.min(data.len())];
    result.extend(data.windows(order + 1).map(|window| {
        let terms = window.iter().rev().zip(&weights);
        SignedSum::of(terms.map(|(&x, &weight)| x * Wide::exact(weight))).to_f64()
    }));
    Ok(result)
}

/// 100 times the difference divided by the earlier value.
pub fn percent_change(values: &[f64], periods: usize) -> Series {
    changes(values, periods, |old, new| {
        (!old.is_zero()).then(|| Wide::exact(100.0) * new.minus(old) / old)
    })
}

/// Natural logarithm of each value over an earlier one, where both are positive.
pub fn log_returns(values: &[f64], periods: usize) -> Series {
    changes(values, periods, |old, new| {
        (old.is_positive() && new.is_positive()).then(|| new.ln_ratio(old))
    })
}

/// Running sum.
pub fn cumulative_sum(values: &[f64]) -> Series {
    let mut total = SignedSum::EMPTY;
    Ok(out(read(values)?.into_iter().map(|x| {
        total.add(x);
        total.value()
    })))
}

/// Running product.
pub fn cumulative_product(values: &[f64]) -> Series {
    let mut total = Wide::ONE;
    Ok(out(read(values)?.into_iter().map(|x| {
        total = total * x;
        total
    })))
}

/// Running mean.
pub fn expanding_mean(values: &[f64]) -> Series {
    let mut total = SignedSum::EMPTY;
    Ok(out(read(values)?.into_iter().enumerate().map(|(i, x)| {
        total.add(x);
        total.value() / Wide::count(i + 1)
    })))
}

/// `measure` of each complete window, aligned with its last observation.
fn rolling(values: &[f64], window: usize, measure: impl Fn(&[Wide]) -> Option<Wide>) -> Series {
    let data = read(values)?;
    if !(1..=data.len()).contains(&window) {
        return Err("invalid window");
    }
    let mut result = vec![None; window - 1];
    result.extend(
        data.windows(window)
            .map(|row| measure(row).and_then(Wide::to_f64)),
    );
    Ok(result)
}

/// Sum of each complete window.
pub fn rolling_sum(values: &[f64], window: usize) -> Series {
    rolling(values, window, |row| {
        Some(SignedSum::of(row.iter().copied()))
    })
}

/// Mean of each complete window.
pub fn rolling_mean(values: &[f64], window: usize) -> Series {
    rolling(values, window, |row| Some(mean(row)))
}

/// Population (`ddof = 0`) or sample (`ddof = 1`) variance of each window.
pub fn rolling_variance(values: &[f64], window: usize, ddof: usize) -> Series {
    check_ddof(ddof)?;
    rolling(values, window, |row| variance_of(row, ddof))
}

/// Population (`ddof = 0`) or sample (`ddof = 1`) deviation of each window.
pub fn rolling_std(values: &[f64], window: usize, ddof: usize) -> Series {
    check_ddof(ddof)?;
    rolling(values, window, |row| variance_of(row, ddof).map(Wide::sqrt))
}

/// Minimum of each complete window.
pub fn rolling_min(values: &[f64], window: usize) -> Series {
    rolling(values, window, |row| row.iter().copied().reduce(Wide::min))
}

/// Maximum of each complete window.
pub fn rolling_max(values: &[f64], window: usize) -> Series {
    rolling(values, window, |row| row.iter().copied().reduce(Wide::max))
}

/// Linearly interpolated median of each complete window.
pub fn rolling_median(values: &[f64], window: usize) -> Series {
    rolling_quantile(values, window, 0.5)
}

/// Quantile of each window, interpolated at rank `(window - 1) * probability`.
pub fn rolling_quantile(values: &[f64], window: usize, probability: f64) -> Series {
    if !(0.0..=1.0).contains(&probability) {
        return Err("probability must be in [0, 1]");
    }
    let (index, fraction) = split_position(probability, window.saturating_sub(1));
    rolling(values, window, |row| {
        let mut sorted = row.to_vec();
        sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let low = sorted[index];
        Some(match sorted.get(index + 1) {
            Some(&high) => SignedSum::of([low, fraction * (high - low)]),
            None => low,
        })
    })
}

/// `alpha * current + (1 - alpha) * previous`, starting at the first value.
pub fn exponential_moving_average(values: &[f64], alpha: f64) -> Series {
    let data = read(values)?;
    if !(alpha > 0.0 && alpha <= 1.0) {
        return Err("alpha must be in (0, 1]");
    }
    let weight = Wide::decimal(alpha);
    let mut average = data[0];
    Ok(out(data.iter().enumerate().map(|(i, &x)| {
        if i > 0 {
            average = SignedSum::of([weight * x, (Wide::ONE - weight) * average]);
        }
        average
    })))
}

fn lagged(deviations: &[Wide], lag: usize, adjusted: bool) -> Wide {
    let size = deviations.len();
    let products = deviations.iter().zip(&deviations[lag..]);
    SignedSum::of(products.map(|(&a, &b)| a * b))
        / Wide::count(if adjusted { size - lag } else { size })
}

fn lag_input(values: &[f64], lag: usize) -> Result<Vec<Wide>, &'static str> {
    let data = read(values)?;
    if lag >= data.len() {
        return Err("invalid lag");
    }
    Ok(deviations(&data))
}

/// Covariance with the series `lag` steps later, about the full-series mean.
///
/// Divides by `n`, or by `n - lag` when `adjusted`.
pub fn autocovariance(values: &[f64], lag: usize, adjusted: bool) -> Measure {
    Ok(lagged(&lag_input(values, lag)?, lag, adjusted).to_f64())
}

/// Autocovariance over the variance; `None` for a constant series.
pub fn autocorrelation(values: &[f64], lag: usize, adjusted: bool) -> Measure {
    let data = lag_input(values, lag)?;
    let variance = lagged(&data, 0, adjusted);
    if variance.is_zero() {
        return Ok(None);
    }
    Ok((lagged(&data, lag, adjusted) / variance).to_f64())
}

/// Pearson correlation of `left[t]` and `right[t + lag]` over their overlap.
pub fn cross_correlation(left: &[f64], right: &[f64], lag: usize) -> Measure {
    let (x, y) = (read(left)?, read(right)?);
    if x.len() != y.len() {
        return Err("series lengths must match");
    }
    if lag >= x.len() {
        return Err("invalid lag");
    }
    let (x, y) = (deviations(&x[..x.len() - lag]), deviations(&y[lag..]));
    let scale = (squares(&x) * squares(&y)).sqrt();
    if scale.is_zero() {
        return Ok(None);
    }
    let value = SignedSum::of(x.iter().zip(&y).map(|(&a, &b)| a * b)) / scale;
    Ok(value.max(-Wide::ONE).min(Wide::ONE).to_f64())
}

/// Values standardized by the full-series mean and standard deviation.
///
/// Every entry is `None` for a constant series.
pub fn zscore(values: &[f64], ddof: usize) -> Series {
    let data = read(values)?;
    check_ddof(ddof)?;
    match variance_of(&data, ddof).filter(|v| !v.is_zero()) {
        None => Ok(vec![None; data.len()]),
        Some(variance) => {
            let scale = variance.sqrt();
            Ok(out(deviations(&data).into_iter().map(|x| x / scale)))
        }
    }
}

/// Values rescaled to `[0, 1]`; every entry is `None` for a constant series.
pub fn minmax_scale(values: &[f64]) -> Series {
    let data = read(values)?;
    let low = data.iter().copied().fold(data[0], Wide::min);
    let high = data.iter().copied().fold(data[0], Wide::max);
    if low == high {
        return Ok(vec![None; data.len()]);
    }
    let range = high - low;
    Ok(out(data.into_iter().map(|x| (x - low) / range)))
}

/// Intercept and slope.
fn trend(data: &[Wide]) -> Result<(Wide, Wide), &'static str> {
    if data.len() < 2 {
        return Err("at least two values are required");
    }
    let center = Wide::count(data.len() - 1).half();
    let offset = |i: usize| Wide::count(i) - center;
    let products = deviations(data).into_iter().enumerate();
    let products = SignedSum::of(products.map(|(i, x)| offset(i) * x));
    let slope = products / (0..data.len()).map(|i| offset(i) * offset(i)).sum();
    Ok((SignedSum::of([mean(data), -(slope * center)]), slope))
}

/// Least-squares intercept and slope over the indices `0, 1, ...`.
pub fn linear_trend(values: &[f64]) -> Result<LinearTrend, &'static str> {
    let (intercept, slope) = trend(&read(values)?)?;
    Ok(LinearTrend {
        intercept: intercept.to_f64(),
        slope: slope.to_f64(),
    })
}

/// Residuals from the least-squares line.
pub fn detrend_linear(values: &[f64]) -> Series {
    let data = read(values)?;
    let (intercept, slope) = trend(&data)?;
    Ok(out(data.into_iter().enumerate().map(|(i, x)| {
        SignedSum::of([x, -intercept, -(slope * Wide::count(i))])
    })))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn textbook_values() {
        let squares = [1.0, 4.0, 9.0, 16.0];
        let some = |x| Some(x);
        assert_eq!(
            nth_difference(&squares, 2).unwrap(),
            [None, None, some(2.0), some(2.0)]
        );
        assert_eq!(nth_difference(&squares, 10).unwrap(), [None; 4]);
        assert_eq!(
            rolling_quantile(&[0.0, 2.0, 4.0, 6.0], 3, 0.25).unwrap(),
            [None, None, some(1.0), some(3.0)]
        );
        assert_eq!(
            percent_change(&[2.0, 3.0, 0.0, 1.0], 1).unwrap(),
            [None, some(50.0), some(-100.0), None]
        );
        assert_eq!(autocorrelation(&[1.0, 2.0, 3.0], 2, false), Ok(some(-0.5)));
        let trend = linear_trend(&[1.0, 3.0, 5.0]).unwrap();
        assert_eq!((trend.intercept, trend.slope), (some(1.0), some(2.0)));
    }

    #[test]
    fn decimal_inputs_cancel_exactly() {
        let zero = Some(0.0);
        assert_eq!(cumulative_sum(&[0.1, 0.2, -0.3]).unwrap()[2], zero);
        assert_eq!(nth_difference(&[0.1, 0.2, 0.3], 2).unwrap()[2], zero);
        assert_eq!(detrend_linear(&[0.1, 0.2, 0.3]).unwrap(), [zero; 3]);
        assert_eq!(difference(&[0.1, 0.3], 1).unwrap()[1], Some(0.2));
        let offset = [1e16, 1e16 + 2.0, 1e16 + 4.0];
        assert_eq!(rolling_variance(&offset, 3, 1).unwrap()[2], Some(4.0));
    }

    #[test]
    fn rejects_invalid_input() {
        assert!(cumulative_sum(&[]).is_err());
        assert!(cumulative_sum(&[f64::NAN]).is_err());
        assert!(difference(&[1.0], 0).is_err());
        assert!(rolling_sum(&[1.0], 2).is_err());
        assert!(rolling_quantile(&[1.0], 0, 0.5).is_err());
        assert!(rolling_quantile(&[1.0], 1, 1.5).is_err());
        assert!(exponential_moving_average(&[1.0], 0.0).is_err());
        assert!(autocovariance(&[1.0], 1, false).is_err());
        assert!(cross_correlation(&[1.0, 2.0], &[1.0], 0).is_err());
        assert!(linear_trend(&[1.0]).is_err());
    }
}
