//! Every short sequence of `Market` operations against a linear reference queue.
//! The same operations are model-checked in `formal/tla/EventQueue.tla`.
use abmseed_core::sample;
use abmseed_models::{Event, Market, MarketStats};

const BUYERS: u32 = 2;
const STOCK: u32 = 1;
const DEPTH: u32 = 6;

#[derive(Debug, Clone, Copy)]
enum Op {
    /// Deliver one item `after` time units from now.
    Restock {
        after: u64,
    },
    Next,
    /// `run_until(now + by)`.
    RunUntil {
        by: u64,
    },
    Leave(u32),
    /// A `run_until` before the current time, which must change nothing.
    RunIntoPast,
}

const OPS: [Op; 9] = [
    Op::Restock { after: 0 },
    Op::Restock { after: 20 },
    Op::Next,
    Op::RunUntil { by: 0 },
    Op::RunUntil { by: 9 },
    Op::RunUntil { by: 40 },
    Op::Leave(0),
    Op::Leave(1),
    Op::RunIntoPast,
];

/// Pending events in registration order.
struct Reference {
    seed: u64,
    pending: Vec<(u64, Event)>,
    stats: MarketStats,
}

impl Reference {
    fn new(seed: u64) -> Self {
        let mut reference = Self {
            seed,
            pending: Vec::new(),
            stats: MarketStats {
                stock: STOCK.into(),
                ..MarketStats::default()
            },
        };
        for id in 0..BUYERS {
            reference.reserve(id);
        }
        reference
    }
    fn reserve(&mut self, id: u32) {
        let now = self.stats.time;
        let at = now + 1 + u64::from(sample(self.seed, now, id, 5, 32));
        self.pending.push((at, Event::Buy(id)));
    }
    /// Index of the next event: earliest time, deliveries first, then FIFO.
    fn head(&self) -> Option<usize> {
        self.pending
            .iter()
            .enumerate()
            .min_by_key(|(_, (at, event))| (*at, matches!(event, Event::Buy(_))))
            .map(|(index, _)| index)
    }
    fn next(&mut self) -> Option<(u64, Event)> {
        let (time, event) = self.pending.remove(self.head()?);
        self.stats.time = time;
        self.stats.processed += 1;
        match event {
            Event::Restock(n) => {
                self.stats.stock += u64::from(n);
                self.stats.supplied += u64::from(n);
            }
            Event::Buy(id) => {
                if self.stats.stock == 0 {
                    self.stats.missed += 1;
                } else {
                    self.stats.stock -= 1;
                    self.stats.sold += 1;
                }
                self.reserve(id);
            }
        }
        Some((time, event))
    }
    fn run_until(&mut self, time: u64) {
        while self.head().is_some_and(|i| self.pending[i].0 <= time) {
            self.next();
        }
        self.stats.time = time;
    }
    fn leave(&mut self, id: u32) -> bool {
        let before = self.pending.len();
        self.pending.retain(|&(_, event)| event != Event::Buy(id));
        self.pending.len() < before
    }
}

fn check(seed: u64, ops: &[Op]) {
    let mut market = Market::new(BUYERS, STOCK, seed).unwrap();
    let mut reference = Reference::new(seed);
    for &op in ops {
        let now = reference.stats.time;
        match op {
            Op::Restock { after } => {
                market.restock(now + after, 1).unwrap();
                reference.pending.push((now + after, Event::Restock(1)));
            }
            Op::Next => assert_eq!(market.next_event().unwrap(), reference.next(), "{ops:?}"),
            Op::RunUntil { by } => {
                market.run_until(now + by).unwrap();
                reference.run_until(now + by);
            }
            Op::Leave(id) => assert_eq!(market.leave(id), reference.leave(id), "{ops:?}"),
            Op::RunIntoPast => {
                if now > 0 {
                    assert!(market.run_until(now - 1).is_err(), "{ops:?}");
                }
            }
        }
        let stats = market.run_events(0).unwrap();
        assert_eq!(stats, reference.stats, "seed={seed} {ops:?}");
        assert_eq!(
            stats.stock + stats.sold,
            u64::from(STOCK) + stats.supplied,
            "{ops:?}"
        );
    }
    // What is still queued comes out in the reference's order.
    for _ in 0..8 {
        assert_eq!(market.next_event().unwrap(), reference.next(), "{ops:?}");
    }
}

#[test]
fn all_short_operation_sequences_match_reference() {
    let n = OPS.len();
    for seed in [0, 1] {
        for code in 0..n.pow(DEPTH) {
            let mut rest = code;
            let ops: Vec<Op> = (0..DEPTH)
                .map(|_| {
                    let op = OPS[rest % n];
                    rest /= n;
                    op
                })
                .collect();
            check(seed, &ops);
        }
    }
}
