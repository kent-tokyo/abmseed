//! Run both implementations with the same explicit vacancy choices and tie-break draws.
use serde::Deserialize;
use std::{error::Error, fs::File, io::BufReader};

#[derive(Deserialize)]
pub(super) struct StepDraws {
    pub vacancy_indices: Vec<u32>,
    pub priorities: Vec<u64>,
    pub expected_positions: Vec<u32>,
}

#[derive(Deserialize)]
struct Fixture {
    side: u32,
    threshold: u8,
    initial_cells: Vec<u8>,
    steps: Vec<StepDraws>,
}

pub(super) fn run(mut args: impl Iterator<Item = String>) -> Result<(), Box<dyn Error>> {
    let file = args.next().ok_or("usage: --verify-draws FILE")?;
    if args.next().is_some() {
        return Err("usage: --verify-draws FILE".into());
    }
    let fixture: Fixture = serde_json::from_reader(BufReader::new(File::open(file)?))?;
    let steps = fixture.steps.len();
    if steps == 0 {
        return Err("at least one recorded step is required".into());
    }
    super::native_grid::verify_recorded(
        fixture.side,
        fixture.initial_cells,
        fixture.threshold,
        fixture.steps,
    )?;
    println!("Verified {steps} recorded steps in abmseed and krABMaga");
    Ok(())
}
