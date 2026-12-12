/// Pearson correlation of matched finite observations.
/// Returns `None` for mismatched lengths, fewer than two pairs, non-finite
/// inputs, or a constant series. Scaling avoids overflow for large values.
pub fn pearson_correlation(left: &[f64], right: &[f64]) -> Option<f64> {
    if left.len() < 2 || left.len() != right.len() {
        return None;
    }
    let scales = |values: &[f64]| -> Option<(f64, f64)> {
        if values.iter().any(|value| !value.is_finite()) {
            return None;
        }
        if values.iter().all(|value| *value == values[0]) {
            return None;
        }
        let scale = values.iter().copied().map(f64::abs).fold(0.0, f64::max);
        if scale == 0.0 {
            return None;
        }
        let mean = values
            .iter()
            .map(|value| (value / scale) / values.len() as f64)
            .sum::<f64>();
        Some((scale, mean))
    };
    let (left_scale, left_mean) = scales(left)?;
    let (right_scale, right_mean) = scales(right)?;
    let n = left.len() as f64;
    let (mut covariance, mut left_variance, mut right_variance) = (0.0, 0.0, 0.0);
    for (&x, &y) in left.iter().zip(right) {
        let dx = x / left_scale - left_mean;
        let dy = y / right_scale - right_mean;
        covariance += dx * dy / n;
        left_variance += dx * dx / n;
        right_variance += dy * dy / n;
    }
    if left_variance == 0.0 || right_variance == 0.0 {
        return None;
    }
    let result = (covariance / left_variance.sqrt()) / right_variance.sqrt();
    result.is_finite().then(|| result.clamp(-1.0, 1.0))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn known_correlations_and_large_values() {
        let x = [1.0, 2.0, 3.0];
        assert!((pearson_correlation(&x, &[2.0, 4.0, 6.0]).unwrap() - 1.0).abs() < 1e-15);
        assert!((pearson_correlation(&x, &[6.0, 4.0, 2.0]).unwrap() + 1.0).abs() < 1e-15);
        assert!(pearson_correlation(&[-f64::MAX, 0.0, f64::MAX], &x).unwrap() > 0.999999999999);
    }
    #[test]
    fn rejects_undefined_or_invalid_series() {
        assert!(pearson_correlation(&[], &[]).is_none());
        assert!(pearson_correlation(&[1.0], &[1.0]).is_none());
        assert!(pearson_correlation(&[1.0, 2.0], &[1.0]).is_none());
        assert!(pearson_correlation(&[1.0, 1.0], &[1.0, 2.0]).is_none());
        assert!(
            pearson_correlation(
                &[0.1; 10],
                &[1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
            )
            .is_none()
        );
        assert!(pearson_correlation(&[1.0, f64::NAN], &[1.0, 2.0]).is_none());
    }
}
