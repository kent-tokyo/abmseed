//! Verification of the analytically tractable models against exact results.
//!
//! Three kinds of checks, as specified in `docs/model-specifications.md`:
//! 1. Reference transitions: 10,000 generated cases per model compared with an
//!    independent implementation of the update rule.
//! 2. Exact results on small state spaces, computed by enumeration in integer
//!    or rational arithmetic where possible.
//! 3. Statistical comparison with exact or known values. Every criterion is
//!    fixed in advance: an estimate passes when it lies within 4 standard
//!    errors (two-sided false alarm about 6e-5 per test), or within the stated
//!    tolerance for finite-size comparisons. Seeds are fixed, so CI is
//!    deterministic.
#![allow(clippy::needless_range_loop, clippy::neg_cmp_op_on_partial_ord)]
mod common;

use abmseed_core::{draw, sample};
use abmseed_models::{Ising, Model, Percolation, RandomWalk, Voter};
use common::{Gen, check};
use std::collections::VecDeque;

const CASES: u64 = 10_000;
const BINARY: &str = "analytic_models";
const Z: f64 = 4.0;

macro_rules! ensure {
    ($cond:expr, $($fmt:tt)+) => {
        if !$cond {
            return Err(format!($($fmt)+));
        }
    };
}

fn mean_and_se(values: &[f64]) -> (f64, f64) {
    let n = values.len() as f64;
    let mean = values.iter().sum::<f64>() / n;
    let var = values.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / (n - 1.0);
    (mean, (var / n).sqrt())
}

/// Upper chi-square quantile at roughly z standard deviations (Wilson-Hilferty).
fn chi_square_limit(df: f64, z: f64) -> f64 {
    let a = 2.0 / (9.0 * df);
    df * (1.0 - a + z * a.sqrt()).powi(3)
}

// ------------------------------------------------------------ Random walk

#[derive(Debug)]
struct WalkCase {
    walkers: u32,
    dimensions: u32,
    seed: u64,
    steps: u32,
}

fn walk_property(c: &WalkCase) -> Result<(), String> {
    let d = c.dimensions as usize;
    let mut model = RandomWalk::new(c.walkers, c.dimensions, c.seed).map_err(String::from)?;
    let mut expected = vec![0i64; c.walkers as usize * d];
    for tick in 0..u64::from(c.steps) {
        for w in 0..c.walkers as usize {
            let k = sample(c.seed, tick, w as u32, 10, 2 * c.dimensions) as usize;
            expected[w * d + k / 2] += 1 - 2 * (k % 2) as i64;
        }
        let before = model.positions().to_vec();
        model.step();
        ensure!(
            model.positions() == expected.as_slice(),
            "tick {tick}: positions differ"
        );
        for (a, b) in before.chunks(d).zip(model.positions().chunks(d)) {
            let l1: i64 = a.iter().zip(b).map(|(x, y)| (x - y).abs()).sum();
            ensure!(l1 == 1, "a walker moved {l1} lattice units");
        }
        let stats = model.observe();
        let n = c.walkers as f64;
        let msd = expected.iter().map(|&x| (x * x) as f64).sum::<f64>() / n;
        ensure!(stats.mean_squared_displacement == msd, "msd");
        for axis in 0..d {
            let mean = expected.iter().skip(axis).step_by(d).sum::<i64>() as f64 / n;
            ensure!(stats.mean_displacement[axis] == mean, "mean displacement");
        }
        ensure!(stats.tick == tick + 1, "tick");
    }
    Ok(())
}

#[test]
fn random_walk_matches_reference_transition() {
    check(
        BINARY,
        "random_walk_matches_reference_transition",
        CASES,
        |g: &mut Gen| WalkCase {
            walkers: g.range(1, 8),
            dimensions: g.range(1, 3),
            seed: g.seed(),
            steps: g.range(1, 12),
        },
        walk_property,
    );
}

