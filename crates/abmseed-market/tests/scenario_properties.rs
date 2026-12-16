//! Property tests for scenario paths, summaries, and comparisons.
//!
//! Reproduce a failure with `ABMSEED_PROPERTY_SEED=<seed>
//! ABMSEED_PROPERTY_CASE=<case>`; `ABMSEED_PROPERTY_CASES` sets the number of
//! cases (default 10000; the market-based tests run a tenth as many).
use abmseed_core::sample;
use abmseed_market::scenario::{MarketSummary, Metrics, Path, Scenario, compare, run_scenarios};
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};

fn env(name: &str) -> Option<u64> {
    std::env::var(name).ok().map(|v| v.parse().expect(name))
}

fn for_cases(divisor: u64, check: impl Fn(&mut dyn FnMut(u32) -> u32, u64)) {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_5ce7);
    let cases: Vec<u64> = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000) / divisor).collect(),
    };
    for case in cases {
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let mut stream = 0;
            let mut next = |bound: u32| {
                stream += 1;
                sample(seed, case, 0, stream, bound)
            };
            check(&mut next, case);
        }));
        if let Err(panic) = result {
            eprintln!("reproduce: ABMSEED_PROPERTY_SEED={seed} ABMSEED_PROPERTY_CASE={case}");
            std::panic::resume_unwind(panic);
        }
    }
}

#[test]
fn paths_hit_targets_and_ramp_monotonically() {
    for_cases(1, |next, _| {
        let mut path = Path::constant(u64::from(next(1 << 30)));
        let mut at = u64::from(next(20));
        for _ in 0..next(6) {
            let ramp = if next(2) == 0 {
                0
            } else {
                u64::from(1 + next(12))
            };
            path = path.ramp(at, ramp, u64::from(next(1 << 30)));
            at += ramp + 1 + u64::from(next(10));
        }
        path.validate().unwrap();
        let first = path.changes.first().map_or(u64::MAX, |c| c.at);
        for t in 0..first.min(40) {
            assert_eq!(path.value_at(t), path.initial);
        }
        let mut previous = path.initial;
        for (i, change) in path.changes.iter().enumerate() {
            let end = change.at + change.ramp;
            assert_eq!(path.value_at(end), change.value);
            let (lo, hi) = (previous.min(change.value), previous.max(change.value));
            let mut last = previous;
            for t in change.at..=end {
                let v = path.value_at(t);
                assert!((lo..=hi).contains(&v), "ramp leaves its range at {t}");
                // Moves only toward the target.
                if change.value >= previous {
                    assert!(v >= last);
                } else {
                    assert!(v <= last);
                }
                last = v;
            }
            let next_at = path.changes.get(i + 1).map_or(end + 5, |c| c.at);
            for t in end..next_at {
                assert_eq!(path.value_at(t), change.value);
            }
            previous = change.value;
        }
    });
}

fn random_market(next: &mut dyn FnMut(u32) -> u32, seed: u64) -> SearchMarket {
    let config = MarketConfig {
        search_breadth: 1 + next(6),
        markdown_bps: next(1_000),
        max_listing_age: (next(2) == 0).then(|| 1 + u64::from(next(8))),
        price_rule: if next(2) == 0 {
            PriceRule::PostedPrice
        } else {
            PriceRule::Bargaining {
                buyer_power_bps: next(10_001),
            }
        },
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, seed).unwrap();
    let mut buyer = 0;
    for _ in 0..1 + next(20) {
        for _ in 0..next(5) {
            let ask = 1 + Price::from(next(1_000));
            market
                .list(next(5), ask, ask - Price::from(next(ask as u32)))
                .unwrap();
        }
        for _ in 0..next(5) {
            market.add_buyer(buyer, Price::from(next(1_200))).unwrap();
            buyer += 1;
        }
        market.step().unwrap();
    }
    market
}

#[test]
fn summaries_agree_with_the_trade_log() {
    for_cases(10, |next, case| {
        let market = random_market(next, case);
        let start = u64::from(next(10));
        let window = start..start + u64::from(next(15));
        let s = MarketSummary::window(&market, window.clone());
        let trades: Vec<_> = market
            .trades()
            .iter()
            .filter(|t| window.contains(&t.tick))
            .collect();
        assert_eq!(s.sales as usize, trades.len());
        assert_eq!(s.ticks, window.end - window.start);
        if let (Some(lo), Some(hi)) = (
            trades.iter().map(|t| t.price).min(),
            trades.iter().map(|t| t.price).max(),
        ) {
            for v in [s.mean_price.unwrap(), s.median_price.unwrap()] {
                assert!(lo as f64 <= v && v <= hi as f64);
            }
            assert!(s.mean_sale_to_initial_ask.unwrap() <= s.mean_sale_to_ask.unwrap() + 1e-12);
            assert!(s.mean_sale_to_ask.unwrap() <= 1.0 + 1e-12);
            assert!((0.0..=1.0).contains(&s.marked_down_share.unwrap()));
        } else {
            assert_eq!(
                (s.mean_price, s.median_price, s.mean_time_on_market),
                (None, None, None)
            );
        }
        let left = market
            .withdrawals()
            .iter()
            .filter(|w| window.contains(&w.tick))
            .count() as u64;
        assert_eq!(s.expirations + s.withdrawals, left);
        assert_eq!(s.active_listings as usize, market.listings().len());
    });
}

