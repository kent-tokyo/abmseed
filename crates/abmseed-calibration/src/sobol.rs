use abmseed_core::{draw, sample};
use serde::{Deserialize, Serialize};

use crate::{ParameterSpace, qmc};

const STREAM_A: u32 = 0x534f_0000;
const STREAM_B: u32 = 0x534f_0001;
const STREAM_BOOTSTRAP: u32 = 0x534f_0002;
const STREAM_REPLICATE: u32 = 0x534f_0003;

fn unit(seed: u64, row: u64, column: u32, stream: u32) -> f64 {
    (draw(seed, row, column, stream) >> 11) as f64 / (1u64 << 53) as f64
}

/// The sample matrices of a Saltelli design.
///
/// `a` and `b` are `n` independent uniform points each. `ab[i]` is `a` with
/// column `i` taken from `b` (`AB^(i)` in Saltelli et al. 2010). Evaluate the
/// model on all three and pass the outputs to [`sobol_from_outputs`], or let
/// [`sobol`] do both. The layout matches `scipy.stats.sobol_indices`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SobolDesign {
    pub a: Vec<Vec<f64>>,
    pub b: Vec<Vec<f64>>,
    pub ab: Vec<Vec<Vec<f64>>>,
}

impl SobolDesign {
    /// A reproducible design of `n` base points (`n * (k + 2)` evaluations).
    pub fn new(space: &ParameterSpace, n: usize, seed: u64) -> Result<Self, &'static str> {
        space.validate()?;
        if n < 2 {
            return Err("at least two base points are required");
        }
        let k = space.len();
        let matrix = |stream| -> Vec<Vec<f64>> {
            (0..n as u64)
                .map(|row| {
                    let u: Vec<f64> = (0..k as u32).map(|d| unit(seed, row, d, stream)).collect();
                    space.at(&u)
                })
                .collect()
        };
        let (a, b) = (matrix(STREAM_A), matrix(STREAM_B));
        Ok(Self::from_matrices(a, b))
    }

    /// A design of `n` scrambled Sobol points in `2k` dimensions instead of
    /// independent random ones, which estimates indices of smooth models far
    /// more accurately. `n` must be a power of two and the space at most 32
    /// parameters. Bootstrapping rows does not measure the error of such a
    /// design: use [`sobol_quasi`], which repeats it with new scramblings.
    pub fn quasi_random(space: &ParameterSpace, n: usize, seed: u64) -> Result<Self, &'static str> {
        space.validate()?;
        let k = space.len();
        if 2 * k > qmc::MAX_DIMENSIONS {
            return Err("quasi-random designs support at most 32 parameters");
        }
        let n = u32::try_from(n)
            .ok()
            .filter(|n| *n >= 2 && n.is_power_of_two())
            .ok_or("quasi-random designs need a power of two of at least 2 points")?;
        let (a, b) = qmc::scrambled_points(2 * k, n, seed)
            .iter()
            .map(|u| (space.at(&u[..k]), space.at(&u[k..])))
            .unzip();
        Ok(Self::from_matrices(a, b))
    }

    fn from_matrices(a: Vec<Vec<f64>>, b: Vec<Vec<f64>>) -> Self {
        let width = a.first().map_or(0, Vec::len);
        let ab = (0..width)
            .map(|i| {
                a.iter()
                    .zip(&b)
                    .map(|(ra, rb)| {
                        let mut row = ra.clone();
                        row[i] = rb[i];
                        row
                    })
                    .collect()
            })
            .collect();
        Self { a, b, ab }
    }

    pub fn base_points(&self) -> usize {
        self.a.len()
    }

    /// All points in evaluation order: `a`, `b`, then `ab[0]`, `ab[1]`, ...
    pub fn points(&self) -> Vec<&[f64]> {
        self.a
            .iter()
            .chain(&self.b)
            .chain(self.ab.iter().flatten())
            .map(Vec::as_slice)
            .collect()
    }
}

