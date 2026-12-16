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

use std::collections::BTreeMap;

pub mod finance;
pub mod population;
pub mod scenario;

use abmseed_core::{draw, sample};
use serde::{Deserialize, Serialize};

/// Price in the smallest currency unit (for example cents or yen).
pub type Price = u64;

/// Random stream that orders buyers within a tick.
const STREAM_ORDER: u32 = 0x4d4b_0000;
/// First random stream used to sample the listings one buyer inspects.
const STREAM_SEARCH: u32 = 0x4d4c_0000;
/// Largest accepted search breadth, keeping search streams disjoint.
pub const MAX_SEARCH_BREADTH: u32 = 1 << 16;
/// Denominator of every rate given in basis points.
pub const BASIS_POINTS: u32 = 10_000;

/// `value * bps / 10000`, rounded down, without overflow.
fn fraction(value: Price, bps: u32) -> Price {
    (u128::from(value) * u128::from(bps) / u128::from(BASIS_POINTS)) as Price
}

/// How a matched buyer and seller settle on a price.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "rule", rename_all = "snake_case")]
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

/// Reservation-price search market. See the crate documentation.
#[derive(Debug, Clone)]
pub struct SearchMarket {
    seed: u64,
    tick: u64,
    config: MarketConfig,
    next_listing: u32,
    /// Active listings, ascending by ID.
    listings: Vec<Listing>,
    buyers: BTreeMap<u32, Buyer>,
    trades: Vec<Trade>,
    withdrawals: Vec<Withdrawal>,
}

