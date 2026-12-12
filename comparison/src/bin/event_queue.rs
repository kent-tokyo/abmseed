//! Dispatch one million reproducible events with both engines.
#[cfg(feature = "parallel-comparison")]
fn main() -> std::process::ExitCode {
    eprintln!("use the serial krABMaga scheduler for time and priority order");
    std::process::ExitCode::FAILURE
}

#[cfg(not(feature = "parallel-comparison"))]
fn main() {
    serial::run();
}

#[cfg(not(feature = "parallel-comparison"))]
mod serial {
    use abmseed::Schedule as AbmQueue;
    use krabmaga::engine::{agent::Agent, agentimpl::AgentImpl, schedule::Schedule, state::State};
    use std::{any::Any, hint::black_box, time::Instant};

    const EVENTS: u32 = 1_000_000;
    const PER_TICK: u32 = 100;

    #[derive(Clone)]
    struct Order(u32);

    #[derive(Default, Clone, Debug, PartialEq, Eq)]
    struct Ledger {
        stock: u64,
        sold: u64,
        missed: u64,
        checksum: u64,
    }

    impl Ledger {
        fn apply(&mut self, id: u32) {
            if id.is_multiple_of(PER_TICK) {
                self.stock += 80;
            } else if self.stock == 0 {
                self.missed += 1;
            } else {
                self.stock -= 1;
                self.sold += 1;
            }
            self.checksum = (self.checksum ^ u64::from(id)).wrapping_mul(0x100000001b3);
        }
    }

    impl Agent for Order {
        fn step(&mut self, state: &mut dyn State) {
            state
                .as_any_mut()
                .downcast_mut::<Ledger>()
                .unwrap()
                .apply(self.0);
        }
    }

    impl State for Ledger {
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
    }

    fn abmseed(cancelled: &[u32]) -> Ledger {
        let mut ledger = Ledger::default();
        let mut queue = AbmQueue::default();
        let mut cancel_iter = cancelled.iter().copied().peekable();
        let mut tickets = Vec::with_capacity(cancelled.len());
        for id in 0..EVENTS {
            let ticket = queue
                .schedule(u64::from(id / PER_TICK), (id % PER_TICK) as u16, id)
                .unwrap();
            if cancel_iter.peek() == Some(&id) {
                tickets.push(ticket);
                cancel_iter.next();
            }
        }
        for (ticket, &id) in tickets.into_iter().zip(cancelled) {
            assert_eq!(queue.cancel(ticket), Some(id));
        }
        while let Some((_, id)) = queue.pop() {
            ledger.apply(id);
        }
        ledger
    }

    fn krabmaga(cancelled: &[u32]) -> Ledger {
        let mut ledger = Ledger::default();
        let mut queue = Schedule::new();
        for id in 0..EVENTS {
            queue.schedule_once(
                AgentImpl::new(Box::new(Order(id)), id),
                (id / PER_TICK) as f32,
                (id % PER_TICK) as i32,
            );
        }
        for &id in cancelled {
            assert!(queue.dequeue(Box::new(Order(id)), id));
        }
        for _ in 0..EVENTS / PER_TICK {
            queue.step(&mut ledger);
        }
        ledger
    }

    pub fn run() {
        let mut selected = None;
        let mut percent = 0;
        for arg in std::env::args().skip(1) {
            if let Some(raw) = arg.strip_prefix("--cancel=") {
                percent = raw.parse::<u64>().expect("invalid cancellation percentage");
                assert!(percent <= 100);
            } else {
                selected = Some(arg);
            }
        }
        let cancelled: Vec<_> = (0..EVENTS)
            .filter(|&id| {
                !id.is_multiple_of(PER_TICK) && abmseed::draw(17, 0, id, 1) % 100 < percent
            })
            .collect();
        let mut expected = Ledger::default();
        let mut excluded = cancelled.iter().copied().peekable();
        for id in 0..EVENTS {
            if excluded.peek() == Some(&id) {
                excluded.next();
            } else {
                expected.apply(id);
            }
        }
        let run = [
            abmseed as fn(&[u32]) -> Ledger,
            krabmaga as fn(&[u32]) -> Ledger,
        ];
        if let Some(name) = selected {
            let index = match name.as_str() {
                "abmseed" => 0,
                "krabmaga" => 1,
                _ => panic!("unknown implementation"),
            };
            let ledger = black_box(run[index](&cancelled));
            assert_eq!(ledger, expected);
            println!("{ledger:?}");
            return;
        }
        for engine in run {
            assert_eq!(engine(&cancelled), expected);
        }
        println!("sample,cancelled,abmseed_us,krabmaga_us");
        for sample in 0..10 {
            let mut times = [0; 2];
            for i in [sample % 2, 1 - sample % 2] {
                let start = Instant::now();
                let ledger = black_box(run[i](&cancelled));
                times[i] = start.elapsed().as_micros();
                assert_eq!(ledger, expected);
            }
            println!(
                "{},{},{},{}",
                sample + 1,
                cancelled.len(),
                times[0],
                times[1]
            );
        }
    }
}
