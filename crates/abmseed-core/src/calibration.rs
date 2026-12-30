// Neumaier summation retains small signed residuals when larger errors cancel.
#[derive(Default)]
struct BiasSum {
    sum: f64,
    correction: f64,
}

impl BiasSum {
    fn add(&mut self, term: f64) {
        let next = self.sum + term;
        self.correction += if self.sum.abs() >= term.abs() {
            (self.sum - next) + term
        } else {
            (term - next) + self.sum
        };
        self.sum = next;
    }

    fn normalized(self) -> f64 {
        (self.sum + self.correction).clamp(-1.0, 1.0)
    }
}

/// Error metrics for paired simulated and observed values.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ErrorMetrics {
    pub count: usize,
    /// Mean of simulated minus observed values.
    pub bias: f64,
    pub mae: f64,
    pub rmse: f64,
}

/// Weighted error metrics; zero-weight pairs are excluded from `count`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WeightedErrorMetrics {
    pub count: usize,
    pub bias: f64,
    pub mae: f64,
    pub rmse: f64,
}

/// Compute paired error metrics with non-negative finite weights.
/// At least one weight must be positive. All observations must be finite,
/// including zero-weight pairs, and all pairwise differences must be finite.
pub fn weighted_error_metrics(
    simulated: &[f64],
    observed: &[f64],
    weights: &[f64],
) -> Result<WeightedErrorMetrics, &'static str> {
    if simulated.is_empty() || simulated.len() != observed.len() || simulated.len() != weights.len()
    {
        return Err("inputs must be nonempty and equally sized");
    }
    let mut difference_scale = 0.0_f64;
    let mut weight_scale = 0.0_f64;
    let mut count = 0usize;
    for ((&a, &b), &weight) in simulated.iter().zip(observed).zip(weights) {
        if !a.is_finite() || !b.is_finite() || !weight.is_finite() || weight < 0.0 {
            return Err("values and weights must be finite and weights nonnegative");
        }
        let difference = a - b;
        if !difference.is_finite() {
            return Err("difference overflow");
        }
        if weight > 0.0 {
            difference_scale = difference_scale.max(difference.abs());
            weight_scale = weight_scale.max(weight);
            count += 1;
        }
    }
    if count == 0 {
        return Err("at least one weight must be positive");
    }
    if difference_scale == 0.0 {
        return Ok(WeightedErrorMetrics {
            count,
            bias: 0.0,
            mae: 0.0,
            rmse: 0.0,
        });
    }
    let n = count as f64;
    let weight_sum: f64 = weights
        .iter()
        .map(|&weight| (weight / weight_scale) / n)
        .sum();
    let (mut bias, mut mae, mut mse) = (BiasSum::default(), 0.0, 0.0);
    for ((&a, &b), &weight) in simulated.iter().zip(observed).zip(weights) {
        if weight == 0.0 {
            continue;
        }
        let normalized_weight = ((weight / weight_scale) / n) / weight_sum;
        let error = (a - b) / difference_scale;
        bias.add(normalized_weight * error);
        mae += normalized_weight * error.abs();
        mse += normalized_weight * error * error;
    }
    Ok(WeightedErrorMetrics {
        count,
        bias: bias.normalized() * difference_scale,
        mae: mae.clamp(0.0, 1.0) * difference_scale,
        rmse: mse.clamp(0.0, 1.0).sqrt() * difference_scale,
    })
}

