//! Timings of `SearchMarket::step` by search breadth and market size.
use abmseed_core::sample;
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};
use std::hint::black_box;
use std::time::Instant;

/// `size` listings and `size` buyers with overlapping random prices.
fn market(size: u32, search_breadth: u32, price_rule: PriceRule) -> SearchMarket {
    let config = MarketConfig {
        search_breadth,
        price_rule,
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, 17).unwrap();
    for i in 0..size {
        let ask = 1_000 + Price::from(sample(17, 0, i, 1, 1_000));
        market.list(i, ask, ask / 2).unwrap();
        let reservation = 800 + Price::from(sample(17, 0, i, 2, 1_000));
        market.add_buyer(i, reservation).unwrap();
    }
    market
}

fn main() {
    let full = u32::pow(2, 16);
    let bargaining = PriceRule::Bargaining {
        buyer_power_bps: 5_000,
    };
    println!("case,size,trades,median_ns_per_step");
    for (name, breadth, rule, sizes) in [
        (
            "posted-full",
            full,
            PriceRule::PostedPrice,
            &[4, 16, 100, 1_000, 10_000][..],
        ),
        (
            "posted-5",
            5,
            PriceRule::PostedPrice,
            &[4, 16, 100, 1_000, 10_000][..],
        ),
        ("bargaining-full", full, bargaining, &[100, 1_000][..]),
    ] {
        for &size in sizes {
            let start = market(size, breadth, rule);
            let samples = 9;
            // Batches keep timer overhead small for tiny markets.
            let batch = (20_000 / size).max(1);
            let mut trades = 0;
            let mut times: Vec<u128> = (0..samples)
                .map(|_| {
                    let mut markets = vec![start.clone(); batch as usize];
                    let clock = Instant::now();
                    for m in &mut markets {
                        trades = black_box(m.step().unwrap()).trades;
                    }
                    clock.elapsed().as_nanos() / u128::from(batch)
                })
                .collect();
            times.sort_unstable();
            println!("{name},{size},{trades},{}", times[samples / 2]);
        }
    }
}
