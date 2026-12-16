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
//!
//! The objective is any `Fn(&[f64]) -> f64`; models decide how parameters
//! map onto their configuration and how many seeds to average. Candidate
//! evaluations run through [`abmseed::sweep`], so the `parallel` feature
//! parallelizes them without changing results.
#![forbid(unsafe_code)]

mod morris;
mod search;
mod space;
mod targets;

pub use morris::{MorrisEffect, morris};
pub use search::{CalibrationOptions, CalibrationResult, Evaluation, calibrate};
pub use space::{Parameter, ParameterSpace};
pub use targets::{LossReport, Normalization, Simulated, TargetSeries, TargetSet};
