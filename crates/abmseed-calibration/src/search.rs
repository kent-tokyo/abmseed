use abmseed_core::draw;
use serde::{Deserialize, Serialize};

use crate::ParameterSpace;

/// How [`calibrate`] refines the best point of the initial hypercube.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CalibrationMethod {
    /// Compass pattern search: moves one parameter at a time, which is exact
    /// and cheap when parameters act separately.
    #[default]
    PatternSearch,
    /// Matrix adaptation evolution strategy (MA-ES, Beyer and Sendhoff 2017):
    /// learns correlations between parameters, so it follows narrow diagonal
    /// valleys. Uses the same evaluation budget as the pattern search at most,
    /// `2 * parameters * refinement_rounds`.
    Evolution,
}

/// Search settings for [`calibrate`].
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct CalibrationOptions {
    /// Points in the initial Latin hypercube.
    pub initial_points: usize,
    /// Refinement after the hypercube: rounds of compass pattern search, or
    /// the same budget of evaluations for the evolution strategy.
    pub refinement_rounds: usize,
    /// First pattern step as a share of each parameter's range.
    pub initial_step: f64,
    /// Seed of the hypercube design (not of the model).
    pub design_seed: u64,
    /// Refinement method.
    #[serde(default)]
    pub method: CalibrationMethod,
}

impl Default for CalibrationOptions {
    fn default() -> Self {
        Self {
            initial_points: 32,
            refinement_rounds: 12,
            initial_step: 0.125,
            design_seed: 0,
            method: CalibrationMethod::PatternSearch,
        }
    }
}

/// One evaluated candidate.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Evaluation {
    pub values: Vec<f64>,
    pub loss: f64,
}

/// Outcome of [`calibrate`].
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CalibrationResult {
    pub names: Vec<String>,
    pub best: Evaluation,
    /// Every evaluation in the order made, for diagnostics and plots.
    pub evaluations: Vec<Evaluation>,
}

impl CalibrationResult {
    /// Evaluations sorted by loss, best first.
    pub fn ranked(&self) -> Vec<&Evaluation> {
        let mut ranked: Vec<&Evaluation> = self.evaluations.iter().collect();
        ranked.sort_by(|a, b| a.loss.total_cmp(&b.loss));
        ranked
    }
}

fn evaluate(
    points: Vec<Vec<f64>>,
    objective: &(impl Fn(&[f64]) -> f64 + Sync + Send),
) -> Vec<Evaluation> {
    let indices: Vec<u64> = (0..points.len() as u64).collect();
    let losses = abmseed_core::sweep(&indices, |i| objective(&points[i as usize]));
    points
        .into_iter()
        .zip(losses)
        .map(|(values, loss)| Evaluation { values, loss })
        .collect()
}

fn better(a: &Evaluation, b: &Evaluation) -> bool {
    // Non-finite losses never win; ties keep the earlier point.
    a.loss.is_finite() && (!b.loss.is_finite() || a.loss < b.loss)
}

/// Minimize `objective` over `space`: evaluate a Latin hypercube, then run
/// compass pattern search from the best point, halving the step whenever no
/// neighbour improves. Deterministic for a deterministic objective. The
/// objective should average enough seeds that noise does not dominate.
pub fn calibrate(
    space: &ParameterSpace,
    options: CalibrationOptions,
    objective: impl Fn(&[f64]) -> f64 + Sync + Send,
) -> Result<CalibrationResult, &'static str> {
    space.validate()?;
    if options.initial_points == 0 {
        return Err("at least one initial point is required");
    }
    if !(options.initial_step > 0.0 && options.initial_step <= 1.0) {
        return Err("initial step must be in (0, 1]");
    }
    let mut evaluations = evaluate(
        space.latin_hypercube(options.initial_points, options.design_seed),
        &objective,
    );
    let mut best = evaluations[0].clone();
    for e in &evaluations[1..] {
        if better(e, &best) {
            best = e.clone();
        }
    }
    match options.method {
        CalibrationMethod::PatternSearch => {
            pattern_search(space, options, &objective, &mut best, &mut evaluations)
        }
        CalibrationMethod::Evolution => {
            evolve(space, options, &objective, &mut best, &mut evaluations)
        }
    }
    Ok(CalibrationResult {
        names: space.names().into_iter().map(String::from).collect(),
        best,
        evaluations,
    })
}

fn pattern_search(
    space: &ParameterSpace,
    options: CalibrationOptions,
    objective: &(impl Fn(&[f64]) -> f64 + Sync + Send),
    best: &mut Evaluation,
    evaluations: &mut Vec<Evaluation>,
) {
    let mut step = options.initial_step;
    for _ in 0..options.refinement_rounds {
        let mut neighbours = Vec::new();
        for (d, p) in space.parameters.iter().enumerate() {
            for sign in [-1.0, 1.0] {
                let mut values = best.values.clone();
                values[d] = (values[d] + sign * step * (p.max - p.min)).clamp(p.min, p.max);
                if values[d] != best.values[d] {
                    neighbours.push(values);
                }
            }
        }
        let results = evaluate(neighbours, objective);
        let mut improved = false;
        for e in &results {
            if better(e, best) {
                *best = e.clone();
                improved = true;
            }
        }
        evaluations.extend(results);
        if !improved {
            step /= 2.0;
        }
    }
}

const STREAM_EVOLUTION: u32 = 0x4553_0000;