/// Exact distribution of the walk after t steps: path counts per endpoint.
fn walk_counts(d: usize, t: u32) -> std::collections::BTreeMap<Vec<i64>, u128> {
    let mut counts = std::collections::BTreeMap::from([(vec![0i64; d], 1u128)]);
    for _ in 0..t {
        let mut next = std::collections::BTreeMap::new();
        for (x, c) in counts {
            for k in 0..2 * d {
                let mut y = x.clone();
                y[k / 2] += 1 - 2 * (k % 2) as i64;
                *next.entry(y).or_insert(0) += c;
            }
        }
        counts = next;
    }
    counts
}

#[test]
fn random_walk_exact_moments_by_enumeration() {
    // E[X_t] = 0 and E|X_t|^2 = t, checked exactly over all (2d)^t paths.
    for d in 1..=3usize {
        for t in 0..=8u32 {
            let counts = walk_counts(d, t);
            let total: u128 = counts.values().sum();
            assert_eq!(total, (2 * d as u128).pow(t));
            for axis in 0..d {
                let first: i128 = counts
                    .iter()
                    .map(|(x, &c)| x[axis] as i128 * c as i128)
                    .sum();
                assert_eq!(first, 0);
            }
            let second: u128 = counts
                .iter()
                .map(|(x, &c)| x.iter().map(|&v| (v * v) as u128).sum::<u128>() * c)
                .sum();
            assert_eq!(second, u128::from(t) * total, "d={d} t={t}");
        }
    }
}

#[test]
fn random_walk_distribution_matches_exact_law() {
    // Chi-square goodness of fit of 40,000 walkers after 8 steps in 2D.
    let (d, t, n) = (2usize, 8u32, 40_000u32);
    let mut model = RandomWalk::new(n, d as u32, 2024).unwrap();
    model.run(t);
    let exact = walk_counts(d, t);
    let total: u128 = exact.values().sum();
    let mut observed = std::collections::BTreeMap::<Vec<i64>, u64>::new();
    for x in model.positions().chunks(d) {
        *observed.entry(x.to_vec()).or_default() += 1;
    }
    assert!(
        observed.keys().all(|x| exact.contains_key(x)),
        "impossible endpoint"
    );
    let mut chi2 = 0.0;
    for (x, &c) in &exact {
        let expected = f64::from(n) * c as f64 / total as f64;
        let o = *observed.get(x).unwrap_or(&0) as f64;
        chi2 += (o - expected).powi(2) / expected;
    }
    let df = (exact.len() - 1) as f64;
    assert!(chi2 <= chi_square_limit(df, Z), "chi2 {chi2} with {df} df");
}

#[test]
fn random_walk_moments_match_theory() {
    // Mean 0 and mean squared displacement t, within 4 standard errors.
    for d in 1..=3u32 {
        let (n, t) = (20_000u32, 100u32);
        let mut model = RandomWalk::new(n, d, 7 + u64::from(d)).unwrap();
        let stats = model.run(t);
        let sq: Vec<f64> = model
            .positions()
            .chunks(d as usize)
            .map(|x| x.iter().map(|&v| (v * v) as f64).sum())
            .collect();
        let (msd, se) = mean_and_se(&sq);
        assert_eq!(msd, stats.mean_squared_displacement);
        assert!(
            (msd - f64::from(t)).abs() <= Z * se,
            "d={d}: msd {msd} se {se}"
        );
        // Each coordinate has variance t / d.
        let se_mean = (f64::from(t) / f64::from(d) / f64::from(n)).sqrt();
        for &m in &stats.mean_displacement {
            assert!(m.abs() <= Z * se_mean, "d={d}: mean {m}");
        }
    }
}

// ------------------------------------------------------------ Voter

const MOORE: [(i64, i64); 8] = [
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, -1),
    (0, 1),
    (1, -1),
    (1, 0),
    (1, 1),
];

fn moore(w: u32, h: u32, cell: usize) -> [usize; 8] {
    let (w, h) = (w as i64, h as i64);
    let (x, y) = (cell as i64 % w, cell as i64 / w);
    MOORE.map(|(dy, dx)| ((y + dy).rem_euclid(h) * w + (x + dx).rem_euclid(w)) as usize)
}

#[derive(Debug)]
struct VoterCase {
    width: u32,
    height: u32,
    opinions: Vec<u8>,
    seed: u64,
    steps: u32,
}

