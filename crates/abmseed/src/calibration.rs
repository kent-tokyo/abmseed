/// Error metrics for paired simulated and observed values.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ErrorMetrics {
    pub count: usize,
    /// Mean of simulated minus observed values.
    pub bias: f64,
    pub mae: f64,
    pub rmse: f64,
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
    let (mut bias, mut mae, mut mse) = (0.0, 0.0, 0.0);
    for difference in differences {
        let scaled = difference? / scale;
        bias += scaled / n;
        mae += scaled.abs() / n;
        mse += scaled * scaled / n;
    }
    Ok(ErrorMetrics {
        count: simulated.len(),
        bias: bias.clamp(-1.0, 1.0) * scale,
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
    fn rejects_invalid_pairs() {
        assert!(error_metrics(&[], &[]).is_err());
        assert!(error_metrics(&[1.0], &[]).is_err());
        assert!(error_metrics(&[f64::NAN], &[0.0]).is_err());
        assert!(error_metrics(&[f64::MAX], &[-f64::MAX]).is_err());
    }
}