/// First-order and total Sobol indices of one parameter on one output.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SobolIndex {
    pub parameter: String,
    pub output: usize,
    /// Share of the output variance explained by this parameter alone.
    pub first: f64,
    /// Share including all interactions with other parameters.
    pub total: f64,
    /// 95% percentile bootstrap interval of `first` (resampling base rows).
    pub first_interval: (f64, f64),
    /// 95% percentile bootstrap interval of `total`.
    pub total_interval: (f64, f64),
}

/// Saltelli (2010) first-order and Jansen total estimators, as in
/// `scipy.stats.sobol_indices(method="saltelli_2010")`: outputs are centred
/// on the mean of `f_a` and `f_b`, and the variance is their population
/// variance together. A constant output gets zero indices. `rows` selects the base
/// rows (repetitions allowed, for the bootstrap).
fn estimate(f_a: &[f64], f_b: &[f64], f_ab: &[f64], rows: &[usize]) -> (f64, f64) {
    let n = rows.len() as f64;
    let mean = rows.iter().map(|&j| f_a[j] + f_b[j]).sum::<f64>() / (2.0 * n);
    let var = rows
        .iter()
        .map(|&j| (f_a[j] - mean).powi(2) + (f_b[j] - mean).powi(2))
        .sum::<f64>()
        / (2.0 * n);
    if var == 0.0 {
        return (0.0, 0.0);
    }
    // Outputs are centred on their mean first (Sobol and Levitan 1999), which
    // reduces the error of the first-order estimator.
    let first = rows
        .iter()
        .map(|&j| (f_b[j] - mean) * (f_ab[j] - f_a[j]))
        .sum::<f64>()
        / n
        / var;
    let total = 0.5
        * rows
            .iter()
            .map(|&j| (f_a[j] - f_ab[j]).powi(2))
            .sum::<f64>()
        / n
        / var;
    (first, total)
}

fn percentile(sorted: &[f64], q: f64) -> f64 {
    let pos = q * (sorted.len() - 1) as f64;
    let (lo, hi) = (pos.floor() as usize, pos.ceil() as usize);
    sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo as f64)
}

/// Sobol indices from model outputs on a [`SobolDesign`].
///
/// `f_a[j]`, `f_b[j]` and `f_ab[i][j]` are the output vectors at `a[j]`,
/// `b[j]` and `ab[i][j]`. `resamples` bootstrap resamples of the base rows
/// (0 for none) give the intervals; `seed` fixes them.
pub fn sobol_from_outputs(
    space: &ParameterSpace,
    f_a: &[Vec<f64>],
    f_b: &[Vec<f64>],
    f_ab: &[Vec<Vec<f64>>],
    resamples: usize,
    seed: u64,
) -> Result<Vec<SobolIndex>, &'static str> {
    let (k, n) = (space.len(), f_a.len());
    if n < 2 || f_b.len() != n || f_ab.len() != k || f_ab.iter().any(|f| f.len() != n) {
        return Err("outputs do not match the design");
    }
    let m = f_a[0].len();
    let all = f_a.iter().chain(f_b).chain(f_ab.iter().flatten());
    if m == 0 || all.clone().any(|o| o.len() != m) {
        return Err("model must return the same non-empty number of outputs every time");
    }
    if all.flatten().any(|v| !v.is_finite()) {
        return Err("model outputs must be finite");
    }
    let rows: Vec<usize> = (0..n).collect();
    let samples: Vec<Vec<usize>> = (0..resamples as u64)
        .map(|r| {
            (0..n as u32)
                .map(|j| sample(seed, r, j, STREAM_BOOTSTRAP, n as u32) as usize)
                .collect()
        })
        .collect();
    let mut result = Vec::with_capacity(k * m);
    for (i, f_abi) in f_ab.iter().enumerate() {
        for o in 0..m {
            let column = |f: &[Vec<f64>]| f.iter().map(|v| v[o]).collect::<Vec<f64>>();
            let (a, b, ab) = (column(f_a), column(f_b), column(f_abi));
            let (first, total) = estimate(&a, &b, &ab, &rows);
            let interval = |which: fn((f64, f64)) -> f64| {
                if samples.is_empty() {
                    return (f64::NAN, f64::NAN);
                }
                let mut v: Vec<f64> = samples
                    .iter()
                    .map(|s| which(estimate(&a, &b, &ab, s)))
                    .collect();
                v.sort_by(f64::total_cmp);
                (percentile(&v, 0.025), percentile(&v, 0.975))
            };
            result.push(SobolIndex {
                parameter: space.parameters[i].name.clone(),
                output: o,
                first,
                total,
                first_interval: interval(|e| e.0),
                total_interval: interval(|e| e.1),
            });
        }
    }
    Ok(result)
}

