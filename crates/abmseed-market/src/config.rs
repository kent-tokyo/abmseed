//! Market rules and price settlement.
use crate::Price;
use serde::{Deserialize, Serialize};

/// Largest accepted search breadth, keeping search streams disjoint.
pub const MAX_SEARCH_BREADTH: u32 = 1 << 16;
/// Denominator of every rate given in basis points.
pub const BASIS_POINTS: u32 = 10_000;

/// `value * bps / 10000`, rounded down, without overflow.
pub(crate) fn fraction(value: Price, bps: u32) -> Price {
    (u128::from(value) * u128::from(bps) / u128::from(BASIS_POINTS)) as Price
}

/// How a matched buyer and seller settle on a price.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "rule", rename_all = "snake_case")]
#[serde(deny_unknown_fields)]
pub enum PriceRule {
    /// Take it or leave it: the buyer pays the ask if it is within the
    /// buyer's reservation price.
    #[default]
    PostedPrice,
    /// The ask is a ceiling for negotiation. A trade is possible whenever the
    /// buyer's reservation is at least the seller's; the price splits the
    /// range from the seller's reservation to the lower of the ask and the
    /// buyer's reservation. `buyer_power_bps` is the buyer's share of that
    /// range: 0 gives the seller the top of the range, 10000 the bottom.
    Bargaining { buyer_power_bps: u32 },
}

impl PriceRule {
    pub fn validate(&self) -> Result<(), &'static str> {
        match *self {
            PriceRule::Bargaining { buyer_power_bps } if buyer_power_bps > BASIS_POINTS => {
                Err("buyer bargaining power must not exceed 10000 basis points")
            }
            _ => Ok(()),
        }
    }

    /// The price at which a buyer with `buyer_reservation` buys a listing,
    /// or `None` when no acceptable price exists.
    pub fn price(
        &self,
        ask: Price,
        seller_reservation: Price,
        buyer_reservation: Price,
    ) -> Option<Price> {
        match *self {
            PriceRule::PostedPrice => (ask <= buyer_reservation).then_some(ask),
            PriceRule::Bargaining { buyer_power_bps } => {
                let upper = ask.min(buyer_reservation);
                let range = upper.checked_sub(seller_reservation)?;
                Some(upper - fraction(range, buyer_power_bps))
            }
        }
    }
}

/// Market rules shared by every participant.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct MarketConfig {
    /// Number of distinct listings a buyer inspects per tick.
    pub search_breadth: u32,
    /// Markdown applied to an unsold ask, in basis points of the ask.
    pub markdown_bps: u32,
    /// Ticks on market between markdowns.
    pub markdown_interval: u64,
    /// Ticks after which an unsold listing is withdrawn, if any.
    pub max_listing_age: Option<u64>,
    /// How matched pairs settle on a price.
    #[serde(default)]
    pub price_rule: PriceRule,
    /// Markdown used once the ask is at or below the listing's reference
    /// price, modelling anchoring and loss aversion. `None` keeps
    /// `markdown_bps`; 0 means sellers never cut below their reference.
    #[serde(default)]
    pub markdown_below_reference_bps: Option<u32>,
    /// Raise of an unmatched buyer's reservation each tick, in basis points
    /// of the reservation, capped at the buyer's limit.
    #[serde(default)]
    pub buyer_raise_bps: u32,
}

impl Default for MarketConfig {
    fn default() -> Self {
        Self {
            search_breadth: 5,
            markdown_bps: 0,
            markdown_interval: 1,
            max_listing_age: None,
            price_rule: PriceRule::PostedPrice,
            markdown_below_reference_bps: None,
            buyer_raise_bps: 0,
        }
    }
}

impl MarketConfig {
    /// Check the rules before a market uses them.
    pub fn validate(&self) -> Result<(), &'static str> {
        if self.search_breadth == 0 || self.search_breadth > MAX_SEARCH_BREADTH {
            return Err("search breadth must be in 1..=65536");
        }
        if self.markdown_bps > BASIS_POINTS
            || self
                .markdown_below_reference_bps
                .is_some_and(|bps| bps > BASIS_POINTS)
        {
            return Err("markdown must not exceed 10000 basis points");
        }
        if self.markdown_interval == 0 {
            return Err("markdown interval must be positive");
        }
        if self.max_listing_age == Some(0) {
            return Err("maximum listing age must be positive");
        }
        self.price_rule.validate()
    }
}
