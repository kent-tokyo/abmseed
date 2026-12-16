//! Compare time on market and sale-to-list ratios before and after buyers'
//! reservation prices fall by 10 percent, under three seller and pricing
//! behaviours. Nothing here is domain specific: the items could be cars,
//! jobs, or homes.
//!
//! Run with `cargo run -p abmseed-market --example demand_shock`.
use abmseed_core::sample;
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket, Trade};

fn summarize(label: &str, trades: &[&Trade]) {
    let n = trades.len().max(1) as f64;
    let tom = trades.iter().map(|t| t.time_on_market as f64).sum::<f64>() / n;
    let ratio = |f: fn(&Trade) -> Price| {
        trades
            .iter()
            .map(|t| t.price as f64 / f(t) as f64)
            .sum::<f64>()
            / n
    };
    println!(
        "  {label:>6}: {:>4} sales, time on market {tom:5.2}, sale/initial ask {:.3}, sale/ask {:.3}",
        trades.len(),
        ratio(|t| t.initial_ask),
        ratio(|t| t.ask),
    );
}

fn simulate(name: &str, config: MarketConfig) {
    let seed = 2026;
    let mut market = SearchMarket::new(config, seed).unwrap();
    let mut buyer = 0;
    for tick in 0..60u64 {
        let demand = if tick < 30 { 1.0 } else { 0.9 };
        for i in 0..10 {
            let value = 900 + Price::from(sample(seed, tick, i, 1, 200));
            // Sellers anchor on a reference price just above the value.
            let reference = value * 102 / 100;
            market
                .list_with_reference(i, value * 11 / 10, value * 95 / 100, reference)
                .unwrap();
            let budget = 900 + Price::from(sample(seed, tick, i, 2, 250));
            let reservation = (budget as f64 * demand) as Price;
            market
                .add_buyer_with_limit(buyer, reservation, reservation * 103 / 100)
                .unwrap();
            buyer += 1;
        }
        market.step().unwrap();
    }
    let (before, after): (Vec<&Trade>, Vec<&Trade>) =
        market.trades().iter().partition(|t| t.tick < 30);
    let expired = market.withdrawals().iter().filter(|w| w.expired).count();
    println!("{name} (expired listings: {expired})");
    summarize("before", &before);
    summarize("after", &after);
}

fn main() {
    let posted = MarketConfig {
        search_breadth: 4,
        markdown_bps: 200,
        markdown_interval: 2,
        max_listing_age: Some(24),
        ..Default::default()
    };
    simulate("posted price", posted);
    let bargaining = MarketConfig {
        price_rule: PriceRule::Bargaining {
            buyer_power_bps: 5_000,
        },
        buyer_raise_bps: 50,
        ..posted
    };
    simulate("bargaining", bargaining);
    let anchored = MarketConfig {
        markdown_below_reference_bps: Some(25),
        ..bargaining
    };
    simulate("bargaining + anchored sellers", anchored);
}
