//! Heterogeneous buyers and a funding-rate shock.
//!
//! Credit-constrained buyers draw income and cash from quantile tables (cash
//! coupled to income) and pay at most what a [`CreditPolicy`] allows.
//! Investors pay at most the capitalized value of an item's net income at
//! their funding rate plus a premium. At tick 24 the funding rate rises; the
//! reservation prices of waiting buyers are recomputed through
//! `set_buyer_reservation`. Nothing here is specific to one kind of asset.
//!
//! Run with `cargo run -p abmseed-market --example rate_shock`.
use abmseed_core::sample;
use abmseed_market::finance::{CreditPolicy, capitalized_value};
use abmseed_market::population::{IntDistribution, uniform};
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};

#[derive(Clone, Copy)]
enum Kind {
    Household { income: Price, cash: Price },
    Investor { premium_ppm: u32 },
}

const SHOCK_TICK: u64 = 24;
const TICKS: u64 = 48;
const PATIENCE: u64 = 6;
/// Net income of an item per tick, as parts per million of its value.
const YIELD_PPM: u64 = 4_000;

fn reservation(kind: Kind, rate_ppm: u32, typical_value: Price) -> Price {
    match kind {
        Kind::Household { income, cash } => CreditPolicy {
            rate_ppm,
            periods: 420,
            max_payment_share_bps: 2_500,
            max_loan_to_value_bps: 9_000,
        }
        .max_price(cash, income)
        .unwrap(),
        Kind::Investor { premium_ppm } => {
            let income = typical_value * YIELD_PPM / 1_000_000;
            capitalized_value(income, rate_ppm + premium_ppm).unwrap()
        }
    }
}

fn simulate(label: &str, increase_ppm: u32) {
    let seed = 7;
    let base_rate = 1_250; // per tick
    let income = IntDistribution::Quantiles {
        values: vec![3_000, 5_000, 6_400, 8_000, 11_000, 18_000],
    };
    let cash = IntDistribution::Quantiles {
        values: vec![0, 20_000, 60_000, 120_000, 250_000, 800_000],
    };
    let value = IntDistribution::Uniform {
        min: 400_000,
        max: 700_000,
    };
    let config = MarketConfig {
        search_breadth: 6,
        markdown_bps: 150,
        max_listing_age: Some(18),
        price_rule: PriceRule::Bargaining {
            buyer_power_bps: 3_000,
        },
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, seed).unwrap();
    let mut kinds: Vec<Kind> = Vec::new();
    let mut listing = 0;
    for tick in 0..TICKS {
        let rate = if tick < SHOCK_TICK {
            base_rate
        } else {
            base_rate + increase_ppm
        };
        if tick == SHOCK_TICK {
            let waiting: Vec<_> = market.buyers().map(|b| b.id).collect();
            for id in waiting {
                let r = reservation(kinds[id as usize], rate, 550_000);
                market.set_buyer_reservation(id, r, r).unwrap();
            }
        }
        for _ in 0..24 {
            let v = value.sample(seed, listing, 1);
            market.list(listing, v * 105 / 100, v * 93 / 100).unwrap();
            listing += 1;
        }
        for _ in 0..24 {
            let id = kinds.len() as u32;
            let kind = if sample(seed, 0, id, 9, 5) == 0 {
                Kind::Investor {
                    premium_ppm: 1_500 + sample(seed, 0, id, 10, 2_000),
                }
            } else {
                // Shared draw: richer households also hold more cash.
                let u = uniform(seed, id, 2);
                Kind::Household {
                    income: income.at(u),
                    cash: cash.at(u),
                }
            };
            kinds.push(kind);
            let r = reservation(kind, rate, 550_000);
            market.add_buyer(id, r).unwrap();
        }
        let leaving: Vec<_> = market
            .buyers()
            .filter(|b| b.arrived_at + PATIENCE <= tick)
            .map(|b| b.id)
            .collect();
        for id in leaving {
            market.remove_buyer(id);
        }
        market.step().unwrap();
    }
    println!("{label}");
    for (name, range) in [
        ("before", 12..SHOCK_TICK),
        ("after", SHOCK_TICK + 12..SHOCK_TICK + 24),
    ] {
        let trades: Vec<_> = market
            .trades()
            .iter()
            .filter(|t| range.contains(&t.tick))
            .collect();
        let n = trades.len().max(1) as f64;
        let price = trades.iter().map(|t| t.price as f64).sum::<f64>() / n;
        let tom = trades.iter().map(|t| t.time_on_market as f64).sum::<f64>() / n;
        let investors = trades
            .iter()
            .filter(|t| matches!(kinds[t.buyer as usize], Kind::Investor { .. }))
            .count();
        println!(
            "  {name:>6}: {:>4} sales/12 ticks, mean price {price:>9.0}, time on market {tom:4.2}, investor share {:4.1}%",
            trades.len(),
            100.0 * investors as f64 / n
        );
    }
}

fn main() {
    simulate("no change", 0);
    simulate("funding rate +250 ppm per tick", 250);
    simulate("funding rate +750 ppm per tick", 750);
}
