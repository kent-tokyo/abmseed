use serde::{Deserialize, Serialize};

use crate::ParameterSpace;

/// Search settings for [`calibrate`].
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct CalibrationOptions {
    /// Points in the initial Latin hypercube.
    pub initial_points: usize,
    /// Rounds of compass pattern search after the hypercube.
    pub refinement_rounds: usize,
    /// First pattern step as a share of each parameter's range.
    pub initial_step: f64,
    /// Seed of the hypercube design (not of the model).
    pub design_seed: u64,
}

impl Default for CalibrationOptions {
    fn default() -> Self {
        Self {
            initial_points: 32,
            refinement_rounds: 12,
            initial_step: 0.125,
            design_seed: 0,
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
    let losses = abmseed::sweep(&indices, |i| objective(&points[i as usize]));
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
        let results = evaluate(neighbours, &objective);
        let mut improved = false;
        for e in &results {
            if better(e, &best) {
                best = e.clone();
                improved = true;
            }
        }
        evaluations.extend(results);
        if !improved {
            step /= 2.0;
        }
    }
    Ok(CalibrationResult {
        names: space.names().into_iter().map(String::from).collect(),
        best,
        evaluations,
    })
}
