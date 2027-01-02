//! Reproducible agent-based simulation: one crate for the whole abmseed library.
//!
//! The crate root re-exports [`abmseed_core`]: the [`Model`] trait, seeded random
//! draws, grids, graphs, event scheduling, sweeps and statistics. Everything
//! else is an optional module behind a Cargo feature of the same name:
//!
//! | Feature | Module | Crate |
//! | --- | --- | --- |
//! | `models` | `abmseed::models` | `abmseed-models`: built-in models |
//! | `market` | `abmseed::market` | `abmseed-market`: general market engine |
//! | `calibration` | `abmseed::calibration` | `abmseed-calibration`: sensitivity analysis and calibration |
//! | `housing` | `abmseed::housing` | `abmseed-housing`: housing-market model; also enables `market` and `calibration` |
//! | `full` | all of the above | |
//! | `parallel` | | runs sweeps and large models on the rayon thread pool, in every enabled module |
//!
//! The library is pure Rust: no feature compiles or links C, C++ or Fortran
//! code, directly or through a dependency.
//!
//! No feature is enabled by default. The modules are the crates themselves, so
//! their types are interchangeable with those of a direct dependency on the
//! same version.
#![forbid(unsafe_code)]
#![cfg_attr(docsrs, feature(doc_cfg))]
pub use abmseed_core::*;

#[cfg(feature = "calibration")]
pub use abmseed_calibration as calibration;
#[cfg(feature = "housing")]
pub use abmseed_housing as housing;
#[cfg(feature = "market")]
pub use abmseed_market as market;
#[cfg(feature = "models")]
pub use abmseed_models as models;
