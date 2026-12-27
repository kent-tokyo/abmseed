/// Incremental mean and variance of finite observations using Welford's algorithm.
#[derive(Clone, Debug, Default)]
pub struct OnlineStatistics {
    count: u64,
    mean: f64,
    residual: f64,
    m2: f64,
}

impl OnlineStatistics {
    pub fn new() -> Self {
        Self::default()
    }

    // Error-free two-sum for the mean update. The low part matters when
    // the mean falls between two representable observations.
    fn updated_mean(&self, increment: f64) -> (f64, f64) {
        let step = increment + self.residual;
        let mean = self.mean + step;
        let applied = mean - self.mean;
        let residual = (self.mean - (mean - applied)) + (step - applied);
        (mean, residual)
    }

    /// Add one observation. On an invalid value or numerical overflow, the state is unchanged.
    pub fn push(&mut self, value: f64) -> Result<(), &'static str> {
        if !value.is_finite() {
            return Err("observation must be finite");
        }
        let count = self
            .count
            .checked_add(1)
            .ok_or("observation count overflow")?;
        let delta = (value - self.mean) - self.residual;
        let (mean, residual) = self.updated_mean(delta / count as f64);
        let m2 = self.m2 + delta * ((value - mean) - residual);
        if !mean.is_finite() || !m2.is_finite() {
            return Err("statistics overflow");
        }
        self.count = count;
        self.mean = mean;
        self.residual = residual;
        self.m2 = m2;
        Ok(())
    }

    /// Combine independent aggregates. On overflow, this aggregate is unchanged.
    pub fn merge(&mut self, other: &Self) -> Result<(), &'static str> {
        if other.count == 0 {
            return Ok(());
        }
        if self.count == 0 {
            *self = other.clone();
            return Ok(());
        }
        let count = self
            .count
            .checked_add(other.count)
            .ok_or("observation count overflow")?;
        let delta = (other.mean - self.mean) + (other.residual - self.residual);
        let weight = other.count as f64 / count as f64;
        let (mean, residual) = self.updated_mean(delta * weight);
        let m2 = self.m2 + other.m2 + delta * delta * (self.count as f64 * weight);
        if !mean.is_finite() || !m2.is_finite() {
            return Err("statistics overflow");
        }
        self.count = count;
        self.mean = mean;
        self.residual = residual;
        self.m2 = m2;
        Ok(())
    }

    pub fn count(&self) -> u64 {
        self.count
    }
    pub fn mean(&self) -> Option<f64> {
        (self.count > 0).then_some(self.mean)
    }
    pub fn population_variance(&self) -> Option<f64> {
        (self.count > 0).then_some(self.m2 / self.count as f64)
    }
    pub fn sample_variance(&self) -> Option<f64> {
        (self.count > 1).then(|| self.m2 / (self.count - 1) as f64)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mean_and_variances_match_known_values() {
        let mut stats = OnlineStatistics::new();
        assert_eq!(stats.mean(), None);
        assert_eq!(stats.population_variance(), None);
        assert_eq!(stats.sample_variance(), None);
        for value in [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0] {
            stats.push(value).unwrap();
        }
        assert_eq!(stats.count(), 8);
        assert_eq!(stats.mean(), Some(5.0));
        assert_eq!(stats.population_variance(), Some(4.0));
        assert_eq!(stats.sample_variance(), Some(32.0 / 7.0));
    }
    #[test]
    fn variance_survives_large_offsets_and_partitioning() {
        for values in [[0.0, 2.0, 4.0, 6.0], [6.0, 4.0, 2.0, 0.0]] {
            let mut all = OnlineStatistics::new();
            let mut parts = [OnlineStatistics::new(), OnlineStatistics::new()];
            for (i, v) in values.into_iter().enumerate() {
                all.push(1e16 + v).unwrap();
                parts[i / 2].push(1e16 + v).unwrap();
            }
            let [mut first, second] = parts;
            assert_eq!(first.population_variance(), Some(1.0));
            assert!(first.push(f64::MAX).is_err());
            first.merge(&second).unwrap();
            for stats in [first, all] {
                assert_eq!(stats.population_variance(), Some(5.0));
                assert_eq!(stats.sample_variance(), Some(20.0 / 3.0));
                assert_eq!(stats.mean(), Some(1e16 + 4.0));
            }
        }
    }

    #[test]
    fn rejected_values_leave_state_unchanged() {
        let mut stats = OnlineStatistics::new();
        stats.push(1.0).unwrap();
        assert!(stats.push(f64::NAN).is_err());
        assert!(stats.push(f64::MAX).is_err());
        assert_eq!(stats.count(), 1);
        assert_eq!(stats.mean(), Some(1.0));
        assert_eq!(stats.sample_variance(), None);
        assert_eq!(stats.population_variance(), Some(0.0));
    }
    #[test]
    fn merge_matches_sequential_statistics_and_handles_empty_inputs() {
        let mut left = OnlineStatistics::new();
        let mut right = OnlineStatistics::new();
        let mut all = OnlineStatistics::new();
        for (index, value) in [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
            .into_iter()
            .enumerate()
        {
            all.push(value).unwrap();
            if index < 3 {
                left.push(value).unwrap();
            } else {
                right.push(value).unwrap();
            }
        }
        left.merge(&right).unwrap();
        assert_eq!(left.count(), all.count());
        assert!((left.mean().unwrap() - all.mean().unwrap()).abs() < 1e-12);
        assert!((left.sample_variance().unwrap() - all.sample_variance().unwrap()).abs() < 1e-12);
        left.merge(&OnlineStatistics::new()).unwrap();
        let mut empty = OnlineStatistics::new();
        empty.merge(&left).unwrap();
        assert_eq!(empty.mean(), left.mean());
    }
    #[test]
    fn merge_overflow_does_not_modify_state() {
        let mut a = OnlineStatistics::new();
        let mut b = OnlineStatistics::new();
        a.push(f64::MAX).unwrap();
        b.push(-f64::MAX).unwrap();
        assert!(a.merge(&b).is_err());
        assert_eq!(a.count(), 1);
        assert_eq!(a.mean(), Some(f64::MAX));
    }
}
