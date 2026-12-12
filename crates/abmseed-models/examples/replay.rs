//! Write a versioned experiment to stdout or replay one from stdin.
use abmseed_models::{ExperimentRecord, json};
use std::{error::Error, io};

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args().skip(1);
    match (args.next().as_deref(), args.next(), args.next()) {
        (Some("create"), Some(seed), None) => {
            let record = ExperimentRecord::new(256, 256, 80, [30, 40], seed.parse()?, 100)?;
            println!("{}", json(&record));
        }
        (Some("run"), None, None) => {
            let record: ExperimentRecord = serde_json::from_reader(io::stdin().lock())?;
            println!("{}", json(&record.replay()?));
        }
        _ => return Err("usage: replay create SEED | replay run < RECORD.json".into()),
    }
    Ok(())
}