/// Standard normal by Box-Muller, fixed by the seed, generation and index.
fn normal(seed: u64, generation: u64, index: u32) -> f64 {
    let unit = |i| (draw(seed, generation, i, STREAM_EVOLUTION) >> 11) as f64 / (1u64 << 53) as f64;
    (-2.0 * (1.0 - unit(2 * index)).ln()).sqrt()
        * (std::f64::consts::TAU * unit(2 * index + 1)).cos()
}

/// Fold a coordinate back into `[0, 1]` by reflecting at the bounds.
fn reflect(u: f64) -> f64 {
    let folded = u.rem_euclid(2.0);
    if folded > 1.0 { 2.0 - folded } else { folded }
}

fn norm_squared(v: &[f64]) -> f64 {
    v.iter().map(|x| x * x).sum()
}

/// MA-ES in the unit cube, started at the best point so far.
fn evolve(
    space: &ParameterSpace,
    options: CalibrationOptions,
    objective: &(impl Fn(&[f64]) -> f64 + Sync + Send),
    best: &mut Evaluation,
    evaluations: &mut Vec<Evaluation>,
) {
    let n = space.len();
    let dim = n as f64;
    let lambda = 4 + (3.0 * dim.ln()).floor() as usize;
    let mu = lambda / 2;
    let mut weights: Vec<f64> = (1..=mu)
        .map(|i| (mu as f64 + 0.5).ln() - (i as f64).ln())
        .collect();
    let sum: f64 = weights.iter().sum();
    weights.iter_mut().for_each(|w| *w /= sum);
    let mu_eff = 1.0 / norm_squared(&weights);
    let c_sigma = (mu_eff + 2.0) / (dim + mu_eff + 5.0);
    let c_one = 2.0 / ((dim + 1.3).powi(2) + mu_eff);
    let c_mu =
        (2.0 * (mu_eff - 2.0 + 1.0 / mu_eff) / ((dim + 2.0).powi(2) + mu_eff)).min(1.0 - c_one);
    let damping = 1.0 + c_sigma + 2.0 * (((mu_eff - 1.0) / (dim + 1.0)).sqrt() - 1.0).max(0.0);
    let expected_norm = dim.sqrt() * (1.0 - 1.0 / (4.0 * dim) + 1.0 / (21.0 * dim * dim));

    let mut mean: Vec<f64> = space
        .parameters
        .iter()
        .zip(&best.values)
        .map(|(p, &v)| p.position(v))
        .collect();
    let mut sigma = options.initial_step;
    let mut matrix: Vec<Vec<f64>> = (0..n)
        .map(|i| (0..n).map(|j| f64::from(u8::from(i == j))).collect())
        .collect();
    let mut path = vec![0.0; n];
    let times = |m: &[Vec<f64>], v: &[f64]| -> Vec<f64> {
        m.iter()
            .map(|row| row.iter().zip(v).map(|(a, b)| a * b).sum())
            .collect()
    };
    let mut budget = 2 * n * options.refinement_rounds;
    let mut generation = 0u64;
    while budget > 0 && sigma > 1e-12 {
        let count = lambda.min(budget);
        budget -= count;
        let samples: Vec<(Vec<f64>, Vec<f64>)> = (0..count)
            .map(|k| {
                let z: Vec<f64> = (0..n)
                    .map(|d| normal(options.design_seed, generation, (k * n + d) as u32))
                    .collect();
                let step = times(&matrix, &z);
                let point = mean
                    .iter()
                    .zip(&step)
                    .map(|(&m, &s)| reflect(m + sigma * s))
                    .collect();
                (z, point)
            })
            .collect();
        let results = evaluate(
            samples.iter().map(|(_, u)| space.at(u)).collect(),
            objective,
        );
        for e in &results {
            if better(e, best) {
                *best = e.clone();
            }
        }
        let mut order: Vec<usize> = (0..count).collect();
        // Non-finite losses rank last.
        let key = |i: usize| {
            let loss = results[i].loss;
            if loss.is_finite() {
                loss
            } else {
                f64::INFINITY
            }
        };
        order.sort_by(|&a, &b| key(a).total_cmp(&key(b)));
        evaluations.extend(results);
        if count < mu {
            break;
        }
        let selected = || order.iter().zip(&weights);
        mean = (0..n)
            .map(|d| selected().map(|(&k, &w)| w * samples[k].1[d]).sum())
            .collect();
        let z_mean: Vec<f64> = (0..n)
            .map(|d| selected().map(|(&k, &w)| w * samples[k].0[d]).sum())
            .collect();
        let gain = (mu_eff * c_sigma * (2.0 - c_sigma)).sqrt();
        for (p, z) in path.iter_mut().zip(&z_mean) {
            *p = (1.0 - c_sigma) * *p + gain * z;
        }
        // M <- M (I + c1/2 (p p^T - I) + cmu/2 (sum w z z^T - I))
        let update: Vec<Vec<f64>> = (0..n)
            .map(|i| {
                (0..n)
                    .map(|j| {
                        let identity = f64::from(u8::from(i == j));
                        let rank_mu: f64 = selected()
                            .map(|(&k, &w)| w * samples[k].0[i] * samples[k].0[j])
                            .sum();
                        identity
                            + 0.5 * c_one * (path[i] * path[j] - identity)
                            + 0.5 * c_mu * (rank_mu - identity)
                    })
                    .collect()
            })
            .collect();
        matrix = matrix
            .iter()
            .map(|row| {
                (0..n)
                    .map(|j| (0..n).map(|l| row[l] * update[l][j]).sum())
                    .collect()
            })
            .collect();
        sigma *= (c_sigma / damping * (norm_squared(&path).sqrt() / expected_norm - 1.0)).exp();
        sigma = sigma.min(1.0);
        generation += 1;
    }
}
