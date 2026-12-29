//! Linear and binary logistic regression for experiment results.
//!
//! Columns are centred and scaled before a Householder QR decomposition, so
//! parameters on very different scales do not lose precision. A design that
//! does not identify every coefficient is an error; no column is dropped
//! silently.
use abmseed_core::{f_p_value, pearson_correlation, student_t_critical, student_t_p_value};
use serde::{Deserialize, Serialize};

/// Largest number of observations accepted.
const MAX_ROWS: usize = 100_000;
/// Largest number of explanatory columns accepted.
const MAX_COLUMNS: usize = 64;
/// Largest magnitude accepted, so that sums of squares cannot overflow.
const MAX_MAGNITUDE: f64 = 1e100;
/// A unit column whose remaining norm is below this is a linear combination of
/// the columns before it.
const RANK_TOLERANCE: f64 = 1e-8;

/// How the covariance matrix of the coefficients is estimated.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Covariance {
    /// Constant error variance (inverse information for [`logit`]).
    Classical,
    /// Heteroskedasticity-consistent, scaled by `n / (n - parameters)`.
    #[default]
    Hc1,
    /// Robust to correlation within [`RegressionOptions::clusters`].
    Cluster,
}

/// Choices for [`ols`] and [`logit`]. Group labels are arbitrary integers,
/// one per observation.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct RegressionOptions {
    pub covariance: Covariance,
    /// Required by, and only allowed with, [`Covariance::Cluster`].
    pub clusters: Option<Vec<u32>>,
    /// Absorb one intercept per group (within estimator). [`ols`] only.
    pub fixed_effects: Option<Vec<u32>>,
}

/// A fitted regression.
///
/// `coefficients`, `std_errors` and `covariance` list the intercept first,
/// followed by the columns in the order given. With fixed effects there is no
/// intercept, and `group_intercepts` holds one value per group in order of
/// first appearance.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Fit {
    pub coefficients: Vec<f64>,
    pub std_errors: Vec<f64>,
    pub covariance: Vec<Vec<f64>>,
    pub observations: usize,
    /// Degrees of freedom of the t distribution for coefficients. `None` for
    /// [`logit`], which uses the normal distribution.
    pub df: Option<f64>,
    /// R² ([`ols`], within groups with fixed effects) or McFadden's pseudo R²
    /// ([`logit`]). `None` when the outcome does not vary.
    pub r_squared: Option<f64>,
    pub adj_r_squared: Option<f64>,
    /// Test that every slope is zero, using the chosen covariance.
    pub slopes: Option<WaldTest>,
    /// Variance inflation factor of each column.
    pub vif: Vec<f64>,
    pub group_intercepts: Vec<f64>,
    pub log_likelihood: Option<f64>,
}

/// Joint test that several coefficients are zero: an F test when `df2` is
/// given, otherwise a chi-square test with `df1` degrees of freedom.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct WaldTest {
    pub statistic: f64,
    pub df1: usize,
    pub df2: Option<f64>,
    pub p_value: f64,
}

/// Correlation of two variables after removing the linear effect of others.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct PartialCorrelation {
    pub correlation: f64,
    pub p_value: f64,
    pub df: f64,
    pub observations: usize,
}

fn check_column(values: &[f64], rows: usize) -> Result<(), String> {
    if values.len() != rows {
        return Err("every column needs one value per observation".into());
    }
    if values.iter().any(|v| v.is_nan() || v.abs() > MAX_MAGNITUDE) {
        return Err("values must be finite with magnitude at most 1e100".into());
    }
    Ok(())
}

fn check(columns: &[Vec<f64>], outcome: &[f64]) -> Result<(), String> {
    let n = outcome.len();
    if !(2..=MAX_ROWS).contains(&n) {
        return Err(format!("expected 2 to {MAX_ROWS} observations"));
    }
    if columns.len() > MAX_COLUMNS {
        return Err(format!("expected at most {MAX_COLUMNS} columns"));
    }
    check_column(outcome, n)?;
    columns.iter().try_for_each(|c| check_column(c, n))
}