impl SearchMarket {
    pub fn new(config: MarketConfig, seed: u64) -> Result<Self, &'static str> {
        config.validate()?;
        Ok(Self {
            seed,
            tick: 0,
            config,
            next_listing: 0,
            listings: Vec::new(),
            buyers: BTreeMap::new(),
            trades: Vec::new(),
            withdrawals: Vec::new(),
        })
    }

    pub fn seed(&self) -> u64 {
        self.seed
    }
    /// The next tick to be processed.
    pub fn tick(&self) -> u64 {
        self.tick
    }
    pub fn config(&self) -> &MarketConfig {
        &self.config
    }
    /// Active listings, ascending by ID.
    pub fn listings(&self) -> &[Listing] {
        &self.listings
    }
    pub fn listing(&self, id: u32) -> Option<&Listing> {
        self.position(id).map(|i| &self.listings[i])
    }
    /// Waiting buyers, ascending by ID.
    pub fn buyers(&self) -> impl ExactSizeIterator<Item = &Buyer> {
        self.buyers.values()
    }
    pub fn buyer(&self, id: u32) -> Option<&Buyer> {
        self.buyers.get(&id)
    }
    /// Every sale so far, in the order it happened.
    pub fn trades(&self) -> &[Trade] {
        &self.trades
    }
    /// Every withdrawal so far, in the order it happened.
    pub fn withdrawals(&self) -> &[Withdrawal] {
        &self.withdrawals
    }

    /// List an item at the current tick and return its listing ID. The
    /// seller has no reference price beyond the reservation.
    pub fn list(
        &mut self,
        seller: u32,
        ask: Price,
        reservation: Price,
    ) -> Result<u32, &'static str> {
        self.list_with_reference(seller, ask, reservation, reservation)
    }

    /// List an item whose seller resists cutting the ask below `reference`.
    pub fn list_with_reference(
        &mut self,
        seller: u32,
        ask: Price,
        reservation: Price,
        reference: Price,
    ) -> Result<u32, &'static str> {
        if reservation > ask {
            return Err("seller reservation must not exceed the ask");
        }
        let id = self.next_listing;
        self.next_listing = id.checked_add(1).ok_or("too many listings")?;
        self.listings.push(Listing {
            id,
            seller,
            initial_ask: ask,
            ask,
            reservation,
            reference,
            listed_at: self.tick,
        });
        Ok(id)
    }

    /// Add a searching buyer at the current tick who never raises their
    /// reservation. Buyer IDs must be unique among waiting buyers.
    pub fn add_buyer(&mut self, id: u32, reservation: Price) -> Result<(), &'static str> {
        self.add_buyer_with_limit(id, reservation, reservation)
    }

    /// Add a searching buyer who may raise their reservation up to `limit`.
    pub fn add_buyer_with_limit(
        &mut self,
        id: u32,
        reservation: Price,
        limit: Price,
    ) -> Result<(), &'static str> {
        if reservation > limit {
            return Err("buyer reservation must not exceed the limit");
        }
        if self.buyers.contains_key(&id) {
            return Err("buyer is already waiting");
        }
        self.buyers.insert(
            id,
            Buyer {
                id,
                reservation,
                limit,
                arrived_at: self.tick,
            },
        );
        Ok(())
    }

    /// Reset every waiting buyer's `(reservation, limit)` at once, as after a
    /// rate or income shock. All new values are checked before any is
    /// applied, so an invalid value leaves the market unchanged.
    pub fn update_buyers(
        &mut self,
        mut update: impl FnMut(&Buyer) -> (Price, Price),
    ) -> Result<(), &'static str> {
        let values: Vec<(Price, Price)> = self.buyers.values().map(&mut update).collect();
        if values
            .iter()
            .any(|&(reservation, limit)| reservation > limit)
        {
            return Err("buyer reservation must not exceed the limit");
        }
        for (buyer, (reservation, limit)) in self.buyers.values_mut().zip(values) {
            buyer.reservation = reservation;
            buyer.limit = limit;
        }
        Ok(())
    }

    /// Reset every active listing's `(ask, reservation)` at once. All new
    /// values are checked before any is applied.
    pub fn update_listings(
        &mut self,
        mut update: impl FnMut(&Listing) -> (Price, Price),
    ) -> Result<(), &'static str> {
        let values: Vec<(Price, Price)> = self.listings.iter().map(&mut update).collect();
        if values.iter().any(|&(ask, reservation)| reservation > ask) {
            return Err("seller reservation must not exceed the ask");
        }
        for (listing, (ask, reservation)) in self.listings.iter_mut().zip(values) {
            listing.ask = ask;
            listing.reservation = reservation;
        }
        Ok(())
    }

    /// Remove a waiting buyer, returning it if it was present.
    pub fn remove_buyer(&mut self, id: u32) -> Option<Buyer> {
        self.buyers.remove(&id)
    }

    /// Replace a waiting buyer's reservation and limit, for example after a
    /// change in income or credit conditions computed by a domain model.
    pub fn set_buyer_reservation(
        &mut self,
        id: u32,
        reservation: Price,
        limit: Price,
    ) -> Result<(), &'static str> {
        if reservation > limit {
            return Err("buyer reservation must not exceed the limit");
        }
        let buyer = self.buyers.get_mut(&id).ok_or("unknown buyer")?;
        buyer.reservation = reservation;
        buyer.limit = limit;
        Ok(())
    }

    /// Let the seller reset an active listing's ask and reservation.
    pub fn reprice(&mut self, id: u32, ask: Price, reservation: Price) -> Result<(), &'static str> {
        if reservation > ask {
            return Err("seller reservation must not exceed the ask");
        }
        let index = self.position(id).ok_or("unknown listing")?;
        let listing = &mut self.listings[index];
        listing.ask = ask;
        listing.reservation = reservation;
        Ok(())
    }

    /// Let the seller withdraw an active listing at the current tick.
    pub fn withdraw(&mut self, id: u32) -> Option<Withdrawal> {
        let listing = self.listings.remove(self.position(id)?);
        let withdrawal = Withdrawal {
            tick: self.tick,
            listing,
            time_on_market: self.tick - listing.listed_at,
            expired: false,
        };
        self.withdrawals.push(withdrawal);
        Some(withdrawal)
    }

    /// Process the current tick: matching, then markdowns and expirations of
    /// unsold listings, then raises by unmatched buyers. Advances the tick.
    pub fn step(&mut self) -> Result<StepReport, &'static str> {
        let tick = self.tick;
        let next = tick.checked_add(1).ok_or("tick overflow")?;
        let trades = self.match_buyers(tick);
        let (markdowns, expirations) = self.age_listings(tick, next);
        let raises = self.raise_buyers();
        self.tick = next;
        Ok(StepReport {
            tick,
            trades,
            markdowns,
            expirations,
            raises,
            active_listings: self.listings.len() as u32,
            waiting_buyers: self.buyers.len() as u32,
        })
    }

    /// Process `ticks` ticks and return their reports.
    pub fn run(&mut self, ticks: u64) -> Result<Vec<StepReport>, &'static str> {
        (0..ticks).map(|_| self.step()).collect()
    }

    fn position(&self, id: u32) -> Option<usize> {
        self.listings.binary_search_by_key(&id, |l| l.id).ok()
    }

    fn match_buyers(&mut self, tick: u64) -> u32 {
        let rule = self.config.price_rule;
        let mut order: Vec<(u64, u32)> = self
            .buyers
            .keys()
            .map(|&id| (draw(self.seed, tick, id, STREAM_ORDER), id))
            .collect();
        order.sort_unstable();
        let mut available: Vec<usize> = (0..self.listings.len()).collect();
        let mut sold = vec![false; self.listings.len()];
        let mut count = 0;
        for (_, buyer_id) in order {
            if available.is_empty() {
                break;
            }
            let buyer = self.buyers[&buyer_id];
            let n = available.len();
            let k = (self.config.search_breadth as usize).min(n);
            if k < n {
                // Partial Fisher-Yates: the first k entries become a uniform
                // sample without replacement.
                for j in 0..k {
                    let bound = (n - j) as u32;
                    let r = sample(self.seed, tick, buyer_id, STREAM_SEARCH + j as u32, bound);
                    available.swap(j, j + r as usize);
                }
            }
            // The buyer takes the lowest obtainable price; ties go to the
            // lower listing ID.
            let best = available[..k]
                .iter()
                .enumerate()
                .filter_map(|(slot, &i)| {
                    let l = &self.listings[i];
                    rule.price(l.ask, l.reservation, buyer.reservation)
                        .map(|price| (price, l.id, slot))
                })
                .min();
            let Some((price, _, slot)) = best else {
                continue;
            };
            let index = available.swap_remove(slot);
            sold[index] = true;
            let listing = self.listings[index];
            self.buyers.remove(&buyer_id);
            self.trades.push(Trade {
                tick,
                listing: listing.id,
                seller: listing.seller,
                buyer: buyer_id,
                price,
                ask: listing.ask,
                initial_ask: listing.initial_ask,
                seller_reservation: listing.reservation,
                buyer_reservation: buyer.reservation,
                listed_at: listing.listed_at,
                buyer_arrived_at: buyer.arrived_at,
                time_on_market: tick - listing.listed_at,
            });
            count += 1;
        }
        if count > 0 {
            let mut index = 0;
            self.listings.retain(|_| {
                index += 1;
                !sold[index - 1]
            });
        }
        count
    }

    fn age_listings(&mut self, tick: u64, next: u64) -> (u32, u32) {
        let config = self.config;
        let mut markdowns = 0;
        let mut expired = Vec::new();
        self.listings.retain_mut(|listing| {
            let age = next - listing.listed_at;
            if config.max_listing_age.is_some_and(|max| age >= max) {
                expired.push(Withdrawal {
                    tick,
                    listing: *listing,
                    time_on_market: age,
                    expired: true,
                });
                return false;
            }
            if age.is_multiple_of(config.markdown_interval) {
                let ask = markdown(listing, &config);
                if ask < listing.ask {
                    listing.ask = ask;
                    markdowns += 1;
                }
            }
            true
        });
        let expirations = expired.len() as u32;
        self.withdrawals.extend(expired);
        (markdowns, expirations)
    }

    fn raise_buyers(&mut self) -> u32 {
        let bps = self.config.buyer_raise_bps;
        if bps == 0 {
            return 0;
        }
        let mut raises = 0;
        for buyer in self.buyers.values_mut() {
            let raised = buyer
                .reservation
                .saturating_add(fraction(buyer.reservation, bps))
                .min(buyer.limit);
            if raised > buyer.reservation {
                buyer.reservation = raised;
                raises += 1;
            }
        }
        raises
    }
}

