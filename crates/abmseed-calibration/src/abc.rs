use abmseed_core::draw;
use serde::{Deserialize, Serialize};

use crate::ParameterSpace;

const STREAM_PRIOR: u32 = 0x4142_0000;
const STREAM_ANCESTOR: u32 = 0x4142_0001;
const STREAM_KERNEL: u32 = 0x4142_0002;
const STREAM_MODEL: u32 = 0x4142_0003;

fn unit(seed: u64, generation: u64, attempt: u32, stream: u32) -> f64 {
    (draw(seed, generation, attempt, stream) >> 11) as f64 / (1u64 << 53) as f64
}

/// Settings of [`abc_smc`].
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AbcOptions {
    /// Accepted particles per generation.
    pub particles: usize,
    /// Generations after the prior sample (each with a smaller tolerance).
    pub generations: usize,
    /// The next tolerance is this quantile of the current distances (0 < q < 1).
    pub quantile: f64,
    /// Stop early once the tolerance falls to this value.
    pub min_tolerance: f64,
    /// Stop early once the acceptance rate of a generation falls below this.
    pub min_acceptance: f64,
    /// Upper bound on model runs across all generations.
    pub max_simulations: usize,
    pub seed: u64,
}

impl Default for AbcOptions {
    fn default() -> Self {
        Self {
            particles: 500,
            generations: 8,
            quantile: 0.5,
            min_tolerance: 0.0,
            min_acceptance: 0.01,
            max_simulations: 1_000_000,
            seed: 0,
        }
    }
}

/// A weighted sample from the approximate posterior.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Particle {
    pub values: Vec<f64>,
    /// Normalized importance weight.
    pub weight: f64,
    pub distance: f64,
}

/// One population of [`abc_smc`].
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AbcGeneration {
    /// Distances of accepted particles are at most this (infinite for the prior).
    pub tolerance: f64,
    pub particles: Vec<Particle>,
    /// Model runs spent on this generation.
    pub simulations: usize,
    /// Effective sample size `1 / sum(w^2)`.
    pub effective_size: f64,
}

impl AbcGeneration {
    pub fn acceptance_rate(&self) -> f64 {
        self.particles.len() as f64 / self.simulations as f64
    }

    /// Weighted posterior mean of each parameter.
    pub fn mean(&self) -> Vec<f64> {
        let k = self.particles[0].values.len();
        (0..k)
            .map(|d| self.particles.iter().map(|p| p.weight * p.values[d]).sum())
            .collect()
    }

    /// Weighted posterior variance of each parameter.
    pub fn variance(&self) -> Vec<f64> {
        let mean = self.mean();
        (0..mean.len())
            .map(|d| {
                self.particles
                    .iter()
                    .map(|p| p.weight * (p.values[d] - mean[d]).powi(2))
                    .sum()
            })
            .collect()
    }

    /// Weighted quantile of one parameter (`q` in [0, 1]).
    pub fn quantile(&self, parameter: usize, q: f64) -> f64 {
        let mut v: Vec<(f64, f64)> = self
            .particles
            .iter()
            .map(|p| (p.values[parameter], p.weight))
            .collect();
        v.sort_by(|a, b| a.0.total_cmp(&b.0));
        let mut acc = 0.0;
        for &(x, w) in &v {
            acc += w;
            if acc >= q {
                return x;
            }
        }
        v.last().map_or(f64::NAN, |p| p.0)
    }
}

/// Result of [`abc_smc`]: every generation, the last being the final posterior.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AbcResult {
    pub parameters: Vec<String>,
    pub generations: Vec<AbcGeneration>,
    /// Why the run stopped: "generations", "min_tolerance", "min_acceptance" or "max_simulations".
    pub stopped: String,
}

impl AbcResult {
    pub fn posterior(&self) -> &AbcGeneration {
        self.generations
            .last()
            .expect("at least the prior generation")
    }

    pub fn simulations(&self) -> usize {
        self.generations.iter().map(|g| g.simulations).sum()
    }
}

