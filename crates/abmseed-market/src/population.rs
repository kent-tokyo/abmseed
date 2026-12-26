//! Reproducible attributes for heterogeneous agents.
//!
//! An [`IntDistribution`] maps a 64-bit uniform draw to an integer such as an
//! income, a cash balance, or a household size. Everything is integer
//! arithmetic, so a population is identical on every platform. Because each
//! distribution is a monotone function of its draw ([`IntDistribution::at`]),
//! passing the same draw to two distributions couples the attributes
//! comonotonically (for example, higher income with higher savings).
use abmseed_core::draw;
use serde::{Deserialize, Serialize};

/// Integer-valued distribution defined by an inverse CDF.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
#[serde(deny_unknown_fields)]
pub enum IntDistribution {
    Constant {
        value: u64,
    },
    /// Uniform over `min..=max`.
    Uniform {
        min: u64,
        max: u64,
    },
    /// Linear interpolation between quantiles at equally spaced cumulative
    /// probabilities 0, 1/k, ..., 1, as published in income or price
    /// statistics (for example deciles with k = 10). Values must not
    /// decrease.
    Quantiles {
        values: Vec<u64>,
    },
    /// One of `values` with probability proportional to `weights`.
    Categorical {
        values: Vec<u64>,
        weights: Vec<u32>,
    },
}

impl IntDistribution {
    pub fn validate(&self) -> Result<(), &'static str> {
        match self {
            IntDistribution::Constant { .. } => Ok(()),
            IntDistribution::Uniform { min, max } if min > max => {
                Err("uniform minimum exceeds maximum")
            }
            IntDistribution::Uniform { .. } => Ok(()),
            IntDistribution::Quantiles { values } => {
                if values.len() < 2 {
                    Err("quantile table needs at least two values")
                } else if values.windows(2).any(|w| w[0] > w[1]) {
                    Err("quantile values must not decrease")
                } else {
                    Ok(())
                }
            }
            IntDistribution::Categorical { values, weights } => {
                if values.is_empty() || values.len() != weights.len() {
                    Err("categorical values and weights must be non-empty and the same length")
                } else if weights.iter().all(|&w| w == 0) {
                    Err("categorical weights must not all be zero")
                } else {
                    Ok(())
                }
            }
        }
    }

    /// Value at the uniform draw `u`, treated as the probability
    /// `u / 2^64`. Monotone non-decreasing in `u`. Call
    /// [`validate`](Self::validate) first; invalid tables panic.
    pub fn at(&self, u: u64) -> u64 {
        let scaled = |n: u128| (u128::from(u) * n) >> 64;
        match self {
            IntDistribution::Constant { value } => *value,
            IntDistribution::Uniform { min, max } => min + scaled(u128::from(max - min) + 1) as u64,
            IntDistribution::Quantiles { values } => {
                let segments = (values.len() - 1) as u128;
                let position = u128::from(u) * segments;
                let index = (position >> 64) as usize;
                let fraction = position & u128::from(u64::MAX);
                let (low, high) = (values[index], values[index + 1]);
                low + ((u128::from(high - low) * fraction) >> 64) as u64
            }
            IntDistribution::Categorical { values, weights } => {
                let total: u128 = weights.iter().map(|&w| u128::from(w)).sum();
                let mut target = scaled(total);
                for (value, &weight) in values.iter().zip(weights) {
                    if target < u128::from(weight) {
                        return *value;
                    }
                    target -= u128::from(weight);
                }
                unreachable!("target is below the total weight")
            }
        }
    }

    /// Quantile table with `k` equal-probability segments from grouped
    /// counts, as published in income or savings statistics: `edges` are
    /// the `n + 1` class boundaries and `counts` the `n` class frequencies.
    /// Values within a class are assumed uniform. The top class needs a
    /// finite upper edge; choose it from the source's notes.
    pub fn from_histogram(edges: &[u64], counts: &[u64], k: usize) -> Result<Self, &'static str> {
        if edges.len() != counts.len() + 1 || counts.is_empty() || k == 0 {
            return Err("histogram needs n + 1 edges for n counts and at least one segment");
        }
        if edges.windows(2).any(|w| w[0] > w[1]) {
            return Err("histogram edges must not decrease");
        }
        let total: u128 = counts.iter().map(|&c| u128::from(c)).sum();
        if total == 0 {
            return Err("histogram counts must not all be zero");
        }
        let mut values = Vec::with_capacity(k + 1);
        for q in 0..=k {
            // Target cumulative count q / k * total, located by class.
            let target = total * q as u128;
            let mut below = 0u128;
            let mut value = edges[edges.len() - 1];
            for (i, &c) in counts.iter().enumerate() {
                let c = u128::from(c) * k as u128;
                if c > 0 && target <= below + c {
                    let width = u128::from(edges[i + 1] - edges[i]);
                    value = edges[i] + (width * (target - below) / c) as u64;
                    break;
                }
                below += c;
            }
            values.push(value);
        }
        // Monotone by construction; repair rounding at class boundaries.
        for i in 1..values.len() {
            values[i] = values[i].max(values[i - 1]);
        }
        values[0] = edges[counts.iter().position(|&c| c > 0).unwrap()];
        let distribution = IntDistribution::Quantiles { values };
        distribution.validate()?;
        Ok(distribution)
    }

    /// Reproducible value for agent `id` from attribute stream `stream`.
    pub fn sample(&self, seed: u64, id: u32, stream: u32) -> u64 {
        self.at(draw(seed, 0, id, stream))
    }
}

