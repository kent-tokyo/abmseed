//! Dispatch one million reproducible events with both engines.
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

fn abmseed() -> Ledger {
    let mut ledger = Ledger::default();
    let mut queue = AbmQueue::default();
    for id in 0..EVENTS {
        queue
            .schedule(u64::from(id / PER_TICK), (id % PER_TICK) as u16, id)
            .unwrap();
    }
    while let Some((_, id)) = queue.pop() {
        ledger.apply(id);
    }
    ledger
}

fn krabmaga() -> Ledger {
    let mut ledger = Ledger::default();
    let mut queue = Schedule::new();
    for id in 0..EVENTS {
        queue.schedule_once(
            AgentImpl::new(Box::new(Order(id)), id),
            (id / PER_TICK) as f32,
            (id % PER_TICK) as i32,
        );
    }
    for _ in 0..EVENTS / PER_TICK {
        queue.step(&mut ledger);
    }
    ledger
}

fn main() {
    let mut expected = Ledger::default();
    for id in 0..EVENTS {
        expected.apply(id);
    }
    let run = [abmseed as fn() -> Ledger, krabmaga as fn() -> Ledger];
    if let Some(name) = std::env::args().nth(1) {
        let index = match name.as_str() {
            "abmseed" => 0,
            "krabmaga" => 1,
            _ => panic!("unknown implementation"),
        };
        let ledger = black_box(run[index]());
        assert_eq!(ledger, expected);
        println!("{ledger:?}");
        return;
    }
    for engine in run {
        assert_eq!(engine(), expected);
    }
    println!("sample,abmseed_us,krabmaga_us");
    for sample in 0..10 {
        let mut times = [0; 2];
        for i in [sample % 2, 1 - sample % 2] {
            let start = Instant::now();
            let ledger = black_box(run[i]());
            times[i] = start.elapsed().as_micros();
            assert_eq!(ledger, expected);
        }
        println!("{},{},{}", sample + 1, times[0], times[1]);
    }
}
