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