/// Relabel group ids as `0..groups` in order of first appearance.
fn relabel(labels: &[u32], rows: usize) -> Result<(Vec<usize>, usize), String> {
    if labels.len() != rows {
        return Err("group labels need one value per observation".into());
    }
    let mut seen = std::collections::HashMap::new();
    let index = labels
        .iter()
        .map(|&label| {
            let next = seen.len();
            *seen.entry(label).or_insert(next)
        })
        .collect();
    Ok((index, seen.len()))
}

fn group_means(values: &[f64], index: &[usize], groups: usize) -> Vec<f64> {
    let mut sum = vec![0.0; groups];
    let mut count = vec![0usize; groups];
    for (&v, &g) in values.iter().zip(index) {
        sum[g] += v;
        count[g] += 1;
    }
    sum.iter().zip(count).map(|(s, c)| s / c as f64).collect()
}

/// Columns with their group means removed and scaled to unit norm.
struct Standardized {
    columns: Vec<Vec<f64>>,
    scales: Vec<f64>,
    /// Mean of each column within each group.
    means: Vec<Vec<f64>>,
}

fn standardize(
    columns: &[Vec<f64>],
    index: &[usize],
    groups: usize,
) -> Result<Standardized, String> {
    let mut out = Standardized {
        columns: Vec::new(),
        scales: Vec::new(),
        means: Vec::new(),
    };
    for (j, column) in columns.iter().enumerate() {
        let means = group_means(column, index, groups);
        let mut centred: Vec<f64> = column
            .iter()
            .zip(index)
            .map(|(v, &g)| v - means[g])
            .collect();
        let largest = centred.iter().fold(0.0_f64, |m, v| m.max(v.abs()));
        let magnitude = column.iter().fold(0.0_f64, |m, v| m.max(v.abs()));
        // Rounding in the mean leaves noise in a column that is constant.
        if largest <= magnitude * 1e-13 {
            return Err(format!("column {j} is constant or absorbed by the groups"));
        }
        let norm = centred
            .iter()
            .map(|v| (v / largest).powi(2))
            .sum::<f64>()
            .sqrt();
        let scale = largest * norm;
        centred.iter_mut().for_each(|v| *v /= scale);
        out.columns.push(centred);
        out.scales.push(scale);
        out.means.push(means);
    }
    Ok(out)
}

/// Householder QR of a tall matrix with columns of comparable size.
struct Qr {
    /// Upper triangle, row major.
    r: Vec<Vec<f64>>,
    /// `Q' y`, first `k` entries.
    qty: Vec<f64>,
}

fn qr(mut columns: Vec<Vec<f64>>, mut y: Vec<f64>, first: usize) -> Result<Qr, String> {
    let (k, n) = (columns.len(), y.len());
    if n < k {
        return Err("fewer observations than coefficients".into());
    }
    for j in 0..k {
        let full = columns[j].iter().map(|v| v * v).sum::<f64>().sqrt();
        let norm = columns[j][j..].iter().map(|v| v * v).sum::<f64>().sqrt();
        if norm.is_nan() || norm <= full * RANK_TOLERANCE {
            return Err(format!(
                "column {} is a linear combination of the columns before it",
                j.saturating_sub(first)
            ));
        }
        let alpha = if columns[j][j] > 0.0 { -norm } else { norm };
        let mut v = columns[j][j..].to_vec();
        v[0] -= alpha;
        let vv = v.iter().map(|x| x * x).sum::<f64>();
        let reflect = |target: &mut [f64]| {
            let dot: f64 = v.iter().zip(&target[j..]).map(|(a, b)| a * b).sum();
            let step = 2.0 * dot / vv;
            target[j..]
                .iter_mut()
                .zip(&v)
                .for_each(|(t, a)| *t -= step * a);
        };
        columns[j + 1..].iter_mut().for_each(|c| reflect(c));
        reflect(&mut y);
        columns[j][j] = alpha;
    }
    let r = (0..k)
        .map(|i| {
            (0..k)
                .map(|j| if j < i { 0.0 } else { columns[j][i] })
                .collect()
        })
        .collect();
    y.truncate(k);
    Ok(Qr { r, qty: y })
}

