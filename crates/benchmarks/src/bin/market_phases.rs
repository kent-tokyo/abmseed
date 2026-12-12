//! Phase timings for the market_1M workload. See scripts/compare-market.py.
use abmseed_models::{Market, MarketStats, json};
use std::hint::black_box;
use std::time::Instant;

fn market() -> Market {
    Market::new(10_000, 500_000, 17).unwrap()
}

fn run(reference: &MarketStats) -> [u128; 4] {
    let start = Instant::now();
    let mut model = black_box(market());
    let ready = Instant::now();
    let midpoint = black_box(model.run_events(500_000).unwrap());
    let depleted = Instant::now();
    let result = black_box(model.run_events(500_000).unwrap());
    let end = Instant::now();
    assert_eq!(
        (midpoint.processed, midpoint.stock, midpoint.sold),
        (500_000, 0, 500_000)
    );
    assert_eq!(&result, reference);
    [ready - start, depleted - ready, end - depleted, end - start].map(|d| d.as_nanos())
}

fn main() {
    let reference = market().run_events(1_000_000).unwrap();
    run(&reference);
    println!("{}", json(&reference));
    for _ in 0..5 {
        println!("{:?}", run(&reference));
    }
}
