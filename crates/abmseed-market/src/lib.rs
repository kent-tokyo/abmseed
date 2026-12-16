//! General-purpose, reproducible market engine for abmseed.
//!
//! [`SearchMarket`] is a decentralized search-and-matching market for
//! indivisible items. Sellers post listings with an asking price and a
//! private reservation price (the lowest price they accept). Buyers carry a
//! private reservation price (the highest price they pay) and unit demand.
//! Each tick, buyers visit a bounded random sample of listings in a
//! reproducible random order and buy the cheapest affordable one. Unsold
//! listings then age, may be marked down toward their reservation price, and
//! may be withdrawn after a maximum time on market.
//!
//! The engine is domain-neutral: it knows nothing about housing, labour,
//! goods, or finance. Domain models build on it by choosing who lists, who
//! searches, and with which reservation prices. See
//! `docs/market-engine.md` for the design and the roadmap of later phases.
//!
//! Prices are integers in the smallest currency unit, so every run is exact
//! and identical on native and wasm32 targets. Randomness comes only from
//! [`abmseed_core::draw`] keyed by seed, tick, buyer ID, and stream, so a
//! run depends on the seed and the inputs but not on the order in which
//! buyers were added.
#![forbid(unsafe_code)]

use std::collections::BTreeMap;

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
const BASIS_POINTS: u128 = 10_000;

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
}

impl Default for MarketConfig {
    fn default() -> Self {
        Self {
            search_breadth: 5,
            markdown_bps: 0,
            markdown_interval: 1,
            max_listing_age: None,
        }
    }
}

impl MarketConfig {
    /// Check the rules before a market uses them.
    pub fn validate(&self) -> Result<(), &'static str> {
        if self.search_breadth == 0 || self.search_breadth > MAX_SEARCH_BREADTH {
            return Err("search breadth must be in 1..=65536");
        }
        if u128::from(self.markdown_bps) > BASIS_POINTS {
            return Err("markdown must not exceed 10000 basis points");
        }
        if self.markdown_interval == 0 {
            return Err("markdown interval must be positive");
        }
        if self.max_listing_age == Some(0) {
            return Err("maximum listing age must be positive");
        }
        Ok(())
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
    /// Tick at which the item was listed.
    pub listed_at: u64,
}

/// A buyer with unit demand.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Buyer {
    pub id: u32,
    /// Highest price the buyer pays.
    pub reservation: Price,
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
    /// Transaction price; in this posted-price phase it equals the ask.
    pub price: Price,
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

    /// List an item at the current tick and return its listing ID.
    pub fn list(
        &mut self,
        seller: u32,
        ask: Price,
        reservation: Price,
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
            listed_at: self.tick,
        });
        Ok(id)
    }

    /// Add a searching buyer at the current tick. Buyer IDs must be unique
    /// among waiting buyers.
    pub fn add_buyer(&mut self, id: u32, reservation: Price) -> Result<(), &'static str> {
        if self.buyers.contains_key(&id) {
            return Err("buyer is already waiting");
        }
        self.buyers.insert(
            id,
            Buyer {
                id,
                reservation,
                arrived_at: self.tick,
            },
        );
        Ok(())
    }

    /// Remove a waiting buyer, returning it if it was present.
    pub fn remove_buyer(&mut self, id: u32) -> Option<Buyer> {
        self.buyers.remove(&id)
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
    /// unsold listings. Advances the tick by one.
    pub fn step(&mut self) -> Result<StepReport, &'static str> {
        let tick = self.tick;
        let next = tick.checked_add(1).ok_or("tick overflow")?;
        let trades = self.match_buyers(tick);
        let (markdowns, expirations) = self.age_listings(tick, next);
        self.tick = next;
        Ok(StepReport {
            tick,
            trades,
            markdowns,
            expirations,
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
            let best = available[..k]
                .iter()
                .enumerate()
                .filter(|&(_, &i)| self.listings[i].ask <= buyer.reservation)
                .min_by_key(|&(_, &i)| (self.listings[i].ask, self.listings[i].id))
                .map(|(slot, _)| slot);
            let Some(slot) = best else { continue };
            let index = available.swap_remove(slot);
            sold[index] = true;
            let listing = self.listings[index];
            self.buyers.remove(&buyer_id);
            self.trades.push(Trade {
                tick,
                listing: listing.id,
                seller: listing.seller,
                buyer: buyer_id,
                price: listing.ask,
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
            if config.markdown_bps > 0 && age.is_multiple_of(config.markdown_interval) {
                let cut = u128::from(listing.ask) * u128::from(config.markdown_bps) / BASIS_POINTS;
                let ask = listing.ask - cut as Price;
                let ask = ask.max(listing.reservation);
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
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_invalid_rules_and_listings() {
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
            markdown_interval: 0,
            ..base
        }));
        assert!(bad(MarketConfig {
            max_listing_age: Some(0),
            ..base
        }));
        let mut market = SearchMarket::new(base, 0).unwrap();
        assert!(market.list(1, 99, 100).is_err());
        market.add_buyer(7, 10).unwrap();
        assert!(market.add_buyer(7, 20).is_err());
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
            (trade.listing, trade.price, trade.time_on_market),
            (cheap, 90, 0)
        );
        assert_eq!(market.listings()[0].id, expensive);
    }

    #[test]
    fn markdowns_stop_at_reservation_and_listings_expire() {
        let config = MarketConfig {
            search_breadth: 1,
            markdown_bps: 1_000,
            markdown_interval: 2,
            max_listing_age: Some(5),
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
