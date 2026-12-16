//! Time and memory of one large model, for docs/scale.md.
//!
//! Usage: `cargo run --release -p abmseed-models --features parallel --example scale -- <model> <side> <steps>`
//! where `<model>` is schelling, voter, ising, random-walk or exchange and the
//! model has `side * side` cells (or agents). Set `RAYON_NUM_THREADS` to fix the
//! thread count. Prints one JSON line; `peak_rss_mib` is read from
//! /proc/self/status on Linux and is null elsewhere.
use abmseed_models::{Exchange, Ising, Model, RandomWalk, Schelling, Voter};
use std::time::Instant;

fn peak_rss_mib() -> Option<f64> {
    let status = std::fs::read_to_string("/proc/self/status").ok()?;
    let line = status.lines().find(|l| l.starts_with("VmHWM:"))?;
    let kib: f64 = line.split_whitespace().nth(1)?.parse().ok()?;
    Some(kib / 1024.0)
}

fn time<M: Model>(build: impl FnOnce() -> M, steps: u32) -> (f64, f64, M) {
    let start = Instant::now();
    let mut model = build();
    let built = start.elapsed().as_secs_f64();
    let start = Instant::now();
    for _ in 0..steps {
        model.step();
    }
    (
        built,
        start.elapsed().as_secs_f64() / f64::from(steps),
        model,
    )
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let usage = "usage: scale <schelling|voter|ising|random-walk|exchange> <side> <steps>";
    let model = args.get(1).expect(usage).as_str();
    let side: u32 = args.get(2).expect(usage).parse().expect(usage);
    let steps: u32 = args.get(3).expect(usage).parse().expect(usage);
    let cells = side * side;
    let (build, step) = match model {
        "schelling" => {
            let (b, s, _) = time(
                || {
                    let mut m = Schelling::new(side, side, 90, 50, 1).unwrap();
                    #[cfg(feature = "parallel")]
                    m.set_parallel(true);
                    m
                },
                steps,
            );
            (b, s)
        }
        "voter" => {
            let (b, s, _) = time(|| Voter::new(side, side, 50, 1).unwrap(), steps);
            (b, s)
        }
        "ising" => {
            let (b, s, _) = time(|| Ising::new(side, side, 2.3, 0.0, 1).unwrap(), steps);
            (b, s)
        }
        "random-walk" => {
            let (b, s, _) = time(|| RandomWalk::new(cells, 2, 1).unwrap(), steps);
            (b, s)
        }
        "exchange" => {
            let (b, s, _) = time(|| Exchange::new(cells, 1, 1).unwrap(), steps);
            (b, s)
        }
        _ => panic!("{usage}"),
    };
    let threads = std::env::var("RAYON_NUM_THREADS").unwrap_or_else(|_| "default".into());
    println!(
        "{{\"model\":\"{model}\",\"cells\":{cells},\"threads\":\"{threads}\",\"steps\":{steps},\
         \"build_s\":{build:.4},\"step_s\":{step:.5},\"peak_rss_mib\":{}}}",
        peak_rss_mib().map_or("null".into(), |m| format!("{m:.1}"))
    );
}
