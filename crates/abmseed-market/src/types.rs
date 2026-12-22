//! Records of listings, buyers, sales, and ticks.
use crate::Price;
use serde::{Deserialize, Serialize};

/// An item offered for sale.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Listing {
    /// Sequential ID assigned by the market.
    pub id: u32,
    pub seller: u32,
    /// Asking price when the item was listed.
    pub initial_ask: Price,
    /// Current asking price.
    pub ask: Price,
    /// Lowest price the seller accepts; the ask never falls below it.
    pub reservation: Price,
    /// Price the seller is reluctant to cut below, such as what they paid.
    /// Equal to the reservation when the seller has no such anchor.
    pub reference: Price,
    /// Tick at which the item was listed.
    pub listed_at: u64,
}

/// A buyer with unit demand.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Buyer {
    pub id: u32,
    /// Highest price the buyer currently pays.
    pub reservation: Price,
    /// Highest reservation the buyer may raise to while searching.
    pub limit: Price,
    /// Tick at which the buyer entered the market.
    pub arrived_at: u64,
}

/// A completed sale.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Trade {
    pub tick: u64,
    pub listing: u32,
    pub seller: u32,
    pub buyer: u32,
    /// Transaction price.
    pub price: Price,
    /// Ask at the time of sale.
    pub ask: Price,
    pub initial_ask: Price,
    pub seller_reservation: Price,
    pub buyer_reservation: Price,
    pub listed_at: u64,
    pub buyer_arrived_at: u64,
    /// Completed ticks the listing spent unsold before this sale.
    pub time_on_market: u64,
}

/// A listing removed without a sale.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Withdrawal {
    pub tick: u64,
    pub listing: Listing,
    /// Completed ticks the listing spent unsold.
    pub time_on_market: u64,
    /// True when the market withdrew it at the maximum listing age.
    pub expired: bool,
}

/// What happened during one tick.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct StepReport {
    /// Tick that was processed.
    pub tick: u64,
    pub trades: u32,
    pub markdowns: u32,
    pub expirations: u32,
    /// Unmatched buyers who raised their reservation price.
    pub raises: u32,
    /// Listings still for sale after the tick.
    pub active_listings: u32,
    /// Buyers still searching after the tick.
    pub waiting_buyers: u32,
}
