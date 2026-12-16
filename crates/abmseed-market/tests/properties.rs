//! Property tests for the reservation-price search market.
//!
//! Each case builds a random scenario from `draw`, so a failure is reproduced
//! with `ABMSEED_PROPERTY_SEED=<seed> ABMSEED_PROPERTY_CASE=<case>`.
//! `ABMSEED_PROPERTY_CASES` sets the number of cases (default 10000).
use std::collections::{BTreeMap, BTreeSet};

use abmseed_core::{draw, sample};
use abmseed_market::{MarketConfig, Price, SearchMarket, Trade, Withdrawal};

#[derive(Clone, Copy, Debug)]
enum Op {
    List {
        seller: u32,
        ask: Price,
        reservation: Price,
    },
    Buyer {
        id: u32,
        reservation: Price,
    },
    RemoveBuyer(u32),
    Withdraw(u32),
}

#[derive(Debug)]
struct Scenario {
    seed: u64,
    config: MarketConfig,
    ticks: Vec<Vec<Op>>,
}

fn env(name: &str) -> Option<u64> {
    std::env::var(name).ok().map(|v| v.parse().expect(name))
}

fn scenario(property_seed: u64, case: u64) -> Scenario {
    let mut stream = 0;
    let mut next = |bound: u32| {
        stream += 1;
        sample(property_seed, case, 0, stream, bound)
    };
    let config = MarketConfig {
        search_breadth: if next(4) == 0 { 1_000 } else { 1 + next(6) },
        markdown_bps: if next(3) == 0 { 0 } else { next(2_500) },
        markdown_interval: 1 + u64::from(next(4)),
        max_listing_age: (next(2) == 0).then(|| 1 + u64::from(next(10))),
    };
    let mut buyer_id = 0;
    let mut listings = 0;
    let ticks = (0..1 + next(25))
        .map(|_| {
            let mut ops = Vec::new();
            for _ in 0..next(5) {
                let ask = 1 + Price::from(next(1_000));
                let reservation = ask - Price::from(next(ask as u32 + 1)).min(ask);
                ops.push(Op::List {
                    seller: next(8),
                    ask,
                    reservation,
                });
                listings += 1;
            }
            for _ in 0..next(5) {
                ops.push(Op::Buyer {
                    id: buyer_id * 7 + 3,
                    reservation: Price::from(next(1_200)),
                });
                buyer_id += 1;
            }
            if buyer_id > 0 && next(6) == 0 {
                ops.push(Op::RemoveBuyer(next(buyer_id) * 7 + 3));
            }
            if listings > 0 && next(6) == 0 {
                ops.push(Op::Withdraw(next(listings)));
            }
            ops
        })
        .collect();
    let seed = draw(property_seed, case, 1, 0);
    Scenario {
        seed,
        config,
        ticks,
    }
}

struct Outcome {
    trades: Vec<Trade>,
    withdrawals: Vec<Withdrawal>,
}