fn voter_property(c: &VoterCase) -> Result<(), String> {
    let mut model = Voter::from_opinions(c.width, c.height, c.opinions.clone(), c.seed)
        .map_err(String::from)?;
    let mut state = c.opinions.clone();
    let n = state.len();
    for tick in 0..u64::from(c.steps) {
        let before = model.observe();
        let next: Vec<u8> = (0..n)
            .map(|i| {
                state[moore(c.width, c.height, i)[sample(c.seed, tick, i as u32, 11, 8) as usize]]
            })
            .collect();
        model.step();
        ensure!(
            model.snapshot() == next.as_slice(),
            "tick {tick}: opinions differ"
        );
        if let Some(o) = before.consensus {
            ensure!(next.iter().all(|&x| x == o), "consensus was left");
        }
        state = next;
        let stats = model.observe();
        let ones = state.iter().filter(|&&x| x == 1).count() as u32;
        // Every unordered neighbor pair, counted from both ends and halved.
        let ordered: u32 = (0..n)
            .map(|i| {
                moore(c.width, c.height, i)
                    .iter()
                    .filter(|&&j| state[i] != state[j])
                    .count() as u32
            })
            .sum();
        ensure!(
            stats.ones == ones && stats.discordant_pairs * 2 == ordered,
            "stats {stats:?}"
        );
        let consensus = (ones == 0 || ones as usize == n).then_some(u8::from(ones > 0));
        ensure!(stats.consensus == consensus, "consensus flag");
    }
    Ok(())
}

#[test]
fn voter_matches_reference_transition() {
    check(
        BINARY,
        "voter_matches_reference_transition",
        CASES,
        |g: &mut Gen| {
            let (width, height) = (g.range(3, 7), g.range(3, 7));
            let density = g.range(0, 100);
            VoterCase {
                width,
                height,
                opinions: (0..width * height)
                    .map(|_| u8::from(g.percent(density)))
                    .collect(),
                seed: g.seed(),
                steps: g.range(1, 8),
            }
        },
        voter_property,
    );
}

#[test]
fn voter_density_is_an_exact_martingale_on_3x3() {
    // On the 3x3 torus every cell neighbors the other eight. Enumerate the full
    // 512-state chain with integer weights W(s, s') = 8^9 P(s, s'):
    //   sum_s' W = 8^9,  sum_s' W ones(s') = 8^9 ones(s),
    // consensus states are absorbing and reachable from every state. By optional
    // stopping, P(consensus on 1 | s) = ones(s) / 9 exactly.
    let n = 9usize;
    let scale = 8u64.pow(9);
    let neighbors: Vec<[usize; 8]> = (0..n).map(|i| moore(3, 3, i)).collect();
    let bit = |s: usize, i: usize| (s >> i) & 1;
    let mut successors = vec![Vec::new(); 1 << n];
    for s in 0..1usize << n {
        let ones_like: Vec<[u64; 2]> = (0..n)
            .map(|i| {
                let one = neighbors[i].iter().filter(|&&j| bit(s, j) == 1).count() as u64;
                [8 - one, one]
            })
            .collect();
        let (mut mass, mut first) = (0u64, 0u64);
        for t in 0..1usize << n {
            let w: u64 = (0..n).map(|i| ones_like[i][bit(t, i)]).product();
            if w > 0 {
                successors[s].push(t);
            }
            mass += w;
            first += w * t.count_ones() as u64;
        }
        assert_eq!(mass, scale);
        assert_eq!(first, scale * u64::from(s.count_ones()), "state {s:09b}");
    }
    let consensus = [0usize, (1 << n) - 1];
    for &s in &consensus {
        assert_eq!(successors[s], vec![s]);
    }
    // Reverse breadth-first search from the absorbing states.
    let mut predecessors = vec![Vec::new(); 1 << n];
    for (s, next) in successors.iter().enumerate() {
        for &t in next {
            predecessors[t].push(s);
        }
    }
    let mut reached = vec![false; 1 << n];
    let mut queue: VecDeque<usize> = consensus.into_iter().collect();
    while let Some(t) = queue.pop_front() {
        if !std::mem::replace(&mut reached[t], true) {
            queue.extend(predecessors[t].iter().copied());
        }
    }
    assert!(reached.iter().all(|&r| r), "a state cannot reach consensus");
}