#[test]
fn bulk_updates_are_all_or_nothing() {
    for_cases(10, |next, case| {
        let mut market = random_market(next, case);
        let before = (
            market.buyers().copied().collect::<Vec<_>>(),
            market.listings().to_vec(),
        );
        let bad = next(market.buyers().len() as u32 + 1);
        let mut i = 0;
        let result = market.update_buyers(|b| {
            i += 1;
            if i == bad {
                (b.limit + 1, b.limit)
            } else {
                (b.reservation / 2, b.limit)
            }
        });
        assert_eq!(result.is_err(), bad > 0);
        if result.is_err() {
            assert_eq!(market.buyers().copied().collect::<Vec<_>>(), before.0);
        } else {
            assert!(
                market
                    .buyers()
                    .zip(&before.0)
                    .all(|(b, old)| b.reservation == old.reservation / 2)
            );
        }
        assert!(
            market.update_listings(|l| (l.reservation, l.ask)).is_err()
                || market.listings().iter().all(|l| l.ask == l.reservation)
        );
        market
            .update_listings(|l| (l.ask, l.reservation / 2))
            .unwrap();
        assert!(
            market
                .listings()
                .iter()
                .zip(&before.1)
                .all(|(l, old)| l.reservation == old.reservation / 2)
        );
    });
}

#[test]
fn scenario_runs_are_paired_and_reproducible() {
    for_cases(10, |next, case| {
        let shock = u64::from(next(500));
        let scenarios = [
            Scenario::new("base").with("demand", Path::constant(1_000)),
            Scenario::new("shock").with("demand", Path::constant(1_000).step(5, 1_000 - shock)),
        ];
        let seeds: Vec<u64> = (0..1 + next(6))
            .map(|i| case * 100 + u64::from(i))
            .collect();
        let run = |s: &Scenario, seed: u64| {
            let mut market = SearchMarket::new(MarketConfig::default(), seed).unwrap();
            for tick in 0..10u32 {
                let demand = s.value_or("demand", u64::from(tick), 1_000);
                for i in 0..4 {
                    let value = 500 + Price::from(sample(seed, u64::from(tick), i, 1, 500));
                    market.list(i, value, value * 9 / 10).unwrap();
                    let budget = 500 + Price::from(sample(seed, u64::from(tick), i, 2, 500));
                    market
                        .add_buyer(tick * 4 + i, budget * demand / 1_000)
                        .unwrap();
                }
                market.step().unwrap();
            }
            MarketSummary::window(&market, 0..10).metrics()
        };
        let runs = run_scenarios(&scenarios, &seeds, run).unwrap();
        assert_eq!(runs, run_scenarios(&scenarios, &seeds, run).unwrap());
        for (scenario, result) in scenarios.iter().zip(&runs) {
            for (seed, metrics) in seeds.iter().zip(&result.metrics) {
                assert_eq!(metrics, &run(scenario, *seed));
            }
        }
        for metric in ["sales", "mean_price", "mean_time_on_market"] {
            let Ok(c) = compare(&runs[0], &runs[1], metric, case) else {
                continue;
            };
            assert!(
                c.lower <= c.mean_difference + 1e-9 && c.mean_difference <= c.upper + 1e-9,
                "{c:?}"
            );
            let reverse = compare(&runs[1], &runs[0], metric, case).unwrap();
            assert!((reverse.mean_difference + c.mean_difference).abs() < 1e-9);
            assert_eq!(
                c.share_at_most(f64::INFINITY),
                (!c.relative_changes.is_empty()).then_some(1.0)
            );
            let same = compare(&runs[0], &runs[0], metric, case).unwrap();
            assert_eq!(
                (same.mean_difference, same.lower, same.upper),
                (0.0, 0.0, 0.0)
            );
        }
        let other = run_scenarios(&scenarios[..1], &[seeds[0] + 1], |_, _| Metrics::new()).unwrap();
        assert!(compare(&runs[0], &other[0], "sales", 0).is_err());
        if shock == 0 {
            assert_eq!(runs[0].metrics, runs[1].metrics);
        }
    });
}