/// Replay a scenario, checking per-tick invariants. `reverse_buyers` adds
/// each tick's buyers in reverse order, which must not change the outcome.
fn replay(s: &Scenario, reverse_buyers: bool) -> Outcome {
    let mut market = SearchMarket::new(s.config, s.seed).unwrap();
    let mut asks: BTreeMap<u32, Price> = BTreeMap::new();
    let (mut listed, mut added, mut removed) = (0usize, 0usize, 0usize);
    let full_search = s.config.search_breadth >= 1_000;
    for ops in &s.ticks {
        let mut buyers: Vec<Op> = ops
            .iter()
            .copied()
            .filter(|o| matches!(o, Op::Buyer { .. }))
            .collect();
        if reverse_buyers {
            buyers.reverse();
        }
        let others = ops
            .iter()
            .copied()
            .filter(|o| !matches!(o, Op::Buyer { .. }));
        let lists = others.clone().filter(|o| matches!(o, Op::List { .. }));
        let rest = others.filter(|o| !matches!(o, Op::List { .. }));
        for op in lists.chain(buyers).chain(rest) {
            match op {
                Op::List {
                    seller,
                    ask,
                    reservation,
                } => {
                    let id = market.list(seller, ask, reservation).unwrap();
                    asks.insert(id, ask);
                    listed += 1;
                }
                Op::Buyer { id, reservation } => {
                    market.add_buyer(id, reservation).unwrap();
                    added += 1;
                }
                Op::RemoveBuyer(id) => removed += usize::from(market.remove_buyer(id).is_some()),
                Op::Withdraw(id) => {
                    market.withdraw(id);
                }
            }
        }
        let report = market.step().unwrap();
        // Asks never rise and never fall below the seller reservation.
        for l in market.listings() {
            assert!(l.reservation <= l.ask && l.ask <= asks[&l.id], "{l:?}");
            asks.insert(l.id, l.ask);
        }
        // Conservation of listings and buyers.
        assert_eq!(
            listed,
            market.trades().len() + market.withdrawals().len() + market.listings().len()
        );
        assert_eq!(
            added,
            market.trades().len() + removed + market.buyers().len()
        );
        assert_eq!(report.active_listings as usize, market.listings().len());
        assert_eq!(report.waiting_buyers as usize, market.buyers().len());
        // With full search and no markdown, no profitable match is left.
        if full_search && s.config.markdown_bps == 0 {
            let cheapest = market.listings().iter().map(|l| l.ask).min();
            for b in market.buyers() {
                assert!(
                    cheapest.is_none_or(|ask| ask > b.reservation),
                    "missed match for {b:?}"
                );
            }
        }
    }
    Outcome {
        trades: market.trades().to_vec(),
        withdrawals: market.withdrawals().to_vec(),
    }
}

fn check(s: &Scenario) {
    let outcome = replay(s, false);
    let mut listings = BTreeSet::new();
    let mut buyers = BTreeSet::new();
    for t in &outcome.trades {
        // Individual rationality: both sides accept the price.
        assert!(
            t.seller_reservation <= t.price && t.price <= t.buyer_reservation,
            "{t:?}"
        );
        assert!(t.price <= t.initial_ask, "{t:?}");
        assert_eq!(t.time_on_market, t.tick - t.listed_at);
        assert!(t.buyer_arrived_at <= t.tick);
        if let Some(max) = s.config.max_listing_age {
            assert!(t.time_on_market < max, "{t:?}");
        }
        assert!(listings.insert(t.listing), "listing sold twice: {t:?}");
        assert!(buyers.insert(t.buyer), "buyer bought twice: {t:?}");
    }
    for w in &outcome.withdrawals {
        assert!(listings.insert(w.listing.id), "listing left twice: {w:?}");
        assert_eq!(
            w.time_on_market,
            w.tick + u64::from(w.expired) - w.listing.listed_at
        );
        if w.expired {
            assert_eq!(Some(w.time_on_market), s.config.max_listing_age);
        }
    }
    // Reproducibility, independent of buyer insertion order.
    for reverse in [false, true] {
        let again = replay(s, reverse);
        assert_eq!(outcome.trades, again.trades);
        assert_eq!(outcome.withdrawals, again.withdrawals);
    }
}

#[test]
fn search_market_properties() {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_4d4b);
    let cases: Vec<u64> = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000)).collect(),
    };
    for case in cases {
        let s = scenario(seed, case);
        let result = std::panic::catch_unwind(|| check(&s));
        if let Err(panic) = result {
            eprintln!(
                "reproduce: ABMSEED_PROPERTY_SEED={seed} ABMSEED_PROPERTY_CASE={case}\n{s:?}"
            );
            std::panic::resume_unwind(panic);
        }
    }
}

#[test]
fn reference_trajectory_is_stable() {
    // Pins the random stream: changing it changes every published result.
    let config = MarketConfig {
        search_breadth: 2,
        markdown_bps: 500,
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, 42).unwrap();
    for i in 0..6 {
        market.list(i, 100 + Price::from(i) * 10, 90).unwrap();
    }
    for id in 0..6 {
        market.add_buyer(id, 95 + Price::from(id) * 5).unwrap();
    }
    market.run(4).unwrap();
    let summary: Vec<(u64, u32, u32, Price)> = market
        .trades()
        .iter()
        .map(|t| (t.tick, t.listing, t.buyer, t.price))
        .collect();
    let json = serde_json::to_string(&summary).unwrap();
    assert_eq!(json, include_str!("market_reference.json").trim());
}