/// Solve `R x = b`.
fn back(r: &[Vec<f64>], b: &[f64]) -> Vec<f64> {
    let k = b.len();
    let mut x = vec![0.0; k];
    for i in (0..k).rev() {
        let rest = b[i] - (i + 1..k).map(|j| r[i][j] * x[j]).sum::<f64>();
        x[i] = rest / r[i][i];
    }
    x
}

/// `(R'R)^-1`.
fn inverse_gram(r: &[Vec<f64>]) -> Vec<Vec<f64>> {
    let k = r.len();
    let inverse: Vec<Vec<f64>> = (0..k)
        .map(|j| {
            let unit: Vec<f64> = (0..k).map(|i| f64::from(u8::from(i == j))).collect();
            back(r, &unit)
        })
        .collect();
    // `inverse[j]` is column j of R^-1; multiply R^-1 by its transpose.
    (0..k)
        .map(|a| {
            (0..k)
                .map(|b| inverse.iter().map(|c| c[a] * c[b]).sum())
                .collect()
        })
        .collect()
}

fn product(a: &[Vec<f64>], b: &[Vec<f64>]) -> Vec<Vec<f64>> {
    let columns = b.first().map_or(0, Vec::len);
    a.iter()
        .map(|row| {
            (0..columns)
                .map(|j| row.iter().zip(b).map(|(v, line)| v * line[j]).sum())
                .collect()
        })
        .collect()
}

fn transpose(a: &[Vec<f64>]) -> Vec<Vec<f64>> {
    let columns = a.first().map_or(0, Vec::len);
    (0..columns)
        .map(|j| a.iter().map(|row| row[j]).collect())
        .collect()
}

/// Sum over groups of `s s'`, where `s` sums `residual * z` in the group.
fn meat(z: &[Vec<f64>], residuals: &[f64], index: &[usize], groups: usize) -> Vec<Vec<f64>> {
    let k = z.len();
    let mut scores = vec![vec![0.0; k]; groups];
    for (i, (&u, &g)) in residuals.iter().zip(index).enumerate() {
        for j in 0..k {
            scores[g][j] += u * z[j][i];
        }
    }
    let mut out = vec![vec![0.0; k]; k];
    for s in scores {
        for a in 0..k {
            for b in 0..k {
                out[a][b] += s[a] * s[b];
            }
        }
    }
    out
}

struct Sandwich<'a> {
    z: &'a [Vec<f64>],
    bread: &'a [Vec<f64>],
    residuals: &'a [f64],
}

impl Sandwich<'_> {
    fn covariance(&self, index: &[usize], groups: usize, correction: f64) -> Vec<Vec<f64>> {
        let middle = meat(self.z, self.residuals, index, groups);
        let mut v = product(&product(self.bread, &middle), self.bread);
        v.iter_mut().flatten().for_each(|x| *x *= correction);
        v
    }
}

struct Clusters {
    index: Vec<usize>,
    groups: usize,
}

fn clusters(options: &RegressionOptions, rows: usize) -> Result<Option<Clusters>, String> {
    match (options.covariance, &options.clusters) {
        (Covariance::Cluster, Some(labels)) => {
            let (index, groups) = relabel(labels, rows)?;
            if groups < 2 {
                return Err("cluster covariance needs at least two clusters".into());
            }
            Ok(Some(Clusters { index, groups }))
        }
        (Covariance::Cluster, None) => Err("cluster covariance needs cluster labels".into()),
        (_, Some(_)) => Err("cluster labels are only used with cluster covariance".into()),
        (_, None) => Ok(None),
    }
}

