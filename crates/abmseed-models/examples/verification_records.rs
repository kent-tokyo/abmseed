//! Experiment records behind `docs/verification-catalog.md`.
//!
//! Re-runs the statistical comparisons of `tests/analytic_models.rs` with the same
//! parameters and seeds, and writes one record per comparison: definition, version,
//! parameters, seeds, raw data, theoretical value, difference, criterion, result,
//! reproduction command and scope.
//!
//! Run: `cargo run --release -p abmseed-models --example verification_records > docs/verification/records.json`
//! then `python3 scripts/verification-catalog.py` to refresh the catalog table.
//! The output is deterministic for a given platform; CI regenerates it on Linux x86_64
//! and fails if it differs from the committed file.
use abmseed_models::{Ising, Model, Percolation, RandomWalk, Voter};
use serde_json::{Value, json};
use std::collections::BTreeMap;

const Z: f64 = 4.0;
const COMMAND: &str = "cargo run --release -p abmseed-models --example verification_records > docs/verification/records.json";

fn mean_and_se(values: &[f64]) -> (f64, f64) {
    let n = values.len() as f64;
    let mean = values.iter().sum::<f64>() / n;
    let var = values.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / (n - 1.0);
    (mean, (var / n).sqrt())
}

/// Split a series into 100 batches and return the batch means.
fn batches(series: &[f64]) -> Vec<f64> {
    let size = series.len() / 100;
    series
        .chunks_exact(size)
        .map(|b| b.iter().sum::<f64>() / size as f64)
        .collect()
}

struct Record {
    id: String,
    model: &'static str,
    definition: String,
    test: &'static str,
    parameters: Value,
    seeds: Value,
    raw: Value,
    theory: f64,
    theory_source: &'static str,
    estimate: f64,
    standard_error: Option<f64>,
    tolerance: f64,
    criterion: String,
    scope: &'static str,
}

impl Record {
    fn to_json(&self) -> Value {
        let difference = self.estimate - self.theory;
        json!({
            "id": self.id,
            "model": self.model,
            "definition": self.definition,
            "test": self.test,
            "version": env!("CARGO_PKG_VERSION"),
            "parameters": self.parameters,
            "seeds": self.seeds,
            "raw": self.raw,
            "theory": self.theory,
            "theory_source": self.theory_source,
            "estimate": self.estimate,
            "standard_error": self.standard_error,
            "difference": difference,
            "tolerance": self.tolerance,
            "criterion": self.criterion,
            "passed": difference.abs() <= self.tolerance,
            "command": COMMAND,
            "scope": self.scope,
        })
    }
}

fn random_walk(out: &mut Vec<Record>) {
    for d in 1..=3u32 {
        let (n, t, seed) = (20_000u32, 100u32, 7 + u64::from(d));
        let mut model = RandomWalk::new(n, d, seed).unwrap();
        model.run(t);
        let sq: Vec<f64> = model
            .positions()
            .chunks(d as usize)
            .map(|x| x.iter().map(|&v| (v * v) as f64).sum())
            .collect();
        let (msd, se) = mean_and_se(&sq);
        // Lossless summary of the per-walker squared displacements.
        let mut histogram = BTreeMap::<u64, u32>::new();
        for &v in &sq {
            *histogram.entry(v as u64).or_default() += 1;
        }
        out.push(Record {
            id: format!("random-walk-msd-d{d}"),
            model: "RandomWalk",
            definition: format!("Mean squared displacement after t = {t} steps on Z^{d}"),
            test: "random_walk_moments_match_theory",
            parameters: json!({"walkers": n, "dimensions": d, "steps": t}),
            seeds: json!([seed]),
            raw: json!({"squared_displacement_counts": histogram}),
            theory: f64::from(t),
            theory_source: "E|X_t|^2 = t",
            estimate: msd,
            standard_error: Some(se),
            tolerance: Z * se,
            criterion: "|estimate - theory| <= 4 standard errors".into(),
            scope: "One fixed seed per dimension; t = 100 only",
        });
    }
}

