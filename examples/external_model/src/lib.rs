//! Independently defined model and optional bindings.
use abmseed::{Model, Schedule, sample};

pub struct Savings {
    balances: Vec<u32>,
    minimum: u32,
    seed: u64,
    tick: u64,
}
impl Savings {
    pub fn new(seed: u64, minimum: u32) -> Self {
        Self {
            balances: vec![10; 100],
            minimum,
            seed,
            tick: 0,
        }
    }
    pub fn balances(&self) -> &[u32] {
        &self.balances
    }
}
impl Model for Savings {
    type Output = Option<f64>;
    fn step(&mut self) {
        let n = self.balances.len();
        let mut incoming = vec![0; n];
        for (i, balance) in self.balances.iter_mut().enumerate() {
            if *balance > 0 && *balance >= self.minimum {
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
    fn observe(&self) -> Option<f64> {
        let total: u32 = self.balances.iter().sum();
        if total == 0 {
            return None;
        }
        // The Gini numerator sums absolute differences over unordered pairs.
        let difference: u32 = self
            .balances
            .iter()
            .enumerate()
            .flat_map(|(i, &balance)| {
                self.balances[..i]
                    .iter()
                    .map(move |&other| balance.abs_diff(other))
            })
            .sum();
        Some(f64::from(difference) / (self.balances.len() as f64 * f64::from(total)))
    }
}

/// A single event stream can be observed through the native or generated bindings.
#[cfg_attr(feature = "wasm", wasm_bindgen::prelude::wasm_bindgen)]
pub fn scheduled_order() -> Vec<u32> {
    let mut events = Schedule::default();
    let withdrawn = events.schedule(1, 0, 0).unwrap();
    events.schedule(2, 1, 2).unwrap();
    events.schedule(2, 0, 1).unwrap();
    events.schedule(2, 1, 3).unwrap();
    events.schedule(3, 0, 4).unwrap();
    events.cancel(withdrawn);
    std::iter::from_fn(|| events.pop())
        .map(|(_, event)| event)
        .collect()
}

#[cfg_attr(feature = "wasm", wasm_bindgen::prelude::wasm_bindgen)]
pub fn savings_balances(seed: u64, minimum: u32, steps: u32) -> Vec<u32> {
    let mut model = Savings::new(seed, minimum);
    for _ in 0..steps {
        model.step();
    }
    model.balances
}

#[cfg(feature = "python")]
mod python {
    use pyo3::prelude::*;

    #[pyfunction]
    fn savings_balances(seed: u64, minimum: u32, steps: u32) -> Vec<u32> {
        super::savings_balances(seed, minimum, steps)
    }

    #[pyfunction]
    fn scheduled_order() -> Vec<u32> {
        super::scheduled_order()
    }

    #[pymodule]
    fn external_model_example(module: &Bound<'_, PyModule>) -> PyResult<()> {
        module.add_function(wrap_pyfunction!(savings_balances, module)?)?;
        module.add_function(wrap_pyfunction!(scheduled_order, module)?)
    }
}