/// Variance-based (Sobol) sensitivity analysis with a Saltelli design of `n`
/// base points: `n * (k + 2)` model evaluations through [`abmseed_core::sweep`],
/// so the `parallel` feature runs them in parallel with identical results.
/// Use after [`crate::morris`] has narrowed the parameters down.
pub fn sobol(
    space: &ParameterSpace,
    n: usize,
    resamples: usize,
    seed: u64,
    model: impl Fn(&[f64]) -> Vec<f64> + Sync + Send,
) -> Result<Vec<SobolIndex>, &'static str> {
    let design = SobolDesign::new(space, n, seed)?;
    evaluate(space, &design, resamples, seed, &model)
}

fn evaluate(
    space: &ParameterSpace,
    design: &SobolDesign,
    resamples: usize,
    seed: u64,
    model: &(impl Fn(&[f64]) -> Vec<f64> + Sync + Send),
) -> Result<Vec<SobolIndex>, &'static str> {
    let n = design.base_points();
    let points = design.points();
    let indices: Vec<u64> = (0..points.len() as u64).collect();
    let mut outputs = abmseed_core::sweep(&indices, |i| model(points[i as usize])).into_iter();
    let f_a: Vec<_> = outputs.by_ref().take(n).collect();
    let f_b: Vec<_> = outputs.by_ref().take(n).collect();
    let f_ab: Vec<Vec<_>> = (0..space.len())
        .map(|_| outputs.by_ref().take(n).collect())
        .collect();
    sobol_from_outputs(space, &f_a, &f_b, &f_ab, resamples, seed)
}

/// Sobol indices by randomized quasi-Monte Carlo: `replicates` independently
/// scrambled Sobol designs of `n` base points each
/// ([`SobolDesign::quasi_random`]), `replicates * n * (k + 2)` model runs.
///
/// The indices are the means over replicates, and the intervals are 95%
/// Student t intervals over the replicates (NaN with one replicate). Use at
/// least 4 replicates when the intervals matter.
pub fn sobol_quasi(
    space: &ParameterSpace,
    n: usize,
    replicates: usize,
    seed: u64,
    model: impl Fn(&[f64]) -> Vec<f64> + Sync + Send,
) -> Result<Vec<SobolIndex>, &'static str> {
    if replicates == 0 {
        return Err("at least one replicate is required");
    }
    let runs = (0..replicates as u64)
        .map(|r| {
            let scramble = draw(seed, r, 0, STREAM_REPLICATE);
            let design = SobolDesign::quasi_random(space, n, scramble)?;
            evaluate(space, &design, 0, seed, &model)
        })
        .collect::<Result<Vec<_>, _>>()?;
    let mut result = runs[0].clone();
    if runs.iter().any(|run| run.len() != result.len()) {
        return Err("model must return the same non-empty number of outputs every time");
    }
    for (i, index) in result.iter_mut().enumerate() {
        let summarize = |which: fn(&SobolIndex) -> f64| {
            let values: Vec<f64> = runs.iter().map(|run| which(&run[i])).collect();
            let mean = values.iter().sum::<f64>() / values.len() as f64;
            let interval = abmseed_core::mean_t_interval(&values, 0.95)
                .map_or((f64::NAN, f64::NAN), |t| (t.lower, t.upper));
            (mean, interval)
        };
        (index.first, index.first_interval) = summarize(|s| s.first);
        (index.total, index.total_interval) = summarize(|s| s.total);
    }
    Ok(result)
}
