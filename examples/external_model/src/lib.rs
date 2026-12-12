//! Independently defined model and optional bindings.
use abmseed::{Model, sample};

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
    type Output = u64;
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
    fn observe(&self) -> u64 {
        self.balances
            .iter()
            .map(|&v| u64::from(v) * u64::from(v))
            .sum()
    }
}
#[cfg(feature = "wasm")]
#[wasm_bindgen::prelude::wasm_bindgen]
pub fn savings_balances(seed: u64, minimum: u32, steps: u32) -> Vec<u32> {
    let mut model = Savings::new(seed, minimum);
    model.run(steps);
    model.balances
}

#[cfg(feature = "python")]
mod python {
    use super::{Model, Savings};
    use pyo3::prelude::*;

    #[pyfunction]
    fn savings_balances(seed: u64, minimum: u32, steps: u32) -> Vec<u32> {
        let mut model = Savings::new(seed, minimum);
        model.run(steps);
        model.balances
    }

    #[pymodule]
    fn external_model_example(module: &Bound<'_, PyModule>) -> PyResult<()> {
        module.add_function(wrap_pyfunction!(savings_balances, module)?)
    }
}
