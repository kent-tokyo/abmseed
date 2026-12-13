use super::pct;
use abmseed_models as m;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn create_record(
    width: u32,
    height: u32,
    density: u32,
    thresholds: Vec<u8>,
    seed: u64,
    steps: u32,
) -> Result<String, String> {
    let thresholds = thresholds
        .try_into()
        .map_err(|_| "expected two thresholds")?;
    Ok(m::json(&m::ExperimentRecord::new(
        width,
        height,
        pct(density)?,
        thresholds,
        seed,
        steps,
    )?))
}
#[wasm_bindgen]
pub fn replay_record(record: &str) -> Result<String, String> {
    let record: m::ExperimentRecord = serde_json::from_str(record).map_err(|e| e.to_string())?;
    Ok(m::json(&record.replay()?))
}

/// Attach caller-supplied source provenance to a JSON experiment record.
#[wasm_bindgen]
pub fn create_envelope(record: &str, revision: String, dirty: bool) -> Result<String, String> {
    let record: m::ExperimentRecord =
        serde_json::from_str(record).map_err(|error| error.to_string())?;
    Ok(m::json(&m::ExperimentEnvelope::new(
        record, revision, dirty,
    )?))
}

/// Replay a JSON envelope after validating its format and revision syntax.
#[wasm_bindgen]
pub fn replay_envelope(envelope: &str) -> Result<String, String> {
    let envelope: m::ExperimentEnvelope =
        serde_json::from_str(envelope).map_err(|error| error.to_string())?;
    Ok(m::json(&envelope.replay()?))
}