fn consensus_frequency(width: u32, height: u32, density: u8, runs: u64) -> (f64, f64) {
    let mut ones = 0u64;
    for seed in 0..runs {
        let mut model = Voter::new(width, height, density, seed).unwrap();
        let outcome = loop {
            if let Some(o) = model.observe().consensus {
                break o;
            }
            model.step();
            assert!(model.observe().tick < 100_000, "no consensus");
        };
        ones += u64::from(outcome);
    }
    let n = (width * height) as f64;
    let rho = (n * f64::from(density) / 100.0).floor() / n;
    (ones as f64 / runs as f64, rho)
}

#[test]
fn voter_consensus_probability_equals_initial_density() {
    for (width, height, density, runs) in [(3, 3, 34, 4_000), (4, 4, 25, 2_000), (5, 5, 40, 1_000)]
    {
        let (p, rho) = consensus_frequency(width, height, density, runs);
        let se = (rho * (1.0 - rho) / runs as f64).sqrt();
        assert!((p - rho).abs() <= Z * se, "{width}x{height}: {p} vs {rho}");
    }
}

// ------------------------------------------------------------ Ising

fn ising_neighbors(w: u32, h: u32, cell: u32) -> [u32; 4] {
    let (x, y) = (cell % w, cell / w);
    [
        ((y + h - 1) % h) * w + x,
        y * w + (x + w - 1) % w,
        y * w + (x + 1) % w,
        ((y + 1) % h) * w + x,
    ]
}

fn ising_energy(w: u32, h: u32, spins: &[i8], field: f64) -> f64 {
    let mut pair = 0i64;
    for cell in 0..w * h {
        for j in ising_neighbors(w, h, cell) {
            pair += i64::from(spins[cell as usize]) * i64::from(spins[j as usize]);
        }
    }
    let m: i64 = spins.iter().map(|&s| i64::from(s)).sum();
    -(pair / 2) as f64 - field * m as f64
}

#[derive(Debug)]
struct IsingCase {
    width: u32,
    height: u32,
    spins: Vec<i8>,
    temperature: f64,
    field: f64,
    seed: u64,
    steps: u32,
}

fn ising_property(c: &IsingCase) -> Result<(), String> {
    let mut model = Ising::from_spins(
        c.width,
        c.height,
        c.spins.clone(),
        c.temperature,
        c.field,
        c.seed,
    )
    .map_err(String::from)?;
    let mut s = c.spins.clone();
    let (w, h) = (c.width, c.height);
    for tick in 0..u64::from(c.steps) {
        for parity in 0..2 {
            for cell in (0..w * h).filter(|&i| (i % w + i / w) % 2 == parity) {
                let sum: i32 = ising_neighbors(w, h, cell)
                    .iter()
                    .map(|&j| i32::from(s[j as usize]))
                    .sum();
                let local = f64::from(sum) + c.field;
                let p = 1.0 / (1.0 + (-2.0 * local / c.temperature).exp());
                let u = (draw(c.seed, tick, cell, 12) >> 11) as f64 / (1u64 << 53) as f64;
                s[cell as usize] = if u < p { 1 } else { -1 };
            }
        }
        model.step();
        ensure!(
            model.snapshot() == s.as_slice(),
            "tick {tick}: spins differ"
        );
        let stats = model.observe();
        let energy = ising_energy(w, h, &s, c.field);
        let m: i64 = s.iter().map(|&x| i64::from(x)).sum();
        ensure!(
            (stats.energy - energy).abs() <= 1e-9 * (1.0 + energy.abs()),
            "energy {} != {energy}",
            stats.energy
        );
        ensure!(stats.magnetization == m, "magnetization");
    }
    Ok(())
}

