//! Compare time on market and sale-to-list ratios before and after buyers'
//! reservation prices fall by 10 percent. Nothing here is domain specific:
//! the items could be cars, jobs, or homes.
//!
//! Run with `cargo run -p abmseed-market --example demand_shock`.
use abmseed_core::sample;
use abmseed_market::{MarketConfig, Price, SearchMarket, Trade};

fn summarize(label: &str, trades: &[&Trade]) {
    let n = trades.len().max(1) as f64;
    let tom = trades.iter().map(|t| t.time_on_market as f64).sum::<f64>() / n;
    let ratio = trades
        .iter()
        .map(|t| t.price as f64 / t.initial_ask as f64)
        .sum::<f64>()
        / n;
    println!(
        "{label:>7}: {:>4} sales, mean time on market {tom:5.2} ticks, mean sale/list {ratio:.3}",
        trades.len()
    );
}

fn main() {
    let config = MarketConfig {
        search_breadth: 4,
        markdown_bps: 200,
        markdown_interval: 2,
        max_listing_age: Some(24),
    };
    let seed = 2026;
    let mut market = SearchMarket::new(config, seed).unwrap();
    let mut buyer = 0;
    for tick in 0..60u64 {
        let demand = if tick < 30 { 1.0 } else { 0.9 };
        for i in 0..10 {
            let value = 900 + Price::from(sample(seed, tick, i, 1, 200));
            market.list(i, value * 11 / 10, value * 95 / 100).unwrap();
            let budget = 900 + Price::from(sample(seed, tick, i, 2, 250));
            market
                .add_buyer(buyer, (budget as f64 * demand) as Price)
                .unwrap();
            buyer += 1;
        }
        market.step().unwrap();
    }
    let (before, after): (Vec<&Trade>, Vec<&Trade>) =
        market.trades().iter().partition(|t| t.tick < 30);
    summarize("before", &before);
    summarize("after", &after);
    println!(
        "active listings {}, expired {}",
        market.listings().len(),
        market.withdrawals().iter().filter(|w| w.expired).count()
    );
}