fn voter(out: &mut Vec<Record>) {
    for (w, h, density, runs) in [
        (3u32, 3u32, 34u8, 4_000u64),
        (4, 4, 25, 2_000),
        (5, 5, 40, 1_000),
    ] {
        let mut outcomes = String::with_capacity(runs as usize);
        for seed in 0..runs {
            let mut model = Voter::new(w, h, density, seed).unwrap();
            let o = loop {
                if let Some(o) = model.observe().consensus {
                    break o;
                }
                model.step();
            };
            outcomes.push(if o == 1 { '1' } else { '0' });
        }
        let ones = outcomes.bytes().filter(|&b| b == b'1').count();
        let p = ones as f64 / runs as f64;
        let n = f64::from(w * h);
        let rho = (n * f64::from(density) / 100.0).floor() / n;
        let se = (rho * (1.0 - rho) / runs as f64).sqrt();
        out.push(Record {
            id: format!("voter-consensus-{w}x{h}"),
            model: "Voter",
            definition: format!("Probability of consensus on opinion 1 on a {w}x{h} torus"),
            test: "voter_consensus_probability_equals_initial_density",
            parameters: json!({"width": w, "height": h, "density_percent": density, "runs": runs}),
            seeds: json!({"from": 0, "to": runs - 1}),
            raw: json!({"consensus_opinion_by_seed": outcomes}),
            theory: rho,
            theory_source: "Martingale + optional stopping: P(consensus on 1) = rho_0",
            estimate: p,
            standard_error: Some(se),
            tolerance: Z * se,
            criterion: "|estimate - theory| <= 4 binomial standard errors".into(),
            scope: "Small tori only; consensus time is not compared",
        });
    }
}

fn ising_energy(w: u32, h: u32, spins: &[i8]) -> f64 {
    let mut pair = 0i64;
    for cell in 0..w * h {
        let (x, y) = (cell % w, cell / w);
        for j in [
            ((y + h - 1) % h) * w + x,
            y * w + (x + w - 1) % w,
            y * w + (x + 1) % w,
            ((y + 1) % h) * w + x,
        ] {
            pair += i64::from(spins[cell as usize]) * i64::from(spins[j as usize]);
        }
    }
    -(pair / 2) as f64
}

/// Exact <e> and <|m|> on a small torus by enumerating all 2^(w h) states.
fn ising_exact(w: u32, h: u32, temperature: f64) -> (f64, f64) {
    let n = (w * h) as usize;
    let states: Vec<Vec<i8>> = (0..1usize << n)
        .map(|s| {
            (0..n)
                .map(|i| if (s >> i) & 1 == 1 { 1 } else { -1 })
                .collect()
        })
        .collect();
    let weights: Vec<f64> = states
        .iter()
        .map(|s| (-ising_energy(w, h, s) / temperature).exp())
        .collect();
    let z: f64 = weights.iter().sum();
    let (mut e, mut m) = (0.0, 0.0);
    for (s, &wt) in states.iter().zip(&weights) {
        let p = wt / z;
        e += p * ising_energy(w, h, s) / n as f64;
        m += p * (s.iter().map(|&x| f64::from(x)).sum::<f64>() / n as f64).abs();
    }
    (e, m)
}

