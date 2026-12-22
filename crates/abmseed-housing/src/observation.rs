//! Monthly measurements.
use abmseed_market::Price;
use serde::{Deserialize, Serialize};

/// What happened in one region during one month.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct RegionObservation {
    /// Quality-adjusted price index of a typical unit.
    pub index: Price,
    pub sales: u32,
    pub mean_price: Option<f64>,
    pub mean_time_on_market: Option<f64>,
    /// Mean sale price / first asking price.
    pub mean_sale_to_list: Option<f64>,
    /// Share of sales whose ask had been cut.
    pub marked_down_share: Option<f64>,
    pub resale_listings: u32,
    pub new_builds: u32,
    pub expirations: u32,
    /// Expired new builds that developers take off the market.
    pub held_back_builds: u32,
    pub active_listings: u32,
    pub waiting_buyers: u32,
    pub household_purchases: u32,
    pub investor_purchases: u32,
    /// Listings by investors whose yield no longer covers funding cost plus
    /// premium. An investor whose listing expires may list again.
    pub investor_exits: u32,
    /// Households who moved their search into / out of this region.
    pub shifted_in: u32,
    pub shifted_out: u32,
    /// Households who gave up searching.
    pub departures: u32,
    /// Expected price move applied to reservations, basis points.
    pub expectation_bps: i64,
}

/// One month of the whole model.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Observation {
    pub tick: u64,
    pub annual_rate_bps: u64,
    pub regions: Vec<RegionObservation>,
}
