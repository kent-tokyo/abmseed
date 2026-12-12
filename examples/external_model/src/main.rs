//! An independent model written using only the public Rust API.
use abmseed::{Model, compare_interval, compare_models, sample};

struct Savings {
    balances: Vec<u32>,
    minimum: u32,
    seed: u64,
    tick: u64,
}
impl Model for Savings {
    type Output = u64;
    fn step(&mut self) {
        let n = self.balances.len();
        let mut incoming = vec![0; n];
        for (i, balance) in self.balances.iter_mut().enumerate() {
            if *balance >= self.minimum {
                let choice = sample(self.seed, self.tick, i as u32, 4, n as u32 - 1) as usize;
                incoming[choice + usize::from(choice >= i)] += 1;
                *balance -= 1;
            }
        }
        for (b, received) in self.balances.iter_mut().zip(incoming) {
            *b += received;
        }
        self.tick += 1;
    }
    fn observe(&self) -> u64 {
        self.balances
            .iter()
            .map(|&v| u64::from(v) * u64::from(v))
            .sum()
    }
}
fn main() {
    let pairs = compare_models(
        &[1, 2, 3, 4, 5],
        100,
        |seed, treatment| {
            Ok::<_, ()>(Savings {
                balances: vec![10; 100],
                minimum: if treatment { 2 } else { 1 },
                seed,
                tick: 0,
            })
        },
        |v| Some(*v as f64),
    )
    .unwrap();
    assert_eq!(pairs.len(), 5);
    println!(
        "mean difference and interval: {:?}",
        compare_interval(&pairs, 1)
    );
}