/// Compare matched simulated and observed values. Inputs must be nonempty,
/// equally sized, finite, and have finite pairwise differences.
pub fn error_metrics(simulated: &[f64], observed: &[f64]) -> Result<ErrorMetrics, &'static str> {
    if simulated.is_empty() || simulated.len() != observed.len() {
        return Err("inputs must be nonempty and equally sized");
    }
    let differences = simulated.iter().zip(observed).map(|(&a, &b)| {
        if !a.is_finite() || !b.is_finite() {
            return Err("inputs must be finite");
        }
        let difference = a - b;
        if !difference.is_finite() {
            return Err("difference overflow");
        }
        Ok(difference)
    });
    let mut scale = 0.0_f64;
    for difference in differences.clone() {
        scale = scale.max(difference?.abs());
    }
    if scale == 0.0 {
        return Ok(ErrorMetrics {
            count: simulated.len(),
            bias: 0.0,
            mae: 0.0,
            rmse: 0.0,
        });
    }
    let n = simulated.len() as f64;
    let (mut bias, mut mae, mut mse) = (BiasSum::default(), 0.0, 0.0);
    for difference in differences {
        let scaled = difference? / scale;
        bias.add(scaled / n);
        mae += scaled.abs() / n;
        mse += scaled * scaled / n;
    }
    Ok(ErrorMetrics {
        count: simulated.len(),
        bias: bias.normalized() * scale,
        mae: mae.clamp(0.0, 1.0) * scale,
        rmse: mse.clamp(0.0, 1.0).sqrt() * scale,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn calculates_known_errors_and_zero_error() {
        let result = error_metrics(&[1.0, 4.0, 7.0], &[2.0, 2.0, 4.0]).unwrap();
        assert!((result.bias - 4.0 / 3.0).abs() < 1e-15);
        assert!((result.mae - 2.0).abs() < 1e-15);
        assert!((result.rmse - (14.0_f64 / 3.0).sqrt()).abs() < 1e-15);
        assert_eq!(error_metrics(&[1.0], &[1.0]).unwrap().rmse, 0.0);
        assert_eq!(
            error_metrics(&[f64::MAX, f64::MAX], &[0.0, 0.0])
                .unwrap()
                .rmse,
            f64::MAX
        );
    }
    #[test]
    fn bias_preserves_residuals_across_cancellation() {
        for values in [[1e20, 1.0, -1e20], [1.0, -1e20, 1e20], [1e20, -1e20, 1.0]] {
            let metrics = error_metrics(&values, &[0.0; 3]).unwrap();
            assert!((metrics.bias - 1.0 / 3.0).abs() < 1e-15);
        }
        let weighted = weighted_error_metrics(
            &[1e20, -1.0, -1e20, f64::MAX],
            &[0.0; 4],
            &[1.0, 2.0, 1.0, 0.0],
        )
        .unwrap();
        assert_eq!(weighted.count, 3);
        assert!((weighted.bias + 0.5).abs() < 1e-15);
    }

    #[test]
    fn rejects_invalid_pairs() {
        assert!(error_metrics(&[], &[]).is_err());
        assert!(error_metrics(&[1.0], &[]).is_err());
        assert!(error_metrics(&[f64::NAN], &[0.0]).is_err());
        assert!(error_metrics(&[f64::MAX], &[-f64::MAX]).is_err());
    }
    #[test]
    fn weighted_metrics_handle_zero_and_large_weights() {
        let metrics =
            weighted_error_metrics(&[1.0, 4.0, 100.0], &[2.0, 2.0, 0.0], &[1.0, 3.0, 0.0]).unwrap();
        assert_eq!(metrics.count, 2);
        assert!((metrics.bias - 1.25).abs() < 1e-15);
        assert!((metrics.mae - 1.75).abs() < 1e-15);
        assert!((metrics.rmse - (13.0_f64 / 4.0).sqrt()).abs() < 1e-15);
        let extreme =
            weighted_error_metrics(&[f64::MAX, f64::MAX], &[0.0, 0.0], &[f64::MAX, f64::MAX])
                .unwrap();
        assert_eq!(extreme.rmse, f64::MAX);
    }
    #[test]
    fn rejects_invalid_weights_and_lengths() {
        assert!(weighted_error_metrics(&[1.0], &[1.0], &[]).is_err());
        assert!(weighted_error_metrics(&[1.0], &[1.0], &[0.0]).is_err());
        assert!(weighted_error_metrics(&[1.0], &[1.0], &[-1.0]).is_err());
        assert!(weighted_error_metrics(&[f64::NAN], &[1.0], &[0.0]).is_err());
    }
}