/// Upper tail of the chi-square distribution (series and continued fraction
/// of the regularized incomplete gamma function).
fn chi_square_p_value(x: f64, df: usize) -> f64 {
    if x <= 0.0 {
        return 1.0;
    }
    let (a, x) = (df as f64 / 2.0, x / 2.0);
    // ln Γ(a) for a half-integer or integer `a`.
    let mut ln_gamma = if df.is_multiple_of(2) {
        0.0
    } else {
        0.5 * std::f64::consts::PI.ln()
    };
    let mut at = if df.is_multiple_of(2) { 1.0 } else { 0.5 };
    while at + 0.5 < a {
        ln_gamma += f64::ln(at);
        at += 1.0;
    }
    let front = (a * x.ln() - x - ln_gamma).exp();
    if x < a + 1.0 {
        let (mut term, mut sum) = (1.0 / a, 1.0 / a);
        for n in 1..10_000 {
            term *= x / (a + f64::from(n));
            sum += term;
            if term < sum * 1e-17 {
                break;
            }
        }
        (1.0 - front * sum).clamp(0.0, 1.0)
    } else {
        let floor = |v: f64| if v.abs() < 1e-300 { 1e-300 } else { v };
        let mut b = x + 1.0 - a;
        let mut c = 1e300;
        let mut d = 1.0 / floor(b);
        let mut h = d;
        for i in 1..10_000 {
            let i = f64::from(i);
            let an = -i * (i - a);
            b += 2.0;
            d = 1.0 / floor(an * d + b);
            c = floor(b + an / c);
            let step = d * c;
            h *= step;
            if (step - 1.0).abs() < 1e-15 {
                break;
            }
        }
        (front * h).clamp(0.0, 1.0)
    }
}

/// Half-width multiplier of a two-sided interval: Student's t with `df`
/// degrees of freedom, or the normal distribution for `None`.
pub fn critical_value(confidence: f64, df: Option<f64>) -> Option<f64> {
    // With 1e7 degrees of freedom t and normal agree to within 1e-6.
    student_t_critical(confidence, df.unwrap_or(1e7))
}

/// Test that `coefficients[i]` is zero for every `i` in `tested`.
///
/// Give `df2` for an F test (as for [`ols`]) and `None` for a chi-square test
/// (as for [`logit`]).
pub fn wald_test(
    coefficients: &[f64],
    covariance: &[Vec<f64>],
    tested: &[usize],
    df2: Option<f64>,
) -> Result<WaldTest, String> {
    let k = coefficients.len();
    let q = tested.len();
    let mut used = vec![false; k];
    if q == 0
        || covariance.len() != k
        || covariance.iter().any(|row| row.len() != k)
        || tested
            .iter()
            .any(|&i| i >= k || std::mem::replace(&mut used[i], true))
    {
        return Err("test distinct coefficients of a square covariance".into());
    }
    let singular = || "the tested coefficients have a singular covariance".to_string();
    let scale: Vec<f64> = tested.iter().map(|&i| covariance[i][i].sqrt()).collect();
    if scale.iter().any(|&s| !s.is_finite() || s <= 0.0) {
        return Err(singular());
    }
    // Cholesky factor of the correlation matrix of the tested coefficients.
    let mut l = vec![vec![0.0; q]; q];
    for i in 0..q {
        for j in 0..=i {
            let value = covariance[tested[i]][tested[j]] / scale[i] / scale[j];
            let rest = value - (0..j).map(|m| l[i][m] * l[j][m]).sum::<f64>();
            if i == j {
                if rest.is_nan() || rest <= 1e-10 {
                    return Err(singular());
                }
                l[i][i] = rest.sqrt();
            } else {
                l[i][j] = rest / l[j][j];
            }
        }
    }
    let mut y = vec![0.0; q];
    for i in 0..q {
        let rest = coefficients[tested[i]] / scale[i] - (0..i).map(|j| l[i][j] * y[j]).sum::<f64>();
        y[i] = rest / l[i][i];
    }
    let chi = y.iter().map(|v| v * v).sum::<f64>();
    let (statistic, p_value) = match df2 {
        Some(df2) => {
            let f = chi / q as f64;
            (f, f_p_value(f, q as f64, df2).ok_or_else(singular)?)
        }
        None => (chi, chi_square_p_value(chi, q)),
    };
    Ok(WaldTest {
        statistic,
        df1: q,
        df2,
        p_value,
    })
}