/// One uniform draw per agent for attribute stream `stream`, to be shared by
/// coupled attributes through [`IntDistribution::at`].
pub fn uniform(seed: u64, id: u32, stream: u32) -> u64 {
    draw(seed, 0, id, stream)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inverse_cdf_endpoints_and_interpolation() {
        let deciles = IntDistribution::Quantiles {
            values: vec![100, 200, 400],
        };
        deciles.validate().unwrap();
        assert_eq!(deciles.at(0), 100);
        assert_eq!(deciles.at(1 << 62), 150);
        assert_eq!(deciles.at(1 << 63), 200);
        assert_eq!(deciles.at(u64::MAX), 399);
        let uniform = IntDistribution::Uniform { min: 3, max: 5 };
        assert_eq!((uniform.at(0), uniform.at(u64::MAX)), (3, 5));
        let full = IntDistribution::Uniform {
            min: 0,
            max: u64::MAX,
        };
        assert_eq!(full.at(u64::MAX), u64::MAX);
        let size = IntDistribution::Categorical {
            values: vec![1, 2, 4],
            weights: vec![1, 0, 3],
        };
        assert_eq!((size.at(0), size.at(1 << 62), size.at(u64::MAX)), (1, 4, 4));
    }

    #[test]
    fn histograms_become_quantile_tables() {
        // Half the mass in 0..100, half in 100..300.
        let d = IntDistribution::from_histogram(&[0, 100, 300], &[5, 5], 4).unwrap();
        assert_eq!(
            d,
            IntDistribution::Quantiles {
                values: vec![0, 50, 100, 200, 300]
            }
        );
        // Empty classes are skipped.
        let d = IntDistribution::from_histogram(&[0, 10, 20, 40], &[0, 2, 2], 2).unwrap();
        assert_eq!(
            d,
            IntDistribution::Quantiles {
                values: vec![10, 20, 40]
            }
        );
        assert!(IntDistribution::from_histogram(&[0, 1], &[0], 2).is_err());
        assert!(IntDistribution::from_histogram(&[2, 1], &[1], 2).is_err());
    }

    #[test]
    fn invalid_tables_are_rejected() {
        assert!(
            IntDistribution::Uniform { min: 2, max: 1 }
                .validate()
                .is_err()
        );
        assert!(
            IntDistribution::Quantiles { values: vec![1] }
                .validate()
                .is_err()
        );
        assert!(
            IntDistribution::Quantiles { values: vec![2, 1] }
                .validate()
                .is_err()
        );
        let empty = IntDistribution::Categorical {
            values: vec![],
            weights: vec![],
        };
        assert!(empty.validate().is_err());
        let zero = IntDistribution::Categorical {
            values: vec![1],
            weights: vec![0],
        };
        assert!(zero.validate().is_err());
    }
}
