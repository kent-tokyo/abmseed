//! Funding-rate scenarios with heterogeneous buyers.
//!
//! Credit-constrained buyers draw income and cash from quantile tables (cash
//! coupled to income) and pay at most what a [`CreditPolicy`] allows.
//! Investors pay at most the capitalized value of an item's net income at
//! the funding rate plus a premium. Each scenario is a path of the annual
//! funding rate; every tick the reservations of all waiting buyers are
//! recomputed from the current rate. Scenarios share seeds, so the reported
//! differences are paired. Nothing here is specific to one kind of asset.
//!
//! Run with `cargo run --release -p abmseed-market --example rate_shock`.
use abmseed_core::sample;
use abmseed_market::finance::{CreditPolicy, capitalized_value};
use abmseed_market::population::{IntDistribution, uniform};
use abmseed_market::scenario::{MarketSummary, Metrics, Path, Scenario, compare, run_scenarios};
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};

#[derive(Clone, Copy)]
enum Kind {
    Household { income: Price, cash: Price },
    Investor { premium_ppm: u32 },
}

/// Ticks are months. The scenario parameter is the annual rate in basis
/// points; the model converts it to ppm per tick.
const RATE: &str = "annual_rate_bps";
const BASE_BPS: u64 = 150;
const SHOCK: u64 = 24;
const TICKS: u64 = 72;
const WINDOW: std::ops::Range<u64> = 36..60;
const PATIENCE: u64 = 6;
/// Net income of an item per tick, as parts per million of its value.
const YIELD_PPM: u64 = 4_000;
const TYPICAL_VALUE: Price = 550_000;

fn per_tick_ppm(annual_bps: u64) -> u32 {
    (annual_bps * 100 / 12) as u32
}

fn reservation(kind: Kind, rate_ppm: u32) -> Price {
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
            let income = TYPICAL_VALUE * YIELD_PPM / 1_000_000;
            capitalized_value(income, rate_ppm + premium_ppm).unwrap()
        }
    }
}

fn run(scenario: &Scenario, seed: u64) -> Metrics {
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
        let rate = per_tick_ppm(scenario.value_or(RATE, tick, BASE_BPS));
        market
            .update_buyers(|b| {
                let r = reservation(kinds[b.id as usize], rate);
                (r, r)
            })
            .unwrap();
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
            market.add_buyer(id, reservation(kind, rate)).unwrap();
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
    let mut metrics = MarketSummary::window(&market, WINDOW).metrics();
    let investors = market
        .trades()
        .iter()
        .filter(|t| {
            WINDOW.contains(&t.tick) && matches!(kinds[t.buyer as usize], Kind::Investor { .. })
        })
        .count();
    metrics.insert("investor_purchases".into(), investors as f64);
    metrics
}

fn main() {
    let up = |bps: u64| Path::constant(BASE_BPS).step(SHOCK, BASE_BPS + bps);
    let scenarios = [
        Scenario::new("A unchanged").with(RATE, Path::constant(BASE_BPS)),
        Scenario::new("B +0.25pt").with(RATE, up(25)),
        Scenario::new("C +0.50pt").with(RATE, up(50)),
        Scenario::new("D +1.00pt").with(RATE, up(100)),
        Scenario::new("E +2.00pt").with(RATE, up(200)),
        Scenario::new("F +1.00pt, cut").with(RATE, up(100).ramp(SHOCK + 6, 6, BASE_BPS)),
    ];
    let seeds: Vec<u64> = (0..40).collect();
    let runs = run_scenarios(&scenarios, &seeds, run).unwrap();
    println!(
        "Months {}..{} after a rate change at month {SHOCK}; {} paired seeds, difference vs A [95% CI]",
        WINDOW.start,
        WINDOW.end,
        seeds.len()
    );
    for treatment in &runs[1..] {
        let price = compare(&runs[0], treatment, "mean_price", 1).unwrap();
        let tom = compare(&runs[0], treatment, "mean_time_on_market", 2).unwrap();
        let sales = compare(&runs[0], treatment, "sales", 3).unwrap();
        let investors = compare(&runs[0], treatment, "investor_purchases", 4).unwrap();
        println!(
            "{:<15} price {:+8.0} [{:+.0}, {:+.0}]  P(price -2% or more) {:4.0}%  time on market {:+.2}  sales {:+5.0}  investor buys {:+5.0}",
            treatment.scenario,
            price.mean_difference,
            price.lower,
            price.upper,
            100.0 * price.share_at_most(-0.02).unwrap(),
            tom.mean_difference,
            sales.mean_difference,
            investors.mean_difference,
        );
    }
}
