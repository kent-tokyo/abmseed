//! Compare recurring buyer events and incoming inventory, with optional withdrawals.
#[cfg(feature = "parallel-comparison")]
fn main() -> std::process::ExitCode {
    eprintln!("market ordering requires the serial scheduler");
    std::process::ExitCode::FAILURE
}

#[cfg(not(feature = "parallel-comparison"))]
fn main() {
    serial::run();
}

#[cfg(not(feature = "parallel-comparison"))]
mod serial {
    use abmseed::sample;
    use abmseed_models::{Event, Market, MarketStats};
    use krabmaga::engine::{agent::Agent, agentimpl::AgentImpl, schedule::Schedule, state::State};
    use std::{any::Any, hint::black_box, time::Instant};

    const BUYERS: u32 = 10_000;
    const INITIAL: u32 = 500_000;
    const LIMIT: u32 = 1_000_000;
    const SEED: u64 = 17;
    const RESTOCKS: [(u64, u32); 3] = [(32, 7500), (650, 10000), (1100, 15000)];

    #[derive(Clone)]
    struct Entry {
        time: u64,
        event: Event,
    }

    #[derive(Default)]
    struct MarketState {
        stats: MarketStats,
        serial: i32,
        deferred: Vec<Entry>,
        trace: Option<Vec<(u64, Event)>>,
    }

    impl MarketState {
        fn schedule(&mut self, queue: &mut Schedule, entry: Entry) {
            let (id, order) = match entry.event {
                Event::Buy(id) => (id, self.serial),
                Event::Restock(_) => (BUYERS + self.serial as u32, self.serial - 2_000_000),
            };
            let time = entry.time as f32;
            self.serial += 1;
            queue.schedule_once(AgentImpl::new(Box::new(entry), id), time, order);
        }
    }

    fn next_order(now: u64, id: u32) -> Entry {
        Entry {
            time: now + 1 + u64::from(sample(SEED, now, id, 5, 32)),
            event: Event::Buy(id),
        }
    }

    impl Agent for Entry {
        fn step(&mut self, state: &mut dyn State) {
            let state = state.as_any_mut().downcast_mut::<MarketState>().unwrap();
            if state.stats.processed >= u64::from(LIMIT) {
                return;
            }
            let stats = &mut state.stats;
            stats.time = self.time;
            stats.processed += 1;
            if let Some(trace) = &mut state.trace {
                trace.push((self.time, self.event));
            }
            match self.event {
                Event::Restock(quantity) => {
                    stats.stock += u64::from(quantity);
                    stats.supplied += u64::from(quantity);
                }
                Event::Buy(id) => {
                    if stats.stock == 0 {
                        stats.missed += 1;
                    } else {
                        stats.stock -= 1;
                        stats.sold += 1;
                    }
                    state.deferred.push(next_order(self.time, id));
                }
            }
        }
    }

    impl State for MarketState {
        fn init(&mut self, _: &mut Schedule) {}
        fn as_any_mut(&mut self) -> &mut dyn Any {
            self
        }
        fn as_any(&self) -> &dyn Any {
            self
        }
        fn as_state_mut(&mut self) -> &mut dyn State {
            self
        }
        fn as_state(&self) -> &dyn State {
            self
        }
        fn reset(&mut self) {
            *self = Self::default();
        }
        fn update(&mut self, _: u64) {}
        fn after_step(&mut self, queue: &mut Schedule) {
            let mut entries = std::mem::take(&mut self.deferred);
            for entry in entries.drain(..) {
                self.schedule(queue, entry);
            }
            self.deferred = entries;
        }
    }

    type Result = (MarketStats, Option<Vec<(u64, Event)>>);

    fn withdrawn_buyers(cancel: bool) -> impl Iterator<Item = u32> {
        let end = if cancel { BUYERS } else { 0 };
        (0..end).step_by(10)
    }

    fn native(verify: bool, cancel: bool) -> Result {
        let mut market = Market::new(BUYERS, INITIAL, SEED).unwrap();
        for (time, amount) in RESTOCKS {
            market.restock(time, amount).unwrap();
        }
        for id in withdrawn_buyers(cancel) {
            assert!(market.leave(id));
        }
        if verify {
            let trace = (0..LIMIT)
                .map(|_| market.next_event().unwrap().unwrap())
                .collect();
            return (market.run_events(0).unwrap(), Some(trace));
        }
        (market.run_events(LIMIT).unwrap(), None)
    }

    fn competing(verify: bool, cancel: bool) -> Result {
        let mut state = MarketState {
            stats: MarketStats {
                stock: u64::from(INITIAL),
                ..MarketStats::default()
            },
            trace: verify.then(|| Vec::with_capacity(LIMIT as usize)),
            ..MarketState::default()
        };
        let mut queue = Schedule::new();
        for id in 0..BUYERS {
            state.schedule(&mut queue, next_order(0, id));
        }
        for (time, quantity) in RESTOCKS {
            state.schedule(
                &mut queue,
                Entry {
                    time,
                    event: Event::Restock(quantity),
                },
            );
        }
        for id in withdrawn_buyers(cancel) {
            assert!(queue.dequeue(Box::new(next_order(0, id)), id));
        }
        while state.stats.processed < u64::from(LIMIT) {
            queue.step(&mut state);
        }
        (state.stats, state.trace)
    }

    pub fn run() {
        let mut args = std::env::args().skip(1).peekable();
        let cancel = args.next_if_eq("--no-cancel").is_none();
        let engine = args.next();
        assert!(
            args.next().is_none(),
            "usage: market [--no-cancel] [abmseed|krabmaga]"
        );
        let engines = [native, competing];
        if let Some(engine) = engine {
            let index = match engine.as_str() {
                "abmseed" => 0,
                "krabmaga" => 1,
                _ => panic!("unknown engine"),
            };
            println!("{:?}", black_box(engines[index](false, cancel)).0);
            return;
        }
        let expected = native(true, cancel);
        assert_eq!(expected, competing(true, cancel));
        assert_eq!(
            expected.0.stock + expected.0.sold,
            u64::from(INITIAL) + expected.0.supplied
        );
        let expected = expected.0;
        println!("sample,abmseed_us,krabmaga_us");
        for sample in 0..10 {
            let mut elapsed = [0; 2];
            for index in [sample % 2, 1 - sample % 2] {
                let start = Instant::now();
                let actual = black_box(engines[index](false, cancel));
                elapsed[index] = start.elapsed().as_micros();
                assert_eq!(actual.0, expected);
            }
            println!("{},{},{}", sample + 1, elapsed[0], elapsed[1]);
        }
    }
}
