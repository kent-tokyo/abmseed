//! Seed sweeps and paired comparisons.
use crate::{Model, sample};

/// Results always follow the input order, including repeated seeds.
pub fn sweep<T: Send>(seeds: &[u64], run: impl Fn(u64) -> T + Sync + Send) -> Vec<T> {
    #[cfg(feature = "parallel")]
    {
        use rayon::prelude::*;
        seeds.par_iter().copied().map(run).collect()
    }
    #[cfg(not(feature = "parallel"))]
    seeds.iter().copied().map(run).collect()
}

/// Run every parameter set with every seed. The outer vector follows parameter
/// order and each inner vector follows seed order, including duplicates.
/// Replicas for each parameter set use the same execution strategy as [`sweep`].
pub fn sweep_parameters<P: Sync, T: Send>(
    parameters: &[P],
    seeds: &[u64],
    run: impl Fn(&P, u64) -> T + Sync + Send,
) -> Vec<Vec<T>> {
    parameters
        .iter()
        .map(|parameter| sweep(seeds, |seed| run(parameter, seed)))
        .collect()
}

/// Paired mean and percentile interval, resampling whole pairs.
pub fn paired_interval(differences: &[f64], seed: u64) -> Option<(f64, f64, f64)> {
    let n = u32::try_from(differences.len()).ok()?;
    if n == 0 || !differences.iter().all(|x| x.is_finite()) {
        return None;
    }
    let mut means: Vec<f64> = (0..1000)
        .map(|i| {
            finite_mean(
                (0..n).map(|j| differences[sample(seed, i, j, 64, n) as usize]),
                n,
            )
        })
        .collect();
    means.sort_unstable_by(f64::total_cmp);
    Some((
        finite_mean(differences.iter().copied(), n),
        means[24],
        means[974],
    ))
}

// Scale only when summing finite observations overflows. This preserves the
// ordinary calculation while keeping the mean within the observed range.
fn finite_mean(values: impl Iterator<Item = f64> + Clone, n: u32) -> f64 {
    let sum: f64 = values.clone().sum();
    if sum.is_finite() {
        return sum / f64::from(n);
    }
    let scale = values.clone().map(f64::abs).fold(0.0_f64, f64::max);
    let normalized: f64 = values.map(|value| (value / scale) / f64::from(n)).sum();
    normalized.clamp(-1.0, 1.0) * scale
}
/// An observation pair. Duplicate seeds remain separate observations in input order.
#[derive(Debug, Clone, PartialEq)]
pub struct ObservationPair<T> {
    pub seed: u64,
    pub baseline: T,
    pub treatment: T,
    pub difference: Option<f64>,
}

/// Run matching seed pairs. Missing or non-finite measurements are excluded
/// from the interval, but remain visible in the individual results.
pub fn compare_models<M, E>(
    seeds: &[u64],
    steps: u32,
    build: impl Fn(u64, bool) -> Result<M, E> + Sync + Send,
    metric: impl Fn(&M::Output) -> Option<f64> + Sync + Send,
) -> Result<Vec<ObservationPair<M::Output>>, E>
where
    M: Model,
    M::Output: Send,
    E: Send,
{
    sweep(seeds, |seed| {
        let baseline = build(seed, false)?.run(steps);
        let treatment = build(seed, true)?.run(steps);
        let difference = metric(&baseline)
            .zip(metric(&treatment))
            .map(|(a, b)| b - a)
            .filter(|x| x.is_finite());
        Ok(ObservationPair {
            seed,
            baseline,
            treatment,
            difference,
        })
    })
    .into_iter()
    .collect()
}

pub fn compare_interval<T>(pairs: &[ObservationPair<T>], seed: u64) -> Option<(f64, f64, f64)> {
    let differences: Vec<_> = pairs.iter().filter_map(|p| p.difference).collect();
    paired_interval(&differences, seed)
}
