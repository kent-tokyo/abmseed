use abmseed_core::sample;
use serde::{Deserialize, Serialize};

use crate::ParameterSpace;

/// Elementary-effect statistics of one parameter on one output.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MorrisEffect {
    pub parameter: String,
    pub output: usize,
    /// Mean elementary effect (signed).
    pub mu: f64,
    /// Mean absolute elementary effect: overall importance.
    pub mu_star: f64,
    /// Standard deviation of the effects: non-linearity or interactions.
    pub sigma: f64,
}

/// Morris screening with `trajectories` one-at-a-time trajectories on a
/// grid of `levels` levels (even, at least 2). Effects are per unit of the
/// parameter's range, so parameters in different units are comparable.
/// `model` returns a fixed-length vector of outputs; evaluations run
/// through [`abmseed_core::sweep`]. Costs `trajectories * (k + 1)` evaluations.
pub fn morris(
    space: &ParameterSpace,
    trajectories: usize,
    levels: u32,
    seed: u64,
    model: impl Fn(&[f64]) -> Vec<f64> + Sync + Send,
) -> Result<Vec<MorrisEffect>, &'static str> {
    space.validate()?;
    if levels < 2 || levels % 2 == 1 {
        return Err("levels must be even and at least 2");
    }
    if trajectories < 2 {
        return Err("at least two trajectories are required");
    }
    let k = space.len();
    let delta = f64::from(levels) / (2.0 * f64::from(levels - 1));
    let grid = |level: u32| f64::from(level) / f64::from(levels - 1);
    // Build trajectories in the unit cube: a random base on the lower half
    // of the grid, then each parameter moves by +delta in a random order.
    let mut points = Vec::new();
    let mut moves = Vec::new();
    for t in 0..trajectories {
        let mut unit: Vec<f64> = (0..k)
            .map(|d| grid(sample(seed, t as u64, d as u32, 0x4d4f_0000, levels / 2)))
            .collect();
        let mut order: Vec<usize> = (0..k).collect();
        for i in (1..k).rev() {
            order.swap(
                i,
                sample(seed, t as u64, i as u32, 0x4d4f_0001, i as u32 + 1) as usize,
            );
        }
        points.push(space.at(&unit));
        for &d in &order {
            unit[d] += delta;
            points.push(space.at(&unit));
            moves.push(d);
        }
    }
    let indices: Vec<u64> = (0..points.len() as u64).collect();
    let outputs = abmseed_core::sweep(&indices, |i| model(&points[i as usize]));
    let m = outputs.first().map_or(0, Vec::len);
    if m == 0 || outputs.iter().any(|o| o.len() != m) {
        return Err("model must return the same non-empty number of outputs every time");
    }
    let mut effects = vec![vec![Vec::with_capacity(trajectories); m]; k];
    for t in 0..trajectories {
        for step in 0..k {
            let before = &outputs[t * (k + 1) + step];
            let after = &outputs[t * (k + 1) + step + 1];
            let d = moves[t * k + step];
            for o in 0..m {
                effects[d][o].push((after[o] - before[o]) / delta);
            }
        }
    }
    let mut result = Vec::new();
    for (d, per_output) in effects.into_iter().enumerate() {
        for (o, e) in per_output.into_iter().enumerate() {
            let n = e.len() as f64;
            let mu = e.iter().sum::<f64>() / n;
            let mu_star = e.iter().map(|x| x.abs()).sum::<f64>() / n;
            let sigma = (e.iter().map(|x| (x - mu).powi(2)).sum::<f64>() / (n - 1.0)).sqrt();
            result.push(MorrisEffect {
                parameter: space.parameters[d].name.clone(),
                output: o,
                mu,
                mu_star,
                sigma,
            });
        }
    }
    Ok(result)
}
