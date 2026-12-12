//! Run a paired experiment; stdout is a single JSON report.
use abmseed_models::{Schelling, compare};
use serde_json::json;
fn main() -> Result<(), &'static str> {
    let seeds: Vec<_> = (0..100).collect();
    let c = compare(256, 256, 80, [30, 40], &seeds, 100)?;
    let biggest = c
        .pairs
        .iter()
        .filter_map(|pair| Some((pair.seed, pair.delta?.abs())))
        .max_by(|a, b| a.1.total_cmp(&b.1))
        .ok_or("no paired observations")?;
    let town = Schelling::new(c.width, c.height, c.density, c.thresholds[0], biggest.0)?;
    let first = town.first_divergence(c.thresholds[1], c.steps)?;
    println!(
        "{}",
        json!({"experiment":c,"largest_abs_delta_seed":biggest.0.to_string(),
    "first_divergence":first,"arch":std::env::consts::ARCH,"os":std::env::consts::OS,
    "rng":"splitmix64-keyed-v1","update":"synchronous-v1"})
    );
    Ok(())
}