#[test]
fn ising_matches_reference_transition() {
    check(
        BINARY,
        "ising_matches_reference_transition",
        CASES,
        |g: &mut Gen| {
            let (width, height) = (2 * g.range(1, 4), 2 * g.range(1, 4));
            IsingCase {
                width,
                height,
                spins: (0..width * height)
                    .map(|_| if g.percent(50) { 1 } else { -1 })
                    .collect(),
                temperature: g.float(0.3, 6.0),
                field: if g.percent(50) {
                    0.0
                } else {
                    g.float(-1.5, 1.5)
                },
                seed: g.seed(),
                steps: g.range(1, 4),
            }
        },
        ising_property,
    );
}

fn decode(state: usize, n: usize) -> Vec<i8> {
    (0..n)
        .map(|i| if (state >> i) & 1 == 1 { 1 } else { -1 })
        .collect()
}

fn boltzmann(w: u32, h: u32, temperature: f64, field: f64) -> Vec<f64> {
    let n = (w * h) as usize;
    let weights: Vec<f64> = (0..1usize << n)
        .map(|s| (-ising_energy(w, h, &decode(s, n), field) / temperature).exp())
        .collect();
    let z: f64 = weights.iter().sum();
    weights.into_iter().map(|x| x / z).collect()
}

#[test]
fn ising_sweep_leaves_boltzmann_distribution_invariant() {
    // Push the exact Boltzmann distribution through one checkerboard sweep,
    // site by site, using the model's own heat-bath probabilities.
    for (w, h) in [(2, 2), (4, 2), (2, 4), (4, 4)] {
        let n = (w * h) as usize;
        for (temperature, field) in [(1.0, 0.0), (2.269, 0.0), (4.0, 0.0), (1.7, 0.4)] {
            let pi = boltzmann(w, h, temperature, field);
            let mut v = pi.clone();
            for parity in 0..2 {
                for cell in (0..w * h).filter(|&i| (i % w + i / w) % 2 == parity) {
                    let mut next = vec![0.0; v.len()];
                    for (s, &mass) in v.iter().enumerate() {
                        let spins = decode(s, n);
                        let sum: i32 = ising_neighbors(w, h, cell)
                            .iter()
                            .map(|&j| i32::from(spins[j as usize]))
                            .sum();
                        let p = abmseed_models::heat_bath_up(f64::from(sum) + field, temperature);
                        next[s | 1 << cell] += mass * p;
                        next[s & !(1 << cell)] += mass * (1.0 - p);
                    }
                    v = next;
                }
            }
            let error = v
                .iter()
                .zip(&pi)
                .map(|(a, b)| (a - b).abs())
                .fold(0.0, f64::max);
            assert!(error < 1e-12, "{w}x{h} T={temperature}: {error}");
        }
    }
}

#[test]
fn ising_heat_bath_satisfies_detailed_balance() {
    // For a single site with local field h: pi(+) P(+ -> -) = pi(-) P(- -> +),
    // i.e. exp(h/T) q = exp(-h/T) p with q = P(-1) = 1 - p. q is evaluated as
    // P(+1) at field -h to avoid cancellation when p is close to 1.
    for sum in [-4.0, -2.0, 0.0, 2.0, 4.0] {
        for field in [-0.7, 0.0, 0.3] {
            for temperature in [0.5, 1.0, 2.269, 10.0] {
                let local: f64 = sum + field;
                let p = abmseed_models::heat_bath_up(local, temperature);
                let q = abmseed_models::heat_bath_up(-local, temperature);
                assert!((p + q - 1.0).abs() <= 1e-15, "h={local} T={temperature}");
                let lhs = (local / temperature).exp() * q;
                let rhs = (-local / temperature).exp() * p;
                assert!(
                    (lhs - rhs).abs() <= 1e-12 * lhs.max(rhs),
                    "h={local} T={temperature}"
                );
            }
        }
    }
}

