use crate::sample;

/// Percentile bootstrap interval for the arithmetic mean.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct MeanInterval {
    pub mean: f64,
    pub lower: f64,
    pub upper: f64,
    pub observations: u32,
    pub confidence: f64,
    pub resamples: u32,
}

/// Standardized paired difference using the sample standard deviation (Cohen's dz).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PairedEffectSize {
    pub observations: usize,
    pub mean_difference: f64,
    pub sample_stddev: f64,
    pub cohen_dz: f64,
}

/// Compute the standardized treatment-minus-baseline difference.
/// Return `None` for fewer than two pairs, mismatched or non-finite data,
/// overflow, or zero sample standard deviation.
pub fn paired_effect_size(baseline: &[f64], treatment: &[f64]) -> Option<PairedEffectSize> {
    if baseline.len() < 2 || baseline.len() != treatment.len() {
        return None;
    }
    let mut differences = Vec::with_capacity(baseline.len());
    let (mut min, mut max) = (f64::INFINITY, f64::NEG_INFINITY);
    for (&a, &b) in baseline.iter().zip(treatment) {
        let difference = b - a;
        if !a.is_finite() || !b.is_finite() || !difference.is_finite() {
            return None;
        }
        min = min.min(difference);
        max = max.max(difference);
        differences.push(difference);
    }
    if min == max {
        return None;
    }
    // Retain the low bits of differences clustered around a large offset.
    let origin = if min < 0.0 && max > 0.0 {
        0.0
    } else {
        min.midpoint(max)
    };
    let scale = (max - origin).max(origin - min);
    let n = differences.len() as f64;
    let mean = differences
        .iter()
        .map(|difference| (difference - origin) / scale)
        .sum::<f64>()
        / n;
    let variance = differences
        .iter()
        .map(|difference| {
            let delta = (difference - origin) / scale - mean;
            (delta * delta) / (n - 1.0)
        })
        .sum::<f64>();
    let sd = variance.sqrt() * scale;
    if sd == 0.0 {
        return None;
    }
    let mean_difference = mean.mul_add(scale, origin).clamp(min, max);
    let result = PairedEffectSize {
        observations: differences.len(),
        mean_difference,
        sample_stddev: sd,
        cohen_dz: mean_difference / sd,
    };
    if !result.mean_difference.is_finite()
        || !result.sample_stddev.is_finite()
        || !result.cohen_dz.is_finite()
    {
        return None;
    }
    Some(result)
}

