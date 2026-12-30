//! Compare model trajectories against a synthetic reference series.
//! Run with `cargo run -p abmseed-models --example correlate_synthetic`.
use abmseed_core::pearson_correlation;
use abmseed_models::{Model, Schelling};

fn trajectory(threshold: u8, seed: u64) -> Result<Vec<f64>, &'static str> {
    let mut town = Schelling::new(32, 32, 80, threshold, seed)?;
    let mut shares = vec![
        town.observe()
            .same_neighbor_share
            .ok_or("no occupied neighbor pairs")?,
    ];
    for _ in 0..5 {
        shares.push(
            town.run(5)
                .same_neighbor_share
                .ok_or("no occupied neighbor pairs")?,
        );
    }
    Ok(shares)
}

fn compare_candidates() -> Result<Vec<(u8, f64)>, &'static str> {
    // The reference is simulated data, not observations of a real population.
    let reference = trajectory(40, 17)?;
    [20, 40, 60]
        .into_iter()
        .map(|threshold| {
            let candidate = trajectory(threshold, 17)?;
            let correlation =
                pearson_correlation(&candidate, &reference).ok_or("undefined correlation")?;
            Ok((threshold, correlation))
        })
        .collect()
}

fn main() -> Result<(), &'static str> {
    println!("threshold,pearson_correlation");
    for (threshold, correlation) in compare_candidates()? {
        println!("{threshold},{correlation:.8}");
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn synthetic_reference_correlates_with_itself() {
        let results = compare_candidates().unwrap();
        assert_eq!(results.len(), 3);
        assert!((results[1].1 - 1.0).abs() < 1e-12);
        assert!(
            results
                .iter()
                .all(|(_, value)| (-1.0..=1.0).contains(value))
        );
        assert_eq!(results, compare_candidates().unwrap());
    }
}