/// Ordinary least squares of `outcome` on `columns` and an intercept (or one
/// intercept per fixed-effect group).
///
/// With fixed effects and cluster covariance, the absorbed intercepts are not
/// counted in the small-sample correction when every group lies within one
/// cluster (the convention of Stata's `xtreg, fe`).
pub fn ols(
    columns: &[Vec<f64>],
    outcome: &[f64],
    options: &RegressionOptions,
) -> Result<Fit, String> {
    check(columns, outcome)?;
    let (n, k) = (outcome.len(), columns.len());
    let fixed = options
        .fixed_effects
        .as_ref()
        .map(|labels| relabel(labels, n))
        .transpose()?;
    let (index, groups) = fixed.clone().unwrap_or_else(|| (vec![0; n], 1));
    let parameters = k + groups;
    if n <= parameters {
        return Err("need more observations than coefficients".into());
    }
    let x = standardize(columns, &index, groups)?;
    let y_means = group_means(outcome, &index, groups);
    let y: Vec<f64> = outcome
        .iter()
        .zip(&index)
        .map(|(v, &g)| v - y_means[g])
        .collect();
    // Without fixed effects the intercept column is orthogonal to the centred
    // columns, so it is carried along to make the sandwich estimators simple.
    let mut z = Vec::new();
    if fixed.is_none() {
        z.push(vec![1.0 / (n as f64).sqrt(); n]);
    }
    let offset = z.len();
    z.extend(x.columns.iter().cloned());
    let (bread, gamma) = if z.is_empty() {
        return Err("fixed effects need at least one column".into());
    } else {
        let d = qr(z.clone(), y.clone(), offset)?;
        (inverse_gram(&d.r), back(&d.r, &d.qty))
    };
    let residuals: Vec<f64> = (0..n)
        .map(|i| y[i] - gamma.iter().zip(&z).map(|(g, c)| g * c[i]).sum::<f64>())
        .collect();
    let rss = residuals.iter().map(|u| u * u).sum::<f64>();
    let tss = y.iter().map(|v| v * v).sum::<f64>();
    let df_residual = (n - parameters) as f64;
    let cluster = clusters(options, n)?;
    let sandwich = Sandwich {
        z: &z,
        bread: &bread,
        residuals: &residuals,
    };
    let each: Vec<usize> = (0..n).collect();
    let (covariance, df) = match (options.covariance, &cluster) {
        (Covariance::Classical, _) => {
            let sigma2 = rss / df_residual;
            let v = bread
                .iter()
                .map(|row| row.iter().map(|b| b * sigma2).collect())
                .collect();
            (v, df_residual)
        }
        (Covariance::Hc1, _) => (
            sandwich.covariance(&each, n, n as f64 / df_residual),
            df_residual,
        ),
        (Covariance::Cluster, Some(c)) => {
            let nested = fixed.is_some() && {
                let mut owner = vec![None; groups];
                index
                    .iter()
                    .zip(&c.index)
                    .all(|(&g, &cl)| *owner[g].get_or_insert(cl) == cl)
            };
            let counted = if nested { k + 1 } else { parameters };
            let g = c.groups as f64;
            let correction = g / (g - 1.0) * (n - 1) as f64 / (n - counted) as f64;
            (sandwich.covariance(&c.index, c.groups, correction), g - 1.0)
        }
        (Covariance::Cluster, None) => return Err("cluster covariance needs cluster labels".into()),
    };
    // Back from the standardized columns to the original ones.
    let size = offset + k;
    let mut t = vec![vec![0.0; size]; size];
    if offset == 1 {
        t[0][0] = 1.0 / (n as f64).sqrt();
    }
    for j in 0..k {
        t[offset + j][offset + j] = 1.0 / x.scales[j];
        if offset == 1 {
            t[0][offset + j] = -x.means[j][0] / x.scales[j];
        }
    }
    let mut coefficients: Vec<f64> = t
        .iter()
        .map(|row| row.iter().zip(&gamma).map(|(a, b)| a * b).sum())
        .collect();
    if offset == 1 {
        coefficients[0] += y_means[0];
    }
    let covariance = product(&product(&t, &covariance), &transpose(&t));
    let group_intercepts = if fixed.is_some() {
        (0..groups)
            .map(|g| y_means[g] - (0..k).map(|j| coefficients[j] * x.means[j][g]).sum::<f64>())
            .collect()
    } else {
        Vec::new()
    };
    let r_squared = (tss > 0.0).then_some(1.0 - rss / tss);
    let adj_r_squared = r_squared.map(|r2| 1.0 - (1.0 - r2) * (n - groups) as f64 / df_residual);
    let slopes: Vec<usize> = (offset..size).collect();
    // A perfect fit has no error variance to test against.
    let slopes = wald_test(&coefficients, &covariance, &slopes, Some(df)).ok();
    let vif = (offset..size).map(|j| bread[j][j]).collect();
    finish(Fit {
        std_errors: (0..size)
            .map(|i| covariance[i][i].max(0.0).sqrt())
            .collect(),
        coefficients,
        covariance,
        observations: n,
        df: Some(df),
        r_squared,
        adj_r_squared,
        slopes,
        vif,
        group_intercepts,
        log_likelihood: None,
    })
}

