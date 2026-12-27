//! Deterministic property-based testing without external dependencies.
//!
//! Every generated input is a pure function of `(run seed, case index)`, so a
//! failure can be reproduced from the two numbers alone. On failure the harness
//! writes the seed, case, generated input and error to
//! `target/tmp/property-failures/<property>.txt` and prints the exact command
//! that re-runs only that case.
//!
//! Environment variables:
//! - `ABMSEED_PROPERTY_SEED`: run seed (decimal or 0x-prefixed hex).
//! - `ABMSEED_PROPERTY_CASES`: number of cases (overrides the test's default).
//! - `ABMSEED_PROPERTY_CASE`: run only this case index.
#![allow(dead_code)]

use std::fmt::Debug;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::PathBuf;

pub const DEFAULT_SEED: u64 = 0x6162_6d73_6565_6421;
/// Separates generator draws from every stream that the models use.
const GENERATOR_STREAM: u32 = 0x5052_4f50;

/// Reproducible input generator for one case.
pub struct Gen {
    seed: u64,
    case: u64,
    counter: u32,
}

impl Gen {
    pub fn new(seed: u64, case: u64) -> Self {
        Self {
            seed,
            case,
            counter: 0,
        }
    }
    pub fn u64(&mut self) -> u64 {
        let value = abmseed_core::draw(self.seed, self.case, self.counter, GENERATOR_STREAM);
        self.counter += 1;
        value
    }
    /// Uniform in `0..bound`.
    pub fn below(&mut self, bound: u32) -> u32 {
        let value =
            abmseed_core::sample(self.seed, self.case, self.counter, GENERATOR_STREAM, bound);
        self.counter += 1;
        value
    }
    /// Uniform in `low..=high`.
    pub fn range(&mut self, low: u32, high: u32) -> u32 {
        low + self.below(high - low + 1)
    }
    pub fn percent(&mut self, chance: u32) -> bool {
        self.below(100) < chance
    }
    /// Uniform in `[0, 1)` with 53 bits of precision.
    pub fn unit(&mut self) -> f64 {
        (self.u64() >> 11) as f64 / (1u64 << 53) as f64
    }
    /// Uniform in `[low, high)`; never returns `high`.
    pub fn float(&mut self, low: f64, high: f64) -> f64 {
        let value = low + (high - low) * self.unit();
        if value < high { value } else { low }
    }
    /// Seeds near the edges of u64 are drawn more often than uniform sampling would.
    pub fn seed(&mut self) -> u64 {
        match self.below(8) {
            0 => u64::from(self.below(4)),
            1 => u64::MAX - u64::from(self.below(4)),
            _ => self.u64(),
        }
    }
}

fn env_u64(name: &str) -> Option<u64> {
    let text = std::env::var(name).ok()?;
    let parsed = match text.strip_prefix("0x") {
        Some(hex) => u64::from_str_radix(hex, 16),
        None => text.parse(),
    };
    Some(parsed.unwrap_or_else(|_| panic!("{name} must be an unsigned integer, got {text:?}")))
}

fn evidence_path(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join("property-failures")
        .join(format!("{name}.txt"))
}

/// Check `property` on `cases` generated inputs. `name` must equal the test
/// function name so that the printed command selects exactly this test.
pub fn check<I: Debug>(
    test_binary: &str,
    name: &str,
    cases: u64,
    generate: impl Fn(&mut Gen) -> I,
    property: impl Fn(&I) -> Result<(), String>,
) {
    let seed = env_u64("ABMSEED_PROPERTY_SEED").unwrap_or(DEFAULT_SEED);
    let only = env_u64("ABMSEED_PROPERTY_CASE");
    let cases = env_u64("ABMSEED_PROPERTY_CASES").unwrap_or(cases);
    let range = match only {
        Some(case) => case..case + 1,
        None => 0..cases,
    };
    for case in range {
        let input = generate(&mut Gen::new(seed, case));
        let outcome = catch_unwind(AssertUnwindSafe(|| property(&input))).unwrap_or_else(|panic| {
            let message = panic
                .downcast_ref::<&str>()
                .map(|s| s.to_string())
                .or_else(|| panic.downcast_ref::<String>().cloned())
                .unwrap_or_else(|| "non-string panic".into());
            Err(format!("panicked: {message}"))
        });
        if let Err(error) = outcome {
            let command = format!(
                "ABMSEED_PROPERTY_SEED={seed:#x} ABMSEED_PROPERTY_CASE={case} \
                 cargo test -p abmseed-models --test {test_binary} -- --exact {name}"
            );
            let report = format!(
                "property: {name}\nseed: {seed:#x}\ncase: {case}\nerror: {error}\n\
                 reproduce: {command}\ninput:\n{input:#?}\n"
            );
            let path = evidence_path(name);
            let saved = std::fs::create_dir_all(path.parent().unwrap())
                .and_then(|_| std::fs::write(&path, &report))
                .map(|_| format!("evidence saved to {}", path.display()))
                .unwrap_or_else(|e| format!("could not save evidence: {e}"));
            panic!("property {name} failed\n{report}{saved}");
        }
    }
}
