use abmseed_core::{draw, sample};
use serde::{Deserialize, Serialize};

/// A bounded parameter. Values are `f64`; models round where they need
/// integers.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Parameter {
    pub name: String,
    pub min: f64,
    pub max: f64,
}

impl Parameter {
    pub fn new(name: impl Into<String>, min: f64, max: f64) -> Self {
        Self {
            name: name.into(),
            min,
            max,
        }
    }

    /// Map `u` in [0, 1] onto the range.
    pub fn at(&self, u: f64) -> f64 {
        self.min + (self.max - self.min) * u.clamp(0.0, 1.0)
    }

    /// Position of `value` in the range, in [0, 1].
    pub fn position(&self, value: f64) -> f64 {
        if self.max == self.min {
            0.0
        } else {
            ((value - self.min) / (self.max - self.min)).clamp(0.0, 1.0)
        }
    }
}

/// Named parameters to calibrate or screen.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct ParameterSpace {
    pub parameters: Vec<Parameter>,
}

impl ParameterSpace {
    pub fn new(parameters: Vec<Parameter>) -> Result<Self, &'static str> {
        let space = Self { parameters };
        space.validate()?;
        Ok(space)
    }

    pub fn validate(&self) -> Result<(), &'static str> {
        if self.parameters.is_empty() {
            return Err("parameter space must not be empty");
        }
        for (i, p) in self.parameters.iter().enumerate() {
            if !p.min.is_finite() || !p.max.is_finite() || p.min > p.max {
                return Err("parameter bounds must be finite with min <= max");
            }
            if self.parameters[..i].iter().any(|q| q.name == p.name) {
                return Err("parameter names must be unique");
            }
        }
        Ok(())
    }

    pub fn len(&self) -> usize {
        self.parameters.len()
    }

    pub fn is_empty(&self) -> bool {
        self.parameters.is_empty()
    }

    pub fn names(&self) -> Vec<&str> {
        self.parameters.iter().map(|p| p.name.as_str()).collect()
    }

    /// Map a point of the unit cube onto parameter values.
    pub fn at(&self, unit: &[f64]) -> Vec<f64> {
        self.parameters
            .iter()
            .zip(unit)
            .map(|(p, &u)| p.at(u))
            .collect()
    }

    /// Clamp values into their ranges.
    pub fn clamp(&self, values: &[f64]) -> Vec<f64> {
        self.parameters
            .iter()
            .zip(values)
            .map(|(p, &v)| v.clamp(p.min, p.max))
            .collect()
    }

    /// A reproducible Latin hypercube design of `n` points: along every
    /// parameter, each of the `n` equal strata holds exactly one point.
    pub fn latin_hypercube(&self, n: usize, seed: u64) -> Vec<Vec<f64>> {
        let n32 = u32::try_from(n).expect("too many design points");
        let mut columns: Vec<Vec<f64>> = Vec::with_capacity(self.len());
        for (d, p) in self.parameters.iter().enumerate() {
            let mut strata: Vec<u32> = (0..n32).collect();
            for i in (1..n).rev() {
                let j = sample(seed, d as u64, i as u32, 0x4c48_0000, i as u32 + 1) as usize;
                strata.swap(i, j);
            }
            columns.push(
                strata
                    .iter()
                    .enumerate()
                    .map(|(i, &s)| {
                        let jitter = (draw(seed, d as u64, i as u32, 0x4c48_0001) >> 11) as f64
                            / (1u64 << 53) as f64;
                        p.at((f64::from(s) + jitter) / n as f64)
                    })
                    .collect(),
            );
        }
        (0..n)
            .map(|i| columns.iter().map(|c| c[i]).collect())
            .collect()
    }
}
