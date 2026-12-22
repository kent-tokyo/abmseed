//! A model owns its state. Replicas share no mutable data.
#![forbid(unsafe_code)]
pub use abmseed_core::{
    BoundaryCondition, Cycle, DirectedGraph, Direction, Field2D, Graph, Grid, PeriodicSpace2D,
    Schedule, SparseGrid, Ticket, Trajectory, draw, draw_many, sample, sample_checked, sample_many,
};
mod online_statistics;
mod parameter_grid;
pub use online_statistics::OnlineStatistics;
mod calibration;
pub use calibration::{ErrorMetrics, WeightedErrorMetrics, error_metrics, weighted_error_metrics};
mod quantile;
pub use quantile::quantiles;
mod correlation;
pub use correlation::pearson_correlation;
mod statistics;
pub use parameter_grid::OneAtATime;
pub use parameter_grid::{GridSearchError, GridSearchResult, ParameterGrid, grid_search};
mod ranking;
pub use ranking::{GridRanking, RankingError, ScoredParameters, rank_grid};
pub use statistics::{
    MeanInterval, PairedEffectSize, bootstrap_mean_interval, paired_bootstrap_interval,
    paired_effect_size,
};

pub trait Model {
    type Output;
    fn step(&mut self);
    fn observe(&self) -> Self::Output;
    fn run(&mut self, steps: u32) -> Self::Output {
        for _ in 0..steps {
            self.step();
        }
        self.observe()
    }

    /// Observe after each completed step, passing the one-based step number.
    /// A zero-step run does not call the observer or change model state.
    fn run_observed(&mut self, steps: u32, mut observer: impl FnMut(u32, Self::Output))
    where
        Self: Sized,
    {
        for step in 1..=steps {
            self.step();
            observer(step, self.observe());
        }
    }

    /// Observe after each multiple of `interval` completed steps.
    /// A zero interval is rejected before the model is changed. The last step
    /// is observed only when it is a multiple of the interval.
    fn run_sampled(
        &mut self,
        steps: u32,
        interval: u32,
        mut observer: impl FnMut(u32, Self::Output),
    ) -> Result<(), &'static str>
    where
        Self: Sized,
    {
        if interval == 0 {
            return Err("observation interval must be positive");
        }
        for step in 1..=steps {
            self.step();
            if step % interval == 0 {
                observer(step, self.observe());
            }
        }
        Ok(())
    }
}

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

#[cfg(test)]
mod tests {
    use super::*;
    struct Constant(f64);
    impl Model for Constant {
        type Output = f64;
        fn step(&mut self) {}
        fn observe(&self) -> f64 {
            self.0
        }
    }
    #[test]
    fn generic_comparison_preserves_pairs_and_excludes_missing() {
        let pairs = compare_models(
            &[3, 1, 3],
            2,
            |seed, treatment| Ok::<_, ()>(Constant(seed as f64 + f64::from(treatment))),
            |v| if *v == 1.0 { None } else { Some(*v) },
        )
        .unwrap();
        assert_eq!(pairs.iter().map(|p| p.seed).collect::<Vec<_>>(), [3, 1, 3]);
        assert_eq!(
            pairs.iter().map(|p| p.difference).collect::<Vec<_>>(),
            [Some(1.0), None, Some(1.0)]
        );
        assert_eq!(compare_interval(&pairs, 7), Some((1.0, 1.0, 1.0)));
        let failed = compare_models(
            &[1, 2],
            1,
            |seed, _| {
                if seed == 2 {
                    Err("bad seed")
                } else {
                    Ok(Constant(0.0))
                }
            },
            |v| Some(*v),
        );
        assert_eq!(failed.unwrap_err(), "bad seed");
    }
    #[test]
    fn pairs_and_order() {
        assert_eq!(paired_interval(&[], 4), None);
        assert_eq!(paired_interval(&[0.5; 10], 4), Some((0.5, 0.5, 0.5)));
        assert_eq!(sweep(&[3, 1, 3], |s| s + 1), [4, 2, 4]);
    }

    #[test]
    fn parameter_sweep_preserves_both_orders_and_duplicates() {
        let results = sweep_parameters(&[20, 10, 20], &[3, 1, 3], |p, s| (*p, s));
        assert_eq!(
            results,
            vec![
                vec![(20, 3), (20, 1), (20, 3)],
                vec![(10, 3), (10, 1), (10, 3)],
                vec![(20, 3), (20, 1), (20, 3)]
            ]
        );
        assert!(sweep_parameters::<u32, u64>(&[], &[1], |_, s| s).is_empty());
        assert_eq!(
            sweep_parameters(&[1, 2], &[], |_, s| s),
            vec![Vec::<u64>::new(), Vec::new()]
        );
    }

    #[test]
    fn interval_handles_large_finite_observations() {
        let large = f64::MAX;
        assert_eq!(
            paired_interval(&[large, large], 0),
            Some((large, large, large))
        );
        assert_eq!(
            paired_interval(&[-large, -large], 0),
            Some((-large, -large, -large))
        );
        let (mean, lower, upper) = paired_interval(&[large, large, -large], 3).unwrap();
        assert!((mean / large - 1.0 / 3.0).abs() < 1e-15);
        assert!(lower.is_finite() && upper.is_finite());
        assert_eq!(paired_interval(&[f64::INFINITY], 0), None);
    }
    #[test]
    fn observed_run_records_each_completed_step() {
        struct Counter(u32);
        impl Model for Counter {
            type Output = u32;
            fn step(&mut self) {
                self.0 += 1;
            }
            fn observe(&self) -> u32 {
                self.0
            }
        }
        let mut counter = Counter(5);
        let mut observations = Vec::new();
        counter.run_observed(0, |step, value| observations.push((step, value)));
        assert_eq!(counter.observe(), 5);
        counter.run_observed(3, |step, value| observations.push((step, value)));
        assert_eq!(observations, [(1, 6), (2, 7), (3, 8)]);
        assert_eq!(counter.observe(), 8);
    }
    #[test]
    fn sampled_run_observes_requested_steps_and_rejects_zero_interval() {
        struct Counter(u32);
        impl Model for Counter {
            type Output = u32;
            fn step(&mut self) {
                self.0 += 1;
            }
            fn observe(&self) -> u32 {
                self.0
            }
        }
        let mut counter = Counter(0);
        let mut history = Vec::new();
        assert!(
            counter
                .run_sampled(5, 0, |step, value| history.push((step, value)))
                .is_err()
        );
        assert_eq!(counter.observe(), 0);
        counter
            .run_sampled(7, 3, |step, value| history.push((step, value)))
            .unwrap();
        assert_eq!(history, [(3, 3), (6, 6)]);
        assert_eq!(counter.observe(), 7);
        counter
            .run_sampled(0, 1, |step, value| history.push((step, value)))
            .unwrap();
        assert_eq!(history.len(), 2);
    }
}
