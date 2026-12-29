/// Student t interval for the arithmetic mean.
///
/// It assumes independent observations from a roughly normal distribution.
/// With few observations it keeps its stated coverage much better than the
/// percentile bootstrap; strongly skewed data still need more observations.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct TInterval {
    pub mean: f64,
    pub lower: f64,
    pub upper: f64,
    pub standard_error: f64,
    pub observations: usize,
    pub confidence: f64,
}

/// Lanczos approximation of `ln Γ(x)` for `x > 0` (g = 7, nine terms).
fn ln_gamma(x: f64) -> f64 {
    const C: [f64; 9] = [
        0.999_999_999_999_809_9,
        676.520_368_121_885_1,
        -1_259.139_216_722_402_8,
        771.323_428_777_653_1,
        -176.615_029_162_140_6,
        12.507_343_278_686_905,
        -0.138_571_095_265_720_12,
        9.984_369_578_019_572e-6,
        1.505_632_735_149_311_6e-7,
    ];
    if x < 0.5 {
        let pi = std::f64::consts::PI;
        return (pi / (pi * x).sin()).ln() - ln_gamma(1.0 - x);
    }
    let x = x - 1.0;
    let t = x + 7.5;
    let sum = C[1..]
        .iter()
        .enumerate()
        .fold(C[0], |acc, (i, c)| acc + c / (x + (i + 1) as f64));
    0.5 * (std::f64::consts::TAU).ln() + (x + 0.5) * t.ln() - t + sum.ln()
}

/// Continued fraction of the incomplete beta function (modified Lentz).
fn beta_fraction(a: f64, b: f64, x: f64) -> f64 {
    let floor = |v: f64| if v.abs() < 1e-300 { 1e-300 } else { v };
    let (mut c, mut d) = (1.0, 1.0 / floor(1.0 - (a + b) * x / (a + 1.0)));
    let mut h = d;
    for m in 1..=10_000 {
        let m = f64::from(m);
        let even = m * (b - m) * x / ((a + 2.0 * m - 1.0) * (a + 2.0 * m));
        let odd = -(a + m) * (a + b + m) * x / ((a + 2.0 * m) * (a + 2.0 * m + 1.0));
        let mut step = 1.0;
        for term in [even, odd] {
            d = 1.0 / floor(1.0 + term * d);
            c = floor(1.0 + term / c);
            step = d * c;
            h *= step;
        }
        if (step - 1.0).abs() < 1e-15 {
            break;
        }
    }
    h
}

/// Regularized incomplete beta function `I_x(a, b)`.
fn incomplete_beta(a: f64, b: f64, x: f64) -> f64 {
    if x <= 0.0 {
        return 0.0;
    }
    if x >= 1.0 {
        return 1.0;
    }
    let front = (ln_gamma(a + b) - ln_gamma(a) - ln_gamma(b) + a * x.ln() + b * (-x).ln_1p()).exp();
    if x < (a + 1.0) / (a + b + 2.0) {
        front * beta_fraction(a, b, x) / a
    } else {
        1.0 - front * beta_fraction(b, a, 1.0 - x) / b
    }
}

/// `t` with `P(|T| > t) = tail` for Student's t with `df` degrees of freedom.
fn two_sided_critical(tail: f64, df: f64) -> f64 {
    let above = |t: f64| incomplete_beta(df / 2.0, 0.5, df / (df + t * t));
    let (mut low, mut high) = (0.0, 1.0);
    while above(high) > tail && high < 1e300 {
        low = high;
        high *= 2.0;
    }
    for _ in 0..200 {
        let mid = low + (high - low) / 2.0;
        if mid <= low || mid >= high {
            break;
        }
        if above(mid) > tail {
            low = mid;
        } else {
            high = mid;
        }
    }
    high
}

/// Two-sided p-value `P(|T| > |t|)` of Student's t with `df` degrees of freedom.
///
/// Returns `None` for a NaN statistic or a non-positive `df`.
pub fn student_t_p_value(t: f64, df: f64) -> Option<f64> {
    if t.is_nan() || !(df > 0.0 && df.is_finite()) {
        return None;
    }
    Some(incomplete_beta(df / 2.0, 0.5, df / (df + t * t)))
}

/// `t` with `P(-t <= T <= t) = confidence` for Student's t.
pub fn student_t_critical(confidence: f64, df: f64) -> Option<f64> {
    (0.0 < confidence && confidence < 1.0 && df > 0.0 && df.is_finite())
        .then(|| two_sided_critical(1.0 - confidence, df))
}

/// Upper tail `P(F > f)` of the F distribution.
pub fn f_p_value(f: f64, df1: f64, df2: f64) -> Option<f64> {
    if f.is_nan() || !(df1 > 0.0 && df2 > 0.0 && df1.is_finite() && df2.is_finite()) {
        return None;
    }
    Some(incomplete_beta(
        df2 / 2.0,
        df1 / 2.0,
        df2 / (df2 + df1 * f.max(0.0)),
    ))
}

