//! Model-independent calibration and sensitivity analysis.
//!
//! - [`ParameterSpace`] names bounded parameters and draws reproducible
//!   Latin hypercube designs.
//! - [`TargetSet`] holds observed time series (from any data source) and
//!   [`TargetSet::loss`] scores simulated series against them.
//! - [`calibrate`] searches a space for the lowest loss: a Latin hypercube
//!   sweep followed by a compass pattern search around the best point.
//! - [`morris`] screens which parameters move which outputs (elementary
//!   effects).
//! - [`sobol`] quantifies first-order and total Sobol indices with a
//!   Saltelli design; [`sobol_from_outputs`] matches
//!   `scipy.stats.sobol_indices`.
//! - [`abc_smc`] samples an approximate posterior with ABC-SMC.
//! - [`ols`], [`logit`] and [`partial_correlation`] summarize how parameters
//!   moved an outcome across runs.
//!
//! The objective is any `Fn(&[f64]) -> f64`; models decide how parameters
//! map onto their configuration and how many seeds to average. Candidate
//! evaluations run through [`abmseed_core::sweep`], so the `parallel` feature
//! parallelizes them without changing results.
#![forbid(unsafe_code)]

mod abc;
mod morris;
mod qmc;
mod regression;
mod search;
mod sobol;
mod sobol_directions;
mod space;
mod targets;

pub use abc::{AbcGeneration, AbcKernel, AbcOptions, AbcResult, Particle, abc_smc};
pub use morris::{MorrisEffect, morris};
pub use regression::{
    Covariance, Fit, PartialCorrelation, RegressionOptions, WaldTest, critical_value, logit, ols,
    partial_correlation, wald_test,
};
pub use search::{CalibrationMethod, CalibrationOptions, CalibrationResult, Evaluation, calibrate};
pub use sobol::{SobolDesign, SobolIndex, sobol, sobol_from_outputs, sobol_quasi};
pub use space::{Parameter, ParameterSpace};
pub use targets::{LossReport, Normalization, Simulated, TargetSeries, TargetSet};
