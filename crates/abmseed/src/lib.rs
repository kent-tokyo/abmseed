//! A model owns its state. Replicas share no mutable data.
#![forbid(unsafe_code)]
pub use abmseed_core::{Grid, Schedule, Ticket, draw, sample};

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

/// Paired mean and percentile interval, resampling whole pairs.
pub fn paired_interval(differences: &[f64], seed: u64) -> Option<(f64, f64, f64)> {
    let n = u32::try_from(differences.len()).ok()?;
    if n == 0 || !differences.iter().all(|x| x.is_finite()) {
        return None;
    }
    let mut means: Vec<f64> = (0..1000)
        .map(|i| {
            (0..n)
                .map(|j| differences[sample(seed, i, j, 64, n) as usize])
                .sum::<f64>()
                / f64::from(n)
        })
        .collect();
    means.sort_unstable_by(f64::total_cmp);
    Some((
        differences.iter().sum::<f64>() / f64::from(n),
        means[24],
        means[974],
    ))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn pairs_and_order() {
        assert_eq!(paired_interval(&[], 4), None);
        assert_eq!(paired_interval(&[0.5; 10], 4), Some((0.5, 0.5, 0.5)));
        assert_eq!(sweep(&[3, 1, 3], |s| s + 1), [4, 2, 4]);
    }
}