fn finish(fit: Fit) -> Result<Fit, String> {
    let finite = fit
        .coefficients
        .iter()
        .chain(fit.covariance.iter().flatten())
        .chain(&fit.group_intercepts)
        .all(|v| v.is_finite());
    if finite {
        Ok(fit)
    } else {
        Err("the estimates overflow; rescale the variables".into())
    }
}

/// `ln(1 + e^x)` without overflow.
fn softplus(x: f64) -> f64 {
    x.max(0.0) + (-x.abs()).exp().ln_1p()
}

fn logistic(x: f64) -> f64 {
    1.0 / (1.0 + (-x).exp())
}

/// Maximum likelihood logistic regression of a 0/1 `outcome` on `columns` and
/// an intercept, by Newton's method.
///
/// Returns an error when the columns separate the outcomes (the estimates
/// would be infinite) or the iterations do not converge.
pub fn logit(
    columns: &[Vec<f64>],
    outcome: &[f64],
    options: &RegressionOptions,
) -> Result<Fit, String> {
    check(columns, outcome)?;
    let (n, k) = (outcome.len(), columns.len());
    if options.fixed_effects.is_some() {
        return Err("logit does not support fixed effects".into());
    }
    if outcome.iter().any(|&v| v != 0.0 && v != 1.0) {
        return Err("the outcome of a logit must be 0 or 1".into());
    }
    let ones = outcome.iter().sum::<f64>();
    if ones == 0.0 || ones == n as f64 {
        return Err("the outcome needs both 0 and 1".into());
    }
    if n <= k + 1 {
        return Err("need more observations than coefficients".into());
    }
    let cluster = clusters(options, n)?;
    let mut x = standardize(columns, &vec![0; n], 1)?;
    // Unit variance rather than unit norm, so that steps have a natural size.
    let root = (n as f64).sqrt();
    x.columns.iter_mut().flatten().for_each(|v| *v *= root);
    x.scales.iter_mut().for_each(|s| *s /= root);
    let mut z = vec![vec![1.0; n]];
    z.append(&mut x.columns);
    let size = k + 1;
    let eta = |beta: &[f64]| -> Vec<f64> {
        (0..n)
            .map(|i| beta.iter().zip(&z).map(|(b, c)| b * c[i]).sum())
            .collect()
    };
    let likelihood = |eta: &[f64]| -> f64 {
        eta.iter()
            .zip(outcome)
            .map(|(&e, &y)| y * e - softplus(e))
            .sum()
    };
    let separated = || "the columns separate the outcomes; no finite estimate exists".to_string();
    let mut beta = vec![0.0; size];
    beta[0] = (ones / (n as f64 - ones)).ln();
    let mut current = eta(&beta);
    let mut value = likelihood(&current);
    let mut converged = false;
    let mut bread = Vec::new();
    for _ in 0..100 {
        let p: Vec<f64> = current.iter().map(|&e| logistic(e)).collect();
        let weighted: Vec<Vec<f64>> = z
            .iter()
            .map(|c| {
                c.iter()
                    .zip(&p)
                    .map(|(v, p)| v * (p * (1.0 - p)).sqrt())
                    .collect()
            })
            .collect();
        let d = qr(weighted, vec![0.0; n], 1).map_err(|e| {
            // Vanishing weights, not collinearity, once the fit has moved.
            if bread.is_empty() { e } else { separated() }
        })?;
        bread = inverse_gram(&d.r);
        let gradient: Vec<f64> = z
            .iter()
            .map(|c| {
                c.iter()
                    .zip(outcome.iter().zip(&p))
                    .map(|(v, (y, p))| v * (y - p))
                    .sum()
            })
            .collect();
        let step: Vec<f64> = bread
            .iter()
            .map(|row| row.iter().zip(&gradient).map(|(a, b)| a * b).sum())
            .collect();
        if step.iter().all(|s| s.abs() < 1e-9) {
            converged = true;
            break;
        }
        let mut fraction = 1.0;
        loop {
            let next: Vec<f64> = beta
                .iter()
                .zip(&step)
                .map(|(b, s)| b + fraction * s)
                .collect();
            let next_eta = eta(&next);
            let next_value = likelihood(&next_eta);
            if next_value >= value - 1e-12 * value.abs() {
                (beta, current, value) = (next, next_eta, next_value);
                break;
            }
            fraction /= 2.0;
            if fraction < 1e-6 {
                return Err("the logit did not converge".into());
            }
        }
        if current
            .iter()
            .zip(outcome)
            .all(|(&e, &y)| (logistic(e) - y).abs() < 1e-6)
        {
            return Err(separated());
        }
    }
    if !converged {
        return Err(separated());
    }
    let residuals: Vec<f64> = current
        .iter()
        .zip(outcome)
        .map(|(&e, &y)| y - logistic(e))
        .collect();
    let sandwich = Sandwich {
        z: &z,
        bread: &bread,
        residuals: &residuals,
    };
    let covariance = match (options.covariance, &cluster) {
        (Covariance::Classical, _) => bread.clone(),
        (Covariance::Hc1, _) => {
            let each: Vec<usize> = (0..n).collect();
            sandwich.covariance(&each, n, n as f64 / (n - size) as f64)
        }
        (Covariance::Cluster, Some(c)) => {
            let g = c.groups as f64;
            let correction = g / (g - 1.0) * (n - 1) as f64 / (n - size) as f64;
            sandwich.covariance(&c.index, c.groups, correction)
        }
        (Covariance::Cluster, None) => return Err("cluster covariance needs cluster labels".into()),
    };
    let mut t = vec![vec![0.0; size]; size];
    t[0][0] = 1.0;
    for j in 0..k {
        t[j + 1][j + 1] = 1.0 / x.scales[j];
        t[0][j + 1] = -x.means[j][0] / x.scales[j];
    }
    let coefficients: Vec<f64> = t
        .iter()
        .map(|row| row.iter().zip(&beta).map(|(a, b)| a * b).sum())
        .collect();
    let covariance = product(&product(&t, &covariance), &transpose(&t));
    // Variance inflation is a property of the columns, not of the weights.
    let vif = if k == 0 {
        Vec::new()
    } else {
        let unit: Vec<Vec<f64>> = z[1..]
            .iter()
            .map(|c| c.iter().map(|v| v / root).collect())
            .collect();
        let inverse = inverse_gram(&qr(unit, vec![0.0; n], 0)?.r);
        (0..k).map(|j| inverse[j][j]).collect()
    };
    let share = ones / n as f64;
    let null = ones * share.ln() + (n as f64 - ones) * (1.0 - share).ln();
    let slopes: Vec<usize> = (1..size).collect();
    let slopes = wald_test(&coefficients, &covariance, &slopes, None).ok();
    finish(Fit {
        std_errors: (0..size)
            .map(|i| covariance[i][i].max(0.0).sqrt())
            .collect(),
        coefficients,
        covariance,
        observations: n,
        df: None,
        r_squared: Some(1.0 - value / null),
        adj_r_squared: None,
        slopes,
        vif,
        group_intercepts: Vec::new(),
        log_likelihood: Some(value),
    })
}

