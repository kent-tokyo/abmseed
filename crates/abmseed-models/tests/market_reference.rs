//! A linear queue is slow but makes the time, priority and FIFO policy explicit.
use abmseed_core::sample;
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

fn tied_market(seed: u64) -> Market {
    let mut market = Market::new(24, 3, seed).unwrap();
    let first = (0..24).map(|id| order(seed, 0, id).0).min().unwrap();
    // Deliveries tie with purchases at the first purchase time and two later instants.
    for (time, quantity) in [(first, 2), (first, 7), (first + 5, 1), (first + 9, 4)] {
        market.restock(time, quantity).unwrap();
    }
    market.leave(5);
    market
}

/// Stats after replaying the reference trace up to and including `cutoff`.
fn replay(trace: &[(u64, Event)], cutoff: u64) -> MarketStats {
    let mut stats = MarketStats {
        stock: 3,
        ..MarketStats::default()
    };
    for &(time, event) in trace.iter().take_while(|(time, _)| *time <= cutoff) {
        stats.processed += 1;
        stats.time = time;
        match event {
            Event::Restock(n) => {
                stats.stock += u64::from(n);
                stats.supplied += u64::from(n);
            }
            Event::Buy(_) if stats.stock == 0 => stats.missed += 1,
            Event::Buy(_) => {
                stats.stock -= 1;
                stats.sold += 1;
            }
        }
    }
    stats.time = cutoff;
    stats
}

#[test]
fn run_until_matches_reference_trace_at_cutoffs() {
    for seed in 0..32 {
        let mut reference = tied_market(seed);
        let trace: Vec<_> = (0..1200)
            .map(|_| reference.next_event().unwrap().unwrap())
            .collect();
        let first = trace[0].0;
        let last = trace[600].0;
        // Cutoffs on delivery/purchase ties, between events and far into the run.
        let cutoffs = [
            0,
            first - 1,
            first,
            first + 5,
            first + 9,
            first + 10,
            77,
            150,
            last,
        ];
        let mut incremental = tied_market(seed);
        let mut previous = 0;
        for cutoff in cutoffs {
            let expected = replay(&trace, cutoff);
            let done = expected.processed as usize;
            assert!(trace[..done].iter().all(|(time, _)| *time <= cutoff));
            assert!(trace[done].0 > cutoff, "seed={seed} cutoff={cutoff}");
            if cutoff >= previous {
                assert_eq!(incremental.run_until(cutoff).unwrap(), expected);
                assert_eq!(incremental.run_until(cutoff).unwrap(), expected);
                previous = cutoff;
            }
            let mut fresh = tied_market(seed);
            assert_eq!(fresh.run_until(cutoff).unwrap(), expected, "seed={seed}");
            assert_eq!(fresh.time(), cutoff);
            for &(time, event) in &trace[done..done + 100] {
                assert_eq!(fresh.next_event().unwrap(), Some((time, event)));
            }
        }
        assert!(incremental.run_until(previous - 1).is_err());
        assert_eq!(
            incremental.run_until(previous).unwrap(),
            replay(&trace, previous)
        );
        let done = replay(&trace, previous).processed as usize;
        for &(time, event) in &trace[done..] {
            assert_eq!(incremental.next_event().unwrap(), Some((time, event)));
        }
    }
}

#[test]
fn run_until_leaves_run_events_unchanged() {
    let mut a = tied_market(3);
    let mut b = tied_market(3);
    let stats = a.run_events(250).unwrap();
    let mut boundary = b.run_until(stats.time - 1).unwrap();
    let events = (stats.processed - boundary.processed) as u32;
    boundary = b.run_events(events).unwrap();
    assert_eq!(boundary, stats);
    assert_eq!(a.run_events(250).unwrap(), b.run_events(250).unwrap());
}