/// Resample observations with replacement using the given seed.
///
/// Bounds use nearest-rank quantiles at `(1-confidence)/2` and its complement.
/// Returns `None` for an empty or non-finite sample, an invalid confidence,
/// zero resamples, or a sample too large to index with `u32`.
pub fn bootstrap_mean_interval(
    values: &[f64],
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> Option<MeanInterval> {
    let n = u32::try_from(values.len()).ok()?;
    if n == 0
        || resamples == 0
        || !(0.0 < confidence && confidence < 1.0)
        || values.iter().any(|value| !value.is_finite())
    {
        return None;
    }
    let scale = values.iter().copied().map(f64::abs).fold(0.0, f64::max);
    let mean = |iter: &mut dyn Iterator<Item = f64>| {
        if scale == 0.0 {
            0.0
        } else {
            (iter
                .map(|value| (value / scale) / f64::from(n))
                .sum::<f64>())
            .clamp(-1.0, 1.0)
                * scale
        }
    };
    let observed = mean(&mut values.iter().copied());
    let mut estimates = Vec::new();
    for replicate in 0..resamples {
        let mut draws =
            (0..n).map(|index| values[sample(seed, u64::from(replicate), index, 64, n) as usize]);
        estimates.push(mean(&mut draws));
    }
    estimates.sort_unstable_by(f64::total_cmp);
    let quantile = |p: f64| {
        let index = ((p * f64::from(resamples)).ceil() as usize).saturating_sub(1);
        estimates[index.min(estimates.len() - 1)]
    };
    let tail = (1.0 - confidence) / 2.0;
    Some(MeanInterval {
        mean: observed,
        lower: quantile(tail),
        upper: quantile(1.0 - tail),
        observations: n,
        confidence,
        resamples,
    })
}

/// Bootstrap paired treatment-minus-baseline differences. Each index is one
/// matched observation and is resampled as a unit. Returns `None` for mismatched
/// lengths, non-finite inputs or differences, or invalid bootstrap settings.
pub fn paired_bootstrap_interval(
    baseline: &[f64],
    treatment: &[f64],
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> Option<MeanInterval> {
    if baseline.len() != treatment.len() {
        return None;
    }
    let differences: Vec<_> = baseline
        .iter()
        .zip(treatment)
        .map(|(&a, &b)| b - a)
        .collect();
    if baseline
        .iter()
        .chain(treatment)
        .any(|value| !value.is_finite())
    {
        return None;
    }
    bootstrap_mean_interval(&differences, seed, confidence, resamples)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn intervals_are_repeatable_and_bounded() {
        let values = [1.0, 3.0, 5.0, 7.0];
        let result = bootstrap_mean_interval(&values, 17, 0.95, 1000).unwrap();
        assert_eq!(
            result,
            bootstrap_mean_interval(&values, 17, 0.95, 1000).unwrap()
        );
        assert_eq!(result.mean, 4.0);
        assert!(result.lower >= 1.0 && result.upper <= 7.0);
        assert!(result.lower <= result.mean && result.mean <= result.upper);
        assert_eq!(
            bootstrap_mean_interval(&[f64::MAX; 2], 3, 0.95, 20)
                .unwrap()
                .upper,
            f64::MAX
        );
    }

    #[test]
    fn rejects_invalid_inputs() {
        assert!(bootstrap_mean_interval(&[], 0, 0.95, 100).is_none());
        assert!(bootstrap_mean_interval(&[f64::NAN], 0, 0.95, 100).is_none());
        assert!(bootstrap_mean_interval(&[1.0], 0, f64::NAN, 100).is_none());
        assert!(bootstrap_mean_interval(&[1.0], 0, 1.0, 100).is_none());
        assert!(bootstrap_mean_interval(&[1.0], 0, 0.95, 0).is_none());
    }
    #[test]
    fn paired_intervals_resample_differences_and_validate_inputs() {
        let baseline = [10.0, 20.0, 50.0];
        let treatment = [12.0, 22.0, 52.0];
        let result = paired_bootstrap_interval(&baseline, &treatment, 7, 0.95, 100).unwrap();
        assert_eq!((result.mean, result.lower, result.upper), (2.0, 2.0, 2.0));
        assert_eq!(result.observations, 3);
        assert!(paired_bootstrap_interval(&baseline, &treatment[..2], 7, 0.95, 100).is_none());
        assert!(paired_bootstrap_interval(&[f64::MAX], &[-f64::MAX], 7, 0.95, 100).is_none());
        assert!(paired_bootstrap_interval(&[f64::NAN], &[1.0], 7, 0.95, 100).is_none());
    }
    #[test]
    fn paired_effect_preserves_small_spreads_and_rejects_constants() {
        let shifted = [0.0, 2.0, 4.0, 6.0].map(|x| 1e16 + x);
        for sign in [1.0, -1.0] {
            let effect = paired_effect_size(&[0.0; 4], &shifted.map(|x| x * sign)).unwrap();
            let sd = (20.0_f64 / 3.0).sqrt();
            assert!((effect.sample_stddev - sd).abs() < 1e-14);
            assert!((effect.cohen_dz / (sign * 1e16 / sd) - 1.0).abs() < 1e-14);
        }
        assert!(paired_effect_size(&[0.0; 10], &[3.0; 10]).is_none());
        assert!(paired_effect_size(&[0.0; 2], &[-f64::MAX, f64::MAX]).is_none());
    }

    #[test]
    fn paired_effect_size_uses_sample_standard_deviation() {
        let result = paired_effect_size(&[1.0, 1.0, 1.0], &[2.0, 3.0, 4.0]).unwrap();
        assert_eq!(result.observations, 3);
        assert!((result.mean_difference - 2.0).abs() < 1e-15);
        assert!((result.sample_stddev - 1.0).abs() < 1e-15);
        assert!((result.cohen_dz - 2.0).abs() < 1e-15);
        assert!(paired_effect_size(&[0.0, 0.0], &[1.0, 1.0]).is_none());
        assert!(paired_effect_size(&[0.0], &[1.0]).is_none());
        assert!(paired_effect_size(&[0.0, 1.0], &[1.0]).is_none());
        assert!(paired_effect_size(&[0.0, f64::NAN], &[1.0, 2.0]).is_none());
    }
}
