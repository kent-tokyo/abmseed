//! Sample housing-market model built on `abmseed-market`.
//!
//! This crate is an application of the domain-neutral engine, not part of
//! it: everything housing-specific (regions, mortgages, owner resales,
//! developers, investor yields, price expectations) lives here. It is a
//! teaching and experimentation model with illustrative defaults, not a
//! calibrated forecast of any real market.
//!
//! One tick is one month. Each region has its own [`SearchMarket`]. Per
//! tick the model, in order:
//!
//! 1. reads the scenario (annual mortgage/funding rate, demand and income
//!    multipliers);
//! 2. updates each region's price expectation from its recent index trend;
//! 3. lets households who have searched too long leave, and moves those who
//!    have searched for a while to the cheapest other region (demand shift);
//! 4. recomputes every waiting buyer's reservation price from the current
//!    rate, income, and expectation;
//! 5. lists resales (random moves of owner-occupiers, and investors whose
//!    yield no longer covers funding cost plus premium) and new builds
//!    (developers build less when prices fall toward construction cost);
//! 6. adds new households and investors;
//! 7. clears every regional market, settles trades into new owners with
//!    mortgages, returns expired listings to their owners, pays down loans,
//!    and updates the quality-adjusted price index.
//!
//! All money is integer, all randomness comes from `abmseed_core::draw`, so
//! a run is reproducible from its configuration, scenario, and seed.
#![forbid(unsafe_code)]

pub mod calibration;
mod config;
mod model;
mod observation;

pub use config::{HousingConfig, RegionConfig};
pub use model::HousingMarket;
pub use observation::{Observation, RegionObservation};

/// Scenario key: annual mortgage and investor funding rate, basis points.
pub const ANNUAL_RATE: &str = "annual_rate_bps";
/// Scenario key: household and investor arrivals, basis points of the
/// configured rate (10000 = unchanged).
pub const DEMAND: &str = "demand_bps";
/// Scenario key: household income, basis points of the drawn income.
pub const INCOME: &str = "income_bps";