/// The ask after one markdown. Above the reference the seller cuts at
/// `markdown_bps` but stops at the reference; at or below it they cut at
/// `markdown_below_reference_bps`. The ask never falls below the reservation.
fn markdown(listing: &Listing, config: &MarketConfig) -> Price {
    let floor = listing.reservation;
    let ask = listing.ask;
    let anchored = config.markdown_below_reference_bps.is_some();
    let reference = listing.reference.max(floor);
    let bps = match config.markdown_below_reference_bps {
        Some(below) if ask <= reference => below,
        _ => config.markdown_bps,
    };
    let cut = ask - fraction(ask, bps);
    let stop = if anchored && ask > reference {
        reference
    } else {
        floor
    };
    cut.max(stop)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_invalid_rules_and_participants() {
        let bad = |config: MarketConfig| SearchMarket::new(config, 0).is_err();
        let base = MarketConfig::default();
        assert!(bad(MarketConfig {
            search_breadth: 0,
            ..base
        }));
        assert!(bad(MarketConfig {
            markdown_bps: 10_001,
            ..base
        }));
        assert!(bad(MarketConfig {
            markdown_below_reference_bps: Some(10_001),
            ..base
        }));
        assert!(bad(MarketConfig {
            markdown_interval: 0,
            ..base
        }));
        assert!(bad(MarketConfig {
            max_listing_age: Some(0),
            ..base
        }));
        let price_rule = PriceRule::Bargaining {
            buyer_power_bps: 10_001,
        };
        assert!(bad(MarketConfig { price_rule, ..base }));
        let mut market = SearchMarket::new(base, 0).unwrap();
        assert!(market.list(1, 99, 100).is_err());
        market.add_buyer(7, 10).unwrap();
        assert!(market.add_buyer(7, 20).is_err());
        assert!(market.add_buyer_with_limit(8, 20, 10).is_err());
        assert!(market.set_buyer_reservation(7, 30, 20).is_err());
        assert!(market.set_buyer_reservation(9, 1, 1).is_err());
        assert!(market.reprice(0, 1, 1).is_err());
    }

    #[test]
    fn cheapest_affordable_listing_sells_at_its_ask() {
        let config = MarketConfig {
            search_breadth: 10,
            ..Default::default()
        };
        let mut market = SearchMarket::new(config, 3).unwrap();
        let expensive = market.list(1, 120, 100).unwrap();
        let cheap = market.list(2, 90, 80).unwrap();
        market.add_buyer(9, 100).unwrap();
        let report = market.step().unwrap();
        assert_eq!(
            (report.trades, report.active_listings, report.waiting_buyers),
            (1, 1, 0)
        );
        let trade = market.trades()[0];
        assert_eq!(
            (trade.listing, trade.price, trade.ask, trade.time_on_market),
            (cheap, 90, 90, 0)
        );
        assert_eq!(market.listings()[0].id, expensive);
    }

    #[test]
    fn bargaining_splits_the_range_below_the_ask() {
        let rule = |bps| PriceRule::Bargaining {
            buyer_power_bps: bps,
        };
        // Range from the seller reservation 80 to min(ask 120, buyer 100).
        assert_eq!(rule(0).price(120, 80, 100), Some(100));
        assert_eq!(rule(5_000).price(120, 80, 100), Some(90));
        assert_eq!(rule(10_000).price(120, 80, 100), Some(80));
        assert_eq!(rule(2_500).price(90, 80, 100), Some(88));
        assert_eq!(rule(5_000).price(120, 80, 79), None);
        assert_eq!(PriceRule::PostedPrice.price(120, 80, 100), None);
        let config = MarketConfig {
            price_rule: rule(5_000),
            ..Default::default()
        };
        let mut market = SearchMarket::new(config, 0).unwrap();
        market.list(1, 120, 80).unwrap();
        market.add_buyer(2, 100).unwrap();
        market.step().unwrap();
        let trade = market.trades()[0];
        assert_eq!((trade.price, trade.ask), (90, 120));
    }

    #[test]
    fn markdowns_stop_at_reservation_and_listings_expire() {
        let config = MarketConfig {
            search_breadth: 1,
            markdown_bps: 1_000,
            markdown_interval: 2,
            max_listing_age: Some(5),
            ..Default::default()
        };
        let mut market = SearchMarket::new(config, 0).unwrap();
        market.list(1, 1_000, 850).unwrap();
        let asks: Vec<Price> = (0..4)
            .map(|_| {
                market.step().unwrap();
                market.listings()[0].ask
            })
            .collect();
        assert_eq!(asks, [1_000, 900, 900, 850]);
        let report = market.step().unwrap();
        assert_eq!((report.expirations, report.active_listings), (1, 0));
        let withdrawal = market.withdrawals()[0];
        assert_eq!((withdrawal.tick, withdrawal.time_on_market), (4, 5));
        assert!(withdrawal.expired);
    }

    #[test]
    fn anchored_sellers_slow_down_below_their_reference() {
        let config = MarketConfig {
            markdown_bps: 1_000,
            markdown_below_reference_bps: Some(100),
            ..Default::default()
        };
        let mut market = SearchMarket::new(config, 0).unwrap();
        market.list_with_reference(1, 1_000, 500, 950).unwrap();
        let asks: Vec<Price> = (0..4)
            .map(|_| {
                market.step().unwrap();
                market.listings()[0].ask
            })
            .collect();
        assert_eq!(asks, [950, 941, 932, 923]);
        // A seller who never cuts below the reference stays there.
        let config = MarketConfig {
            markdown_below_reference_bps: Some(0),
            ..config
        };
        let mut market = SearchMarket::new(config, 0).unwrap();
        market.list_with_reference(1, 1_000, 500, 950).unwrap();
        market.run(5).unwrap();
        assert_eq!(market.listings()[0].ask, 950);
    }

    #[test]
    fn unmatched_buyers_raise_up_to_their_limit() {
        let config = MarketConfig {
            buyer_raise_bps: 1_000,
            ..Default::default()
        };
        let mut market = SearchMarket::new(config, 0).unwrap();
        market.add_buyer_with_limit(1, 100, 125).unwrap();
        market.add_buyer(2, 100).unwrap();
        let raises: Vec<u32> = market.run(3).unwrap().iter().map(|r| r.raises).collect();
        assert_eq!(raises, [1, 1, 1]);
        assert_eq!(market.buyer(1).unwrap().reservation, 125);
        assert_eq!(market.buyer(2).unwrap().reservation, 100);
        market.list(9, 120, 120).unwrap();
        market.step().unwrap();
        assert_eq!(market.trades()[0].buyer, 1);
    }

    #[test]
    fn delayed_sale_records_time_on_market() {
        let mut market = SearchMarket::new(MarketConfig::default(), 1).unwrap();
        market.list(4, 50, 50).unwrap();
        market.run(3).unwrap();
        market.add_buyer(1, 50).unwrap();
        market.step().unwrap();
        let trade = market.trades()[0];
        assert_eq!(
            (trade.tick, trade.time_on_market, trade.buyer_arrived_at),
            (3, 3, 3)
        );
        assert!(market.withdraw(trade.listing).is_none());
    }
}