/// Average ranks, so that ties share the mean of their positions.
fn ranks(values: &[f64]) -> Vec<f64> {
    let mut order: Vec<usize> = (0..values.len()).collect();
    order.sort_by(|&a, &b| values[a].total_cmp(&values[b]));
    let mut out = vec![0.0; values.len()];
    let mut start = 0;
    while start < order.len() {
        let mut end = start + 1;
        while end < order.len() && values[order[end]] == values[order[start]] {
            end += 1;
        }
        let rank = (start + end + 1) as f64 / 2.0;
        order[start..end].iter().for_each(|&i| out[i] = rank);
        start = end;
    }
    out
}

/// Pearson correlation of `left` and `right` after regressing both on
/// `controls`. With `rank`, every variable is replaced by its ranks first
/// (the partial rank correlation coefficient, PRCC).
pub fn partial_correlation(
    left: &[f64],
    right: &[f64],
    controls: &[Vec<f64>],
    rank: bool,
) -> Result<PartialCorrelation, String> {
    check(controls, left)?;
    check_column(right, left.len())?;
    let (n, k) = (left.len(), controls.len());
    if n <= k + 2 {
        return Err("need at least three more observations than controls".into());
    }
    let prepare = |v: &[f64]| if rank { ranks(v) } else { v.to_vec() };
    let controls: Vec<Vec<f64>> = controls.iter().map(|c| prepare(c)).collect();
    let residuals = |values: &[f64]| -> Result<Vec<f64>, String> {
        let flat = || "a variable is constant or explained by the controls".to_string();
        let both: Vec<Vec<f64>> = vec![prepare(values)];
        let target = standardize(&both, &vec![0; n], 1).map_err(|_| flat())?;
        let y = &target.columns[0];
        if controls.is_empty() {
            return Ok(y.clone());
        }
        let x = standardize(&controls, &vec![0; n], 1)?;
        let d = qr(x.columns.clone(), y.clone(), 0)?;
        let beta = back(&d.r, &d.qty);
        let rest: Vec<f64> = (0..n)
            .map(|i| {
                y[i] - beta
                    .iter()
                    .zip(&x.columns)
                    .map(|(b, c)| b * c[i])
                    .sum::<f64>()
            })
            .collect();
        // `y` has unit norm, so this is the share left unexplained.
        if rest.iter().map(|v| v * v).sum::<f64>().sqrt() <= RANK_TOLERANCE {
            return Err(flat());
        }
        Ok(rest)
    };
    let r = pearson_correlation(&residuals(left)?, &residuals(right)?)
        .ok_or("the correlation is undefined")?;
    let df = (n - k - 2) as f64;
    let t = r * (df / ((1.0 - r) * (1.0 + r))).sqrt();
    Ok(PartialCorrelation {
        correlation: r,
        p_value: student_t_p_value(t, df).ok_or("the correlation is undefined")?,
        df,
        observations: n,
    })
}
