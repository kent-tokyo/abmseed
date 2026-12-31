//! Time of each Schelling step as the city settles.
//!
//! Usage: `cargo run --release -p benchmarks --bin settling -- <side> <density> <threshold> <steps> <samples> [parallel]`
//!
//! Each line is `side,density,threshold,parallel,step,unhappy_percent,moved_percent,step_us`,
//! with the median time over `samples` runs of the same seed. The last line,
//! `# agent_positions`, fingerprints the final state, so two versions of the
//! model can be compared.
use abmseed_models::{Model, Schelling};
use std::time::Instant;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let usage = "usage: settling <side> <density> <threshold> <steps> <samples> [parallel]";
    let number = |i: usize| -> u32 { args.get(i).expect(usage).parse().expect(usage) };
    let (side, density, threshold) = (number(0), number(1), number(2));
    let (steps, samples) = (number(3) as usize, number(4) as usize);
    let parallel = args.get(5).is_some_and(|a| a == "parallel");
    let build = || {
        let mut model = Schelling::new(side, side, density as u8, threshold as u8, 1).unwrap();
        model.set_parallel(parallel);
        model
    };
    let mut times = vec![Vec::with_capacity(samples); steps];
    for _ in 0..samples {
        let mut model = build();
        for times in &mut times {
            let start = Instant::now();
            model.step();
            times.push(start.elapsed().as_secs_f64() * 1e6);
        }
    }
    println!("side,density,threshold,parallel,step,unhappy_percent,moved_percent,step_us");
    let mut model = build();
    for (step, times) in times.iter_mut().enumerate() {
        let before = model.observe();
        model.step();
        let moves = model.observe().moves;
        let percent = |count: u32| 100.0 * f64::from(count) / f64::from(before.population);
        times.sort_by(f64::total_cmp);
        println!(
            "{side},{density},{threshold},{parallel},{step},{:.4},{:.4},{:.1}",
            percent(before.unhappy_count),
            percent(moves),
            times[times.len() / 2]
        );
    }
    let hash = model
        .agent_positions()
        .iter()
        .fold(0xcbf2_9ce4_8422_2325_u64, |hash, &p| {
            (hash ^ u64::from(p)).wrapping_mul(0x0100_0000_01b3)
        });
    println!("# agent_positions {hash:016x}");
}
