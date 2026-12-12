/// Incremental mean and variance of finite observations using Welford's algorithm.
#[derive(Clone, Debug, Default)]
pub struct OnlineStatistics {
    count: u64,
    mean: f64,
    m2: f64,
}

impl OnlineStatistics {
    pub fn new() -> Self {
        Self::default()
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
        let delta = value - self.mean;
        let mean = self.mean + delta / count as f64;
        let m2 = self.m2 + delta * (value - mean);
        if !mean.is_finite() || !m2.is_finite() {
            return Err("statistics overflow");
        }
        self.count = count;
        self.mean = mean;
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
        let delta = other.mean - self.mean;
        let weight = other.count as f64 / count as f64;
        let mean = self.mean + delta * weight;
        let m2 = self.m2 + other.m2 + delta * delta * (self.count as f64 * weight);
        if !mean.is_finite() || !m2.is_finite() {
            return Err("statistics overflow");
        }
        self.count = count;
        self.mean = mean;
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
        (self.count > 0).then(|| self.m2 / self.count as f64)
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
