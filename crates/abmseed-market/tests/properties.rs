//! Property tests for the reservation-price search market.
//!
//! Each case builds a random scenario from `draw`, so a failure is reproduced
//! with `ABMSEED_PROPERTY_SEED=<seed> ABMSEED_PROPERTY_CASE=<case>`.
//! `ABMSEED_PROPERTY_CASES` sets the number of cases (default 10000).
use std::collections::{BTreeMap, BTreeSet};

use abmseed_core::{draw, sample};
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket, Trade, Withdrawal};

#[derive(Clone, Copy, Debug)]
enum Op {
    List {
        seller: u32,
        ask: Price,
        reservation: Price,
        reference: Price,
    },
    Buyer {
        id: u32,
        reservation: Price,
        limit: Price,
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
        price_rule: if next(2) == 0 {
            PriceRule::PostedPrice
        } else {
            PriceRule::Bargaining {
                buyer_power_bps: next(10_001),
            }
        },
        markdown_below_reference_bps: match next(3) {
            0 => None,
            1 => Some(0),
            _ => Some(next(1_000)),
        },
        buyer_raise_bps: if next(2) == 0 { 0 } else { next(1_000) },
    };
    let mut buyer_id = 0;
    let mut listings = 0;
    let ticks = (0..1 + next(25))
        .map(|_| {
            let mut ops = Vec::new();
            for _ in 0..next(5) {
                let ask = 1 + Price::from(next(1_000));
                let reservation = ask - Price::from(next(ask as u32 + 1));
                ops.push(Op::List {
                    seller: next(8),
                    ask,
                    reservation,
                    reference: Price::from(next(1_100)),
                });
                listings += 1;
            }
            for _ in 0..next(5) {
                let reservation = Price::from(next(1_200));
                ops.push(Op::Buyer {
                    id: buyer_id * 7 + 3,
                    reservation,
                    limit: reservation + Price::from(next(4) * next(100)),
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
    let mut bids: BTreeMap<u32, Price> = BTreeMap::new();
    let (mut listed, mut added, mut removed) = (0usize, 0usize, 0usize);
    let full_search = s.config.search_breadth >= 1_000;
    // Prices that cannot move between ticks make leftover matches visible.
    let static_prices = s.config.markdown_bps == 0
        && s.config.markdown_below_reference_bps.unwrap_or(0) == 0
        && s.config.buyer_raise_bps == 0;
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
                    reference,
                } => {
                    let id = market
                        .list_with_reference(seller, ask, reservation, reference)
                        .unwrap();
                    asks.insert(id, ask);
                    listed += 1;
                }
                Op::Buyer {
                    id,
                    reservation,
                    limit,
                } => {
                    market.add_buyer_with_limit(id, reservation, limit).unwrap();
                    bids.insert(id, reservation);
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
        // Buyer reservations never fall and never pass the buyer's limit.
        for b in market.buyers() {
            assert!(
                bids[&b.id] <= b.reservation && b.reservation <= b.limit,
                "{b:?}"
            );
            bids.insert(b.id, b.reservation);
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
        // With full search and fixed prices, no possible match is left.
        if full_search && static_prices {
            for b in market.buyers() {
                for l in market.listings() {
                    let price = s
                        .config
                        .price_rule
                        .price(l.ask, l.reservation, b.reservation);
                    assert!(price.is_none(), "missed match {b:?} {l:?}");
                }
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
        // Individual rationality: both sides accept the price, which never
        // exceeds the ask.
        assert!(
            t.seller_reservation <= t.price && t.price <= t.buyer_reservation,
            "{t:?}"
        );
        assert!(t.price <= t.ask && t.ask <= t.initial_ask, "{t:?}");
        let rule = s.config.price_rule;
        assert_eq!(
            Some(t.price),
            rule.price(t.ask, t.seller_reservation, t.buyer_reservation)
        );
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

fn cases() -> (u64, Vec<u64>) {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_4d4b);
    let cases = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000)).collect(),
    };
    (seed, cases)
}

#[test]
fn search_market_properties() {
    let (seed, cases) = cases();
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
fn bargaining_prices_are_bounded_and_monotone() {
    let (seed, cases) = cases();
    for case in cases {
        let v = |stream| Price::from(sample(seed, case, 2, stream, 1_000));
        let (ask, seller, buyer) = (v(0), v(1), v(2));
        let seller = seller.min(ask);
        let power = sample(seed, case, 2, 3, 10_001);
        let more = power + sample(seed, case, 2, 4, 10_001 - power);
        let rule = |bps| PriceRule::Bargaining {
            buyer_power_bps: bps,
        };
        let context =
            format!("case {case}: ask {ask}, seller {seller}, buyer {buyer}, power {power}");
        let Some(price) = rule(power).price(ask, seller, buyer) else {
            // Infeasible exactly when the buyer values the item below the
            // seller, and then a posted price is infeasible too.
            assert!(buyer < seller, "{context}");
            assert_eq!(
                PriceRule::PostedPrice.price(ask, seller, buyer),
                None,
                "{context}"
            );
            continue;
        };
        assert!(seller <= price && price <= ask.min(buyer), "{context}");
        // Bargaining never charges more than the posted ask.
        if let Some(posted) = PriceRule::PostedPrice.price(ask, seller, buyer) {
            assert!(price <= posted, "{context}");
        }
        // More buyer power never raises the price.
        assert!(
            rule(more).price(ask, seller, buyer).unwrap() <= price,
            "{context}"
        );
        assert_eq!(
            rule(0).price(ask, seller, buyer),
            Some(ask.min(buyer)),
            "{context}"
        );
        assert_eq!(
            rule(10_000).price(ask, seller, buyer),
            Some(seller),
            "{context}"
        );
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

#[test]
fn bargaining_reference_trajectory_is_stable() {
    let config = MarketConfig {
        search_breadth: 3,
        markdown_bps: 300,
        markdown_below_reference_bps: Some(50),
        buyer_raise_bps: 200,
        price_rule: PriceRule::Bargaining {
            buyer_power_bps: 4_000,
        },
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, 7).unwrap();
    for i in 0..8u32 {
        let ask = 120 + Price::from(i) * 5;
        market
            .list_with_reference(i, ask, 90 + Price::from(i), 110)
            .unwrap();
    }
    for id in 0..8u32 {
        let reservation = 80 + Price::from(id) * 4;
        market
            .add_buyer_with_limit(id, reservation, reservation + 20)
            .unwrap();
    }
    market.run(6).unwrap();
    let summary: Vec<(u64, u32, u32, Price, Price)> = market
        .trades()
        .iter()
        .map(|t| (t.tick, t.listing, t.buyer, t.ask, t.price))
        .collect();
    let json = serde_json::to_string(&summary).unwrap();
    assert_eq!(json, include_str!("bargaining_reference.json").trim());
}
