//! Compare eager removal with a heap and lazy deletion on identical inputs.
use abmseed::{Schedule, Ticket, draw};
use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashSet};
use std::hint::black_box;
use std::time::Instant;

type Key = (u64, u16, u64);

fn operations(n: u32, cancel_percent: u32, spread: bool) -> (Vec<Key>, Vec<usize>) {
    let mut events = Vec::with_capacity(n as usize);
    let mut cancelled = Vec::new();
    for i in 0..n {
        let at = if spread {
            draw(19, 0, i, 1) % 1_000_000
        } else {
            u64::from(i % 4)
        };
        events.push((at, (i % 3) as u16, u64::from(i)));
        if draw(19, 0, i, 2) % 100 < u64::from(cancel_percent) {
            cancelled.push(i as usize);
        }
    }
    (events, cancelled)
}
fn tree(events: &[Key], cancelled: &[usize]) -> Vec<Key> {
    let mut q = Schedule::default();
    let tickets: Vec<Ticket> = events
        .iter()
        .map(|&(time, priority, id)| q.schedule(time, priority, id).unwrap())
        .collect();
    for &i in cancelled {
        q.cancel(tickets[i]).unwrap();
    }
    let mut out = Vec::new();
    while let Some((time, id)) = q.pop() {
        out.push((time, events[id as usize].1, id));
    }
    out
}
fn heap(events: &[Key], cancelled: &[usize]) -> Vec<Key> {
    let mut q = BinaryHeap::new();
    let removed: HashSet<u64> = cancelled.iter().map(|&i| i as u64).collect();
    for &event in events {
        q.push(Reverse(event));
    }
    let mut out = Vec::new();
    while let Some(Reverse(event)) = q.pop() {
        if !removed.contains(&event.2) {
            out.push(event);
        }
    }
    out
}
fn main() {
    if let Some(queue) = std::env::args().nth(1) {
        let (events, cancelled) = operations(100_000, 50, true);
        let run = match queue.as_str() {
            "tree" => tree,
            "heap" => heap,
            _ => panic!("expected tree or heap"),
        };
        let results = black_box(run(&events, &cancelled));
        assert_eq!(results.len(), events.len() - cancelled.len());
        return;
    }
    println!("n,cancel_percent,spread,tree_us,heap_us");
    for n in [1_000, 10_000, 100_000] {
        for percent in [0, 10, 50] {
            for spread in [false, true] {
                let (events, cancelled) = operations(n, percent, spread);
                assert_eq!(tree(&events, &cancelled), heap(&events, &cancelled));
                for run in 0..6 {
                    let run_tree = || {
                        let t = Instant::now();
                        black_box(tree(&events, &cancelled));
                        t.elapsed().as_micros()
                    };
                    let run_heap = || {
                        let t = Instant::now();
                        black_box(heap(&events, &cancelled));
                        t.elapsed().as_micros()
                    };
                    let (a, b) = if run % 2 == 0 {
                        (run_tree(), run_heap())
                    } else {
                        let b = run_heap();
                        (run_tree(), b)
                    };
                    if run > 0 {
                        println!("{n},{percent},{spread},{a},{b}");
                    }
                }
            }
        }
    }
}
