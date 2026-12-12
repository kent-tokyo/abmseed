//! A linear queue is slow but makes the time, priority and FIFO policy explicit.
use abmseed::sample;
use abmseed_models::{Event, Market, MarketStats};

fn order(seed: u64, now: u64, id: u32) -> (u64, Event) {
    (
        now + 1 + u64::from(sample(seed, now, id, 5, 32)),
        Event::Buy(id),
    )
}

#[test]
fn event_stream_and_inventory_match_reference() {
    for seed in 0..32 {
        let mut market = Market::new(24, 3, seed).unwrap();
        let mut pending: Vec<_> = (0..24).map(|id| order(seed, 0, id)).collect();
        let mut stats = MarketStats {
            stock: 3,
            ..MarketStats::default()
        };
        // Force two deliveries to tie with the first buyer and with each other.
        let first = pending.iter().map(|x| x.0).min().unwrap();
        for quantity in [2, 7] {
            market.restock(first, quantity).unwrap();
            pending.push((first, Event::Restock(quantity)));
        }
        for step in 0..500 {
            if step % 37 == 0 {
                let id = step / 37;
                assert!(market.leave(id));
                assert!(!market.leave(id));
                pending.retain(|&(_, event)| event != Event::Buy(id));
            }
            if step % 23 == 0 {
                market.restock(stats.time, 4).unwrap();
                pending.push((stats.time, Event::Restock(4)));
            }
            // min_by_key selects the first equal key. Vec::remove preserves order.
            let index = pending
                .iter()
                .enumerate()
                .min_by_key(|(_, (time, event))| (*time, matches!(event, Event::Buy(_))))
                .unwrap()
                .0;
            let (time, event) = pending.remove(index);
            assert_eq!(
                market.next_event().unwrap(),
                Some((time, event)),
                "seed={seed} step={step}"
            );
            stats.processed += 1;
            stats.time = time;
            match event {
                Event::Restock(n) => {
                    stats.stock += u64::from(n);
                    stats.supplied += u64::from(n);
                }
                Event::Buy(id) => {
                    if stats.stock == 0 {
                        stats.missed += 1;
                    } else {
                        stats.stock -= 1;
                        stats.sold += 1;
                    }
                    pending.push(order(seed, time, id));
                }
            }
            assert_eq!(
                market.run_events(0).unwrap(),
                stats,
                "seed={seed} step={step}"
            );
            assert_eq!(stats.stock + stats.sold, 3 + stats.supplied);
        }
        for id in 0..24 {
            market.leave(id);
        }
        assert_eq!(market.next_event().unwrap(), None);
    }
}
