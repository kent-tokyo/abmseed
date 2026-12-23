//! General-purpose, reproducible market engine for abmseed.
//!
//! [`SearchMarket`] is a decentralized search-and-matching market for
//! indivisible items. Sellers post listings with an asking price, a private
//! reservation price (the lowest price they accept), and a reference price
//! they are reluctant to sell below. Buyers carry a private reservation price
//! (the highest price they currently pay), a limit up to which they may raise
//! it, and unit demand. Each tick, buyers visit a bounded random sample of
//! listings in a reproducible random order and buy the listing with the lowest
//! price they can obtain under the market's [`PriceRule`]. Unsold listings
//! then age, may be marked down toward their reference and reservation prices,
//! and may be withdrawn after a maximum time on market; unmatched buyers may
//! raise their reservation price toward their limit.
//!
//! The engine is domain-neutral: it knows nothing about housing, labour,
//! goods, or finance. Domain models build on it by choosing who lists, who
//! searches, and with which prices. See `docs/market-engine.md` for the
//! design and the roadmap of later phases.
//!
//! Prices are integers in the smallest currency unit, so every run is exact
//! and identical on native and wasm32 targets. Randomness comes only from
//! [`abmseed_core::draw`] keyed by seed, tick, buyer ID, and stream, so a
//! run depends on the seed and the inputs but not on the order in which
//! buyers were added.
//!
//! The [`population`] module draws heterogeneous agent attributes and the
//! [`finance`] module provides loans, balance sheets, credit limits, and
//! capitalized values, from which domain models derive reservation prices.
//! The [`scenario`] module describes shocks as parameter paths, summarizes
//! market outcomes, and compares scenarios across common random seeds.
#![forbid(unsafe_code)]

mod config;
mod engine;
pub mod finance;
pub mod population;
pub mod scenario;
mod types;

pub use config::{BASIS_POINTS, MAX_SEARCH_BREADTH, MarketConfig, PriceRule};
pub use engine::SearchMarket;
pub use types::{Buyer, Listing, StepReport, Trade, Withdrawal};

/// Price in the smallest currency unit (for example cents or yen).
pub type Price = u64;