/// Exact <e> (energy per spin) and <|m|> on a w x h torus by enumeration.
fn ising_exact(w: u32, h: u32, temperature: f64) -> (f64, f64) {
    let n = (w * h) as usize;
    let pi = boltzmann(w, h, temperature, 0.0);
    let (mut e, mut m) = (0.0, 0.0);
    for (s, &p) in pi.iter().enumerate() {
        let spins = decode(s, n);
        e += p * ising_energy(w, h, &spins, 0.0) / n as f64;
        m += p * (spins.iter().map(|&x| f64::from(x)).sum::<f64>() / n as f64).abs();
    }
    (e, m)
}

/// Batch means: split a series into 100 batches and use their spread as the error.
fn batch_mean(series: &[f64]) -> (f64, f64) {
    let size = series.len() / 100;
    let batches: Vec<f64> = series
        .chunks_exact(size)
        .map(|b| b.iter().sum::<f64>() / size as f64)
        .collect();
    mean_and_se(&batches)
}

#[test]
fn ising_4x4_averages_match_exact_enumeration() {
    for (temperature, seed) in [(1.5, 1), (2.269, 2), (3.5, 3)] {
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
        let ((me, se_e), (mm, se_m)) = (batch_mean(&e), batch_mean(&m));
        assert!(
            (me - exact_e).abs() <= Z * se_e,
            "T={temperature}: <e> {me} vs {exact_e} (se {se_e})"
        );
        assert!(
            (mm - exact_m).abs() <= Z * se_m,
            "T={temperature}: <|m|> {mm} vs {exact_m} (se {se_m})"
        );
    }
}

#[test]
fn ising_spontaneous_magnetization_matches_yang() {
    // Yang (1952): M = (1 - sinh(2/T)^-4)^(1/8) below T_c = 2 / ln(1 + sqrt 2).
    // Finite-size tolerance 0.01 on a 32 x 32 torus started from all spins up.
    for temperature in [1.5f64, 1.8] {
        let exact = (1.0 - (2.0 / temperature).sinh().powi(-4)).powf(0.125);
        let mut model = Ising::from_spins(32, 32, vec![1; 1024], temperature, 0.0, 11).unwrap();
        model.run(200);
        let mut m = Vec::new();
        for _ in 0..1_000 {
            model.step();
            m.push(model.observe().magnetization_per_spin.abs());
        }
        let (mean, _) = mean_and_se(&m);
        assert!(
            (mean - exact).abs() <= 0.01,
            "T={temperature}: {mean} vs {exact}"
        );
    }
}

// ------------------------------------------------------------ Percolation

/// Breadth-first labeling: (clusters, largest, spanning, label per site).
fn bfs_clusters(w: u32, h: u32, open: &[bool]) -> (u32, u32, bool, Vec<Option<u32>>) {
    let n = (w * h) as usize;
    let mut label = vec![None; n];
    let (mut clusters, mut largest, mut spanning) = (0, 0, false);
    for start in 0..n {
        if !open[start] || label[start].is_some() {
            continue;
        }
        clusters += 1;
        let (mut size, mut top, mut bottom) = (0, false, false);
        let mut queue = VecDeque::from([start]);
        label[start] = Some(start as u32);
        while let Some(c) = queue.pop_front() {
            size += 1;
            let (x, y) = (c as u32 % w, c as u32 / w);
            top |= y == 0;
            bottom |= y == h - 1;
            let mut next = Vec::new();
            if x > 0 {
                next.push(c - 1);
            }
            if x + 1 < w {
                next.push(c + 1);
            }
            if y > 0 {
                next.push(c - w as usize);
            }
            if y + 1 < h {
                next.push(c + w as usize);
            }
            for o in next {
                if open[o] && label[o].is_none() {
                    label[o] = Some(start as u32);
                    queue.push_back(o);
                }
            }
        }
        largest = largest.max(size);
        spanning |= top && bottom;
    }
    (clusters, largest, spanning, label)
}

#[derive(Debug)]
struct PercolationCase {
    width: u32,
    height: u32,
    seed: u64,
}