/// Scaled Euclidean distance `sqrt(sum(((s - o) / scale)^2))`.
fn distance(simulated: &[f64], observed: &[f64], scale: &[f64]) -> f64 {
    simulated
        .iter()
        .zip(observed)
        .zip(scale)
        .map(|((s, o), c)| ((s - o) / c).powi(2))
        .sum::<f64>()
        .sqrt()
}

/// Standard normal from two uniforms (Box-Muller).
fn normal(u1: f64, u2: f64) -> f64 {
    (-2.0 * (1.0 - u1).ln()).sqrt() * (std::f64::consts::TAU * u2).cos()
}

/// Approximate Bayesian computation with sequential Monte Carlo
/// (Beaumont et al. 2009, adaptive tolerances as in Del Moral et al. 2012).
///
/// The prior is uniform on `space`. `model(values, seed)` returns summary
/// statistics, compared with `observed` by the Euclidean distance after
/// dividing each by `scale`. Generation 0 samples the prior; each later
/// generation sets its tolerance to the `quantile` of the previous distances,
/// draws ancestors by weight, perturbs them with a Gaussian kernel whose
/// variance is twice the weighted posterior variance, and keeps proposals
/// inside the bounds within the tolerance.
///
/// Proposals are made in batches through [`abmseed::sweep`] and accepted in
/// proposal order, so the result is identical with or without the
/// `parallel` feature. Every proposal has its own model seed.
pub fn abc_smc(
    space: &ParameterSpace,
    observed: &[f64],
    scale: &[f64],
    options: &AbcOptions,
    model: impl Fn(&[f64], u64) -> Vec<f64> + Sync + Send,
) -> Result<AbcResult, &'static str> {
    space.validate()?;
    if observed.is_empty() || scale.len() != observed.len() {
        return Err("observed and scale must have the same non-zero length");
    }
    if scale.iter().any(|&s| !(s > 0.0 && s.is_finite())) || observed.iter().any(|o| !o.is_finite())
    {
        return Err("scale must be positive and observed values finite");
    }
    if options.particles < 2 || !(options.quantile > 0.0 && options.quantile < 1.0) {
        return Err("need at least two particles and 0 < quantile < 1");
    }
    let (k, n, seed) = (space.len(), options.particles, options.seed);
    let mut budget = options.max_simulations;
    let run = |generation: u64, proposals: &[Vec<f64>], first: u32| {
        let ids: Vec<u64> = (0..proposals.len() as u64).collect();
        abmseed::sweep(&ids, |i| {
            let attempt = first + i as u32;
            let out = model(
                &proposals[i as usize],
                draw(seed, generation, attempt, STREAM_MODEL),
            );
            if out.len() == observed.len() {
                distance(&out, observed, scale)
            } else {
                f64::NAN
            }
        })
    };

    // Generation 0: the prior.
    if budget < n {
        return Err("max_simulations is smaller than one generation");
    }
    let prior: Vec<Vec<f64>> = (0..n as u32)
        .map(|a| {
            let u: Vec<f64> = (0..k as u32)
                .map(|d| unit(seed, 0, a * k as u32 + d, STREAM_PRIOR))
                .collect();
            space.at(&u)
        })
        .collect();
    let distances = run(0, &prior, 0);
    if distances.iter().any(|d| d.is_nan()) {
        return Err("model must return as many statistics as observed, all finite");
    }
    budget -= n;
    let mut generations = vec![AbcGeneration {
        tolerance: f64::INFINITY,
        particles: prior
            .into_iter()
            .zip(distances)
            .map(|(values, distance)| Particle {
                values,
                weight: 1.0 / n as f64,
                distance,
            })
            .collect(),
        simulations: n,
        effective_size: n as f64,
    }];
    let mut stopped = "generations";
    let widths: Vec<f64> = space.parameters.iter().map(|p| p.max - p.min).collect();

    for g in 1..=options.generations as u64 {
        let previous = generations.last().unwrap();
        let mut sorted: Vec<f64> = previous.particles.iter().map(|p| p.distance).collect();
        sorted.sort_by(f64::total_cmp);
        let tolerance = sorted[((n - 1) as f64 * options.quantile).floor() as usize];
        let sd: Vec<f64> = previous
            .variance()
            .iter()
            .zip(&widths)
            .map(|(&v, &w)| (2.0 * v).sqrt().max(w * 1e-9))
            .collect();
        let cumulative: Vec<f64> = previous
            .particles
            .iter()
            .scan(0.0, |acc, p| {
                *acc += p.weight;
                Some(*acc)
            })
            .collect();
        let total_weight = *cumulative.last().unwrap();
        let mut accepted: Vec<(Vec<f64>, f64)> = Vec::with_capacity(n);
        let mut attempts = 0u32;
        let mut spent = 0usize;
        let mut out_of_budget = false;
        while accepted.len() < n {
            let batch = (n - accepted.len()).max(16).min(budget);
            // Proposals outside the bounds cost no model run; cap them too.
            if batch == 0 || attempts as usize > options.max_simulations.saturating_mul(10) {
                out_of_budget = true;
                break;
            }
            // Proposals outside the bounds are rejected without a model run.
            let mut proposals = Vec::with_capacity(batch);
            let mut slots = Vec::with_capacity(batch);
            for a in attempts..attempts + batch as u32 {
                let u = unit(seed, g, a, STREAM_ANCESTOR) * total_weight;
                let ancestor = cumulative.partition_point(|&c| c <= u).min(n - 1);
                let values: Vec<f64> = (0..k)
                    .map(|d| {
                        let s = 2 * (a as u64 * k as u64 + d as u64);
                        let z = normal(
                            unit(seed, g, s as u32, STREAM_KERNEL),
                            unit(seed, g, s as u32 + 1, STREAM_KERNEL),
                        );
                        previous.particles[ancestor].values[d] + sd[d] * z
                    })
                    .collect();
                let inside = values
                    .iter()
                    .zip(&space.parameters)
                    .all(|(v, p)| *v >= p.min && *v <= p.max);
                slots.push(inside.then_some(proposals.len()));
                if inside {
                    proposals.push(values);
                }
            }
            // Model seeds are numbered from the batch start, so every proposal
            // keeps its own seed whatever the thread count.
            let dist = run(g, &proposals, attempts);
            budget -= proposals.len();
            spent += proposals.len();
            for slot in slots.into_iter().flatten() {
                if accepted.len() < n && dist[slot] <= tolerance {
                    accepted.push((proposals[slot].clone(), dist[slot]));
                }
            }
            attempts += batch as u32;
        }
        if out_of_budget {
            stopped = "max_simulations";
            break;
        }
        // Importance weights for a uniform prior: 1 / sum_j w_j K(theta | theta_j).
        let mut weights: Vec<f64> = accepted
            .iter()
            .map(|(theta, _)| {
                let density: f64 = previous
                    .particles
                    .iter()
                    .map(|p| {
                        let e: f64 = (0..k)
                            .map(|d| ((theta[d] - p.values[d]) / sd[d]).powi(2))
                            .sum();
                        p.weight * (-0.5 * e).exp()
                    })
                    .sum();
                1.0 / density.max(f64::MIN_POSITIVE)
            })
            .collect();
        let sum: f64 = weights.iter().sum();
        weights.iter_mut().for_each(|w| *w /= sum);
        let effective_size = 1.0 / weights.iter().map(|w| w * w).sum::<f64>();
        generations.push(AbcGeneration {
            tolerance,
            particles: accepted
                .into_iter()
                .zip(weights)
                .map(|((values, distance), weight)| Particle {
                    values,
                    weight,
                    distance,
                })
                .collect(),
            simulations: spent,
            effective_size,
        });
        let last = generations.last().unwrap();
        if tolerance <= options.min_tolerance {
            stopped = "min_tolerance";
            break;
        }
        if last.acceptance_rate() < options.min_acceptance {
            stopped = "min_acceptance";
            break;
        }
    }
    Ok(AbcResult {
        parameters: space.names().into_iter().map(String::from).collect(),
        generations,
        stopped: stopped.into(),
    })
}
