/// Pearson correlation of matched finite observations.
/// Returns `None` for mismatched lengths, fewer than two pairs, non-finite
/// inputs, or a constant series. Scaling avoids overflow for large values.
pub fn pearson_correlation(left: &[f64], right: &[f64]) -> Option<f64> {
    if left.len() < 2 || left.len() != right.len() {
        return None;
    }
    let center = |values: &[f64]| -> Option<(f64, f64, f64)> {
        let (mut min, mut max) = (values[0], values[0]);
        for &value in values {
            if !value.is_finite() {
                return None;
            }
            min = min.min(value);
            max = max.max(value);
        }
        if min == max {
            return None;
        }
        // Shift before dividing so that a large common offset cannot
        // round distinct observations to the same normalized value.
        let origin = min.midpoint(max);
        let scale = (max - origin).max(origin - min);
        let mean = values.iter().map(|&v| (v - origin) / scale).sum::<f64>() / values.len() as f64;
        Some((origin, scale, mean))
    };
    let (left_origin, left_scale, left_mean) = center(left)?;
    let (right_origin, right_scale, right_mean) = center(right)?;
    let (mut covariance, mut left_variance, mut right_variance) = (0.0, 0.0, 0.0);
    for (&x, &y) in left.iter().zip(right) {
        let dx = (x - left_origin) / left_scale - left_mean;
        let dy = (y - right_origin) / right_scale - right_mean;
        covariance += dx * dy;
        left_variance += dx * dx;
        right_variance += dy * dy;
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
    fn preserves_small_differences_at_large_offsets() {
        let y = [0.0, 2.0, 4.0, 6.0];
        let x = y.map(|v| 1e16 + v);
        assert!((pearson_correlation(&x, &y).unwrap() - 1.0).abs() < 1e-15);
        assert!((pearson_correlation(&x, &x.map(|v| -v)).unwrap() + 1.0).abs() < 1e-15);
        let z = [1.0, -4.0, 9.0, 3.0];
        assert!(
            (pearson_correlation(&x, &z).unwrap() - pearson_correlation(&y, &z).unwrap()).abs()
                < 1e-15
        );
        let tiny = [0.0, f64::from_bits(1)];
        assert!((pearson_correlation(&tiny, &[-f64::MAX, f64::MAX]).unwrap() - 1.0).abs() < 1e-15);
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
