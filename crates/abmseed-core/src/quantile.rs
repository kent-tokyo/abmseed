/// Compute linearly interpolated sample quantiles (rank `p * (n - 1)`).
/// Values must be nonempty and finite; probabilities must be finite and in [0, 1].
/// The output follows probability order, including duplicates.
pub fn quantiles(values: &[f64], probabilities: &[f64]) -> Result<Vec<f64>, &'static str> {
    if values.is_empty()
        || values.len() > u32::MAX as usize
        || values.iter().any(|x| !x.is_finite())
    {
        return Err("values must be nonempty, finite, and fit in u32");
    }
    if probabilities
        .iter()
        .any(|p| !p.is_finite() || !(0.0..=1.0).contains(p))
    {
        return Err("probabilities must be finite and between zero and one");
    }
    let mut sorted = values.to_vec();
    sorted.sort_unstable_by(f64::total_cmp);
    Ok(probabilities
        .iter()
        .map(|&p| {
            let rank = p * (sorted.len() - 1) as f64;
            let lower = rank.floor() as usize;
            let upper = rank.ceil() as usize;
            let fraction = rank - lower as f64;
            let a = sorted[lower];
            let b = sorted[upper];
            if a.is_sign_negative() != b.is_sign_negative() {
                a * (1.0 - fraction) + b * fraction
            } else {
                a + (b - a) * fraction
            }
        })
        .collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn interpolation_order_and_extremes() {
        assert_eq!(
            quantiles(&[9.0, 1.0, 5.0, 3.0], &[1.0, 0.5, 0.25, 0.0, 0.5]).unwrap(),
            [9.0, 4.0, 2.5, 1.0, 4.0]
        );
        assert_eq!(quantiles(&[f64::MAX, -f64::MAX], &[0.5]).unwrap(), [0.0]);
        assert_eq!(quantiles(&[3.0], &[0.0, 1.0]).unwrap(), [3.0, 3.0]);
        assert!(quantiles(&[1.0], &[]).unwrap().is_empty());
    }
    #[test]
    fn rejects_invalid_values_and_probabilities() {
        assert!(quantiles(&[], &[0.5]).is_err());
        assert!(quantiles(&[f64::NAN], &[0.5]).is_err());
        assert!(quantiles(&[1.0], &[1.1]).is_err());
        assert!(quantiles(&[1.0], &[f64::NAN]).is_err());
    }
}