fn percolation_property(c: &PercolationCase) -> Result<(), String> {
    let mut model = Percolation::new(c.width, c.height, c.seed).map_err(String::from)?;
    let n = (c.width * c.height) as usize;
    let order = model.opening_order().to_vec();
    let mut sorted = order.clone();
    sorted.sort_unstable();
    ensure!(
        sorted == (0..n as u32).collect::<Vec<_>>(),
        "order is not a permutation"
    );
    let mut open = vec![false; n];
    for k in 0..=n {
        let stats = model.observe();
        let (clusters, largest, spanning, labels) = bfs_clusters(c.width, c.height, &open);
        ensure!(stats.open_sites as usize == k, "open count");
        ensure!(
            model.snapshot() == open.iter().map(|&o| u8::from(o)).collect::<Vec<_>>(),
            "k={k}: open set"
        );
        ensure!(
            stats.clusters == clusters,
            "k={k}: clusters {} != {clusters}",
            stats.clusters
        );
        ensure!(
            stats.largest_cluster == largest,
            "k={k}: largest {} != {largest}",
            stats.largest_cluster
        );
        ensure!(stats.spanning == spanning, "k={k}: spanning");
        ensure!(model.labels() == labels, "k={k}: labels");
        if k < n {
            open[order[k] as usize] = true;
            model.step();
        }
    }
    model.step();
    ensure!(
        model.observe().open_sites as usize == n,
        "stepping past full changed state"
    );
    Ok(())
}

#[test]
fn percolation_matches_breadth_first_clusters() {
    check(
        BINARY,
        "percolation_matches_breadth_first_clusters",
        CASES,
        |g: &mut Gen| PercolationCase {
            width: g.range(1, 7),
            height: g.range(1, 7),
            seed: g.seed(),
        },
        percolation_property,
    );
}

/// N_span(k): number of k-site configurations of a w x h lattice that span.
fn spanning_counts(w: u32, h: u32) -> Vec<u64> {
    let n = (w * h) as usize;
    let mut counts = vec![0u64; n + 1];
    for s in 0..1usize << n {
        let open: Vec<bool> = (0..n).map(|i| (s >> i) & 1 == 1).collect();
        if bfs_clusters(w, h, &open).2 {
            counts[s.count_ones() as usize] += 1;
        }
    }
    counts
}

fn binomial(n: u64, k: u64) -> u64 {
    (0..k).fold(1, |acc, i| acc * (n - i) / (i + 1))
}

#[test]
fn percolation_spanning_matches_exact_enumeration() {
    // Exact facts on 3x3: spanning needs at least 3 sites; with k = 3 only the
    // 3 straight columns span among C(9, 3) = 84 sets.
    let c3 = spanning_counts(3, 3);
    assert_eq!(&c3[..4], &[0, 0, 0, 3]);
    assert_eq!(c3[9], 1);
    // Canonical ensemble on 4x4: after k openings the open set is a uniform
    // k-subset, so P(span | k) = N_span(k) / C(16, k).
    let exact = spanning_counts(4, 4);
    let runs = 20_000u64;
    let mut hits = [0u64; 17];
    for seed in 0..runs {
        let mut model = Percolation::new(4, 4, seed).unwrap();
        for k in 0..=16 {
            hits[k] += u64::from(model.observe().spanning);
            model.step();
        }
    }
    for k in 0..=16usize {
        let p = exact[k] as f64 / binomial(16, k as u64) as f64;
        let estimate = hits[k] as f64 / runs as f64;
        let se = (p * (1.0 - p) / runs as f64).sqrt();
        if se == 0.0 {
            assert_eq!(estimate, p, "k={k}");
        } else {
            assert!((estimate - p).abs() <= Z * se, "k={k}: {estimate} vs {p}");
        }
    }
}

#[test]
fn percolation_threshold_is_near_known_value() {
    // Site percolation on the square lattice: p_c = 0.592746... (numerical).
    // On a 48 x 48 lattice the mean occupation at first spanning lies within
    // 0.02 of p_c (finite-size tolerance fixed in advance).
    let mut first = Vec::new();
    for seed in 0..200 {
        let mut model = Percolation::new(48, 48, seed).unwrap();
        while !model.observe().spanning {
            model.step();
        }
        first.push(model.observe().occupation);
    }
    let (mean, _) = mean_and_se(&first);
    assert!((mean - 0.592_746).abs() <= 0.02, "mean threshold {mean}");
}