/// Student t interval `mean ± t * s / sqrt(n)` with `n - 1` degrees of freedom.
///
/// Returns `None` for fewer than two observations, non-finite values, a
/// confidence outside (0, 1), or an interval that overflows.
pub fn mean_t_interval(values: &[f64], confidence: f64) -> Option<TInterval> {
    let n = values.len();
    if n < 2
        || !(0.0 < confidence && confidence < 1.0)
        || values.iter().any(|value| !value.is_finite())
    {
        return None;
    }
    let (min, max) = values
        .iter()
        .fold((f64::INFINITY, f64::NEG_INFINITY), |(lo, hi), &v| {
            (lo.min(v), hi.max(v))
        });
    // Work on values shifted and scaled into [-1, 1], so that large offsets
    // keep their low bits and squares cannot overflow.
    let origin = min.midpoint(max);
    let scale = (max - origin).max(origin - min);
    let (mean, standard_error) = if scale == 0.0 {
        (origin, 0.0)
    } else {
        let unit = |v: f64| (v - origin) / scale;
        let mean = values.iter().map(|&v| unit(v)).sum::<f64>() / n as f64;
        let variance = values
            .iter()
            .map(|&v| (unit(v) - mean).powi(2))
            .sum::<f64>()
            / (n - 1) as f64;
        (
            mean.mul_add(scale, origin).clamp(min, max),
            (variance / n as f64).sqrt() * scale,
        )
    };
    let half = two_sided_critical(1.0 - confidence, (n - 1) as f64) * standard_error;
    let result = TInterval {
        mean,
        lower: mean - half,
        upper: mean + half,
        standard_error,
        observations: n,
        confidence,
    };
    (result.lower.is_finite() && result.upper.is_finite()).then_some(result)
}

/// [`mean_t_interval`] of matched treatment-minus-baseline differences.
pub fn paired_t_interval(
    baseline: &[f64],
    treatment: &[f64],
    confidence: f64,
) -> Option<TInterval> {
    if baseline.len() != treatment.len() {
        return None;
    }
    let differences: Vec<f64> = baseline.iter().zip(treatment).map(|(a, b)| b - a).collect();
    mean_t_interval(&differences, confidence)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Reference values from `scipy.stats.t.ppf((1 + confidence) / 2, df)`.
    #[test]
    fn critical_values_match_scipy() {
        for (df, confidence, expected) in [
            (1.0, 0.95, 12.706204736174694),
            (2.0, 0.95, 4.302652729749462),
            (4.0, 0.95, 2.7764451051977934),
            (9.0, 0.99, 3.249835541592126),
            (19.0, 0.9, 1.7291328115213682),
            (29.0, 0.95, 2.045229642132703),
            (99.0, 0.999, 3.391528833363685),
            (999.0, 0.95, 1.9623414611334493),
            (100000.0, 0.95, 1.9599877075346095),
            (1.0, 0.5, 1.0000000000000002),
            (7.0, 0.999999, 15.767009437159881),
            (3.0, 0.01, 0.013604054691036602),
        ] {
            let got = two_sided_critical(1.0 - confidence, df);
            assert!(
                ((got - expected) / expected).abs() < 1e-10,
                "df {df} confidence {confidence}: {got} vs {expected}"
            );
        }
    }

    /// Reference values from `scipy.stats.t.sf` and `scipy.stats.f.sf`.
    #[test]
    fn tail_probabilities_match_scipy() {
        for (got, expected) in [
            (
                student_t_p_value(2.5, 7.0).unwrap(),
                0.040_992_218_585_752_89,
            ),
            (
                f_p_value(4.0, 2.0, 10.0).unwrap(),
                0.052_922_149_401_344_654,
            ),
        ] {
            assert!(
                ((got - expected) / expected).abs() < 1e-9,
                "{got} vs {expected}"
            );
        }
        assert_eq!(student_t_p_value(0.0, 3.0), Some(1.0));
        assert!(student_t_p_value(f64::NAN, 3.0).is_none());
        assert!(f_p_value(1.0, 0.0, 3.0).is_none());
    }

    #[test]
    fn known_interval_offsets_and_invalid_inputs() {
        // mean 3, s^2 = 2.5, se = sqrt(0.5), t_{0.975,4} = 2.7764451051977987
        let r = mean_t_interval(&[1.0, 2.0, 3.0, 4.0, 5.0], 0.95).unwrap();
        let half = 2.776_445_105_197_798_7 * 0.5_f64.sqrt();
        assert_eq!(r.mean, 3.0);
        assert!((r.lower - (3.0 - half)).abs() < 1e-12);
        assert!((r.upper - (3.0 + half)).abs() < 1e-12);
        let shifted = mean_t_interval(&[1e15, 1e15 + 2.0, 1e15 + 4.0], 0.95).unwrap();
        assert!((shifted.standard_error - (4.0_f64 / 3.0).sqrt()).abs() < 1e-12);
        let constant = mean_t_interval(&[2.0; 3], 0.99).unwrap();
        assert_eq!((constant.lower, constant.upper), (2.0, 2.0));
        assert!(mean_t_interval(&[1.0], 0.95).is_none());
        assert!(mean_t_interval(&[1.0, f64::NAN], 0.95).is_none());
        assert!(mean_t_interval(&[1.0, 2.0], 1.0).is_none());
        assert!(mean_t_interval(&[1.0, 2.0], f64::NAN).is_none());
        assert!(mean_t_interval(&[-f64::MAX, f64::MAX], 0.95).is_none());
        assert_eq!(
            paired_t_interval(&[10.0, 20.0], &[12.0, 22.0], 0.95)
                .unwrap()
                .mean,
            2.0
        );
        assert!(paired_t_interval(&[1.0], &[1.0, 2.0], 0.95).is_none());
    }
}