fn ising(out: &mut Vec<Record>) {
    for (temperature, seed) in [(1.5, 1u64), (2.269, 2), (3.5, 3)] {
        let (exact_e, exact_m) = ising_exact(4, 4, temperature);
        let mut model = Ising::new(4, 4, temperature, 0.0, seed).unwrap();
        model.run(1_000);
        let (mut e, mut m) = (Vec::new(), Vec::new());
        for _ in 0..100_000 {
            model.step();
            let s = model.observe();
            e.push(s.energy_per_spin);
            m.push(s.magnetization_per_spin.abs());
        }
        for (name, series, exact) in [("energy", e, exact_e), ("abs-magnetization", m, exact_m)] {
            let means = batches(&series);
            let (mean, se) = mean_and_se(&means);
            out.push(Record {
                id: format!("ising-4x4-{name}-T{temperature}"),
                model: "Ising",
                definition: format!("<{name}> per spin on a 4x4 torus at T = {temperature}, h = 0"),
                test: "ising_4x4_averages_match_exact_enumeration",
                parameters: json!({"width": 4, "height": 4, "temperature": temperature, "field": 0.0,
                    "burn_in_sweeps": 1_000, "sweeps": 100_000}),
                seeds: json!([seed]),
                raw: json!({"batch_means": means, "batch_size": 1_000}),
                theory: exact,
                theory_source: "Exact average over all 65,536 Boltzmann-weighted states",
                estimate: mean,
                standard_error: Some(se),
                tolerance: Z * se,
                criterion: "|estimate - theory| <= 4 standard errors of 100 batch means".into(),
                scope: "4x4 only; near T_c autocorrelation is long, so only this exact check covers T = 2.269",
            });
        }
    }
    for temperature in [1.5f64, 1.8] {
        let seed = 11;
        let exact = (1.0 - (2.0 / temperature).sinh().powi(-4)).powf(0.125);
        let mut model = Ising::from_spins(32, 32, vec![1; 1024], temperature, 0.0, seed).unwrap();
        model.run(200);
        let mut m = Vec::new();
        for _ in 0..1_000 {
            model.step();
            m.push(model.observe().magnetization_per_spin.abs());
        }
        let (mean, se) = mean_and_se(&m);
        out.push(Record {
            id: format!("ising-yang-T{temperature}"),
            model: "Ising",
            definition: format!(
                "<|m|> on a 32x32 torus at T = {temperature}, all spins up at start"
            ),
            test: "ising_spontaneous_magnetization_matches_yang",
            parameters: json!({"width": 32, "height": 32, "temperature": temperature, "field": 0.0,
                "burn_in_sweeps": 200, "sweeps": 1_000}),
            seeds: json!([seed]),
            raw: json!({"abs_magnetization": m}),
            theory: exact,
            theory_source: "Yang (1952): M = (1 - sinh(2/T)^-4)^(1/8), infinite lattice",
            estimate: mean,
            standard_error: Some(se),
            tolerance: 0.01,
            criterion: "|estimate - theory| <= 0.01 (finite-size tolerance fixed in advance)"
                .into(),
            scope: "Below T_c only; finite lattice compared with the infinite-lattice formula",
        });
    }
}

fn percolation(out: &mut Vec<Record>) {
    let runs = 200u64;
    let mut first = Vec::new();
    for seed in 0..runs {
        let mut model = Percolation::new(48, 48, seed).unwrap();
        while !model.observe().spanning {
            model.step();
        }
        first.push(model.observe().occupation);
    }
    let (mean, se) = mean_and_se(&first);
    out.push(Record {
        id: "percolation-threshold-48".into(),
        model: "Percolation",
        definition: "Mean occupation at first top-bottom spanning on a 48x48 square lattice".into(),
        test: "percolation_threshold_is_near_known_value",
        parameters: json!({"width": 48, "height": 48, "runs": runs}),
        seeds: json!({"from": 0, "to": runs - 1}),
        raw: json!({"occupation_at_first_spanning": first}),
        theory: 0.592_746,
        theory_source: "Numerical p_c for site percolation on the square lattice",
        estimate: mean,
        standard_error: Some(se),
        tolerance: 0.02,
        criterion: "|estimate - theory| <= 0.02 (finite-size tolerance fixed in advance)".into(),
        scope: "One lattice size; finite-size shift of the threshold is not extrapolated",
    });
}

fn main() {
    let mut records = Vec::new();
    random_walk(&mut records);
    voter(&mut records);
    ising(&mut records);
    percolation(&mut records);
    let records: Vec<Value> = records.iter().map(Record::to_json).collect();
    let failed: Vec<&str> = records
        .iter()
        .filter(|r| r["passed"] != json!(true))
        .map(|r| r["id"].as_str().unwrap())
        .collect();
    println!(
        "{}",
        serde_json::to_string_pretty(&json!({"records": records})).unwrap()
    );
    if !failed.is_empty() {
        eprintln!("failed: {failed:?}");
        std::process::exit(1);
    }
}
