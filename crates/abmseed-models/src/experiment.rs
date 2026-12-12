//! Versioned, replayable Schelling experiments.
use crate::{Decision, Model, Schelling, Stats};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentRecord {
    pub format_version: u32,
    pub engine_version: String,
    pub rng: String,
    pub update: String,
    pub width: u32,
    pub height: u32,
    pub density: u8,
    pub thresholds: [u8; 2],
    /// Decimal representation preserves all bits in JSON and JavaScript.
    pub seed: String,
    pub steps: u32,
    pub initial_fnv1a64: String,
}

/// An experiment plus caller-supplied source provenance.
/// The revision and dirty flag are descriptive and are not verified against
/// the running binary. A dirty tree requires preserving the changes separately.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentEnvelope {
    pub format_version: u32,
    pub source_revision: String,
    pub source_dirty: bool,
    pub record: ExperimentRecord,
}

impl ExperimentEnvelope {
    pub fn new(
        record: ExperimentRecord,
        revision: String,
        dirty: bool,
    ) -> Result<Self, &'static str> {
        let envelope = Self {
            format_version: 1,
            source_revision: revision,
            source_dirty: dirty,
            record,
        };
        envelope.validate()?;
        Ok(envelope)
    }
    fn validate(&self) -> Result<(), &'static str> {
        if self.format_version != 1 {
            return Err("unsupported envelope format");
        }
        if ![40, 64].contains(&self.source_revision.len())
            || !self
                .source_revision
                .bytes()
                .all(|byte| byte.is_ascii_hexdigit())
        {
            return Err("source revision must be a full hexadecimal Git object ID");
        }
        Ok(())
    }
    pub fn replay(&self) -> Result<Replay, &'static str> {
        self.validate()?;
        self.record.replay()
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct Divergence {
    pub tick: u64,
    pub baseline: Decision,
    pub treatment: Decision,
}
#[derive(Debug, Clone, Serialize)]
pub struct Replay {
    pub baseline: Stats,
    pub treatment: Stats,
    pub first_decision: Option<Divergence>,
    pub first_movement: Option<Divergence>,
}

fn fingerprint(bytes: &[u8]) -> String {
    let mut hash = 0xcbf29ce484222325u64;
    for &b in bytes {
        hash = (hash ^ u64::from(b)).wrapping_mul(0x100000001b3);
    }
    format!("{hash:016x}")
}
impl ExperimentRecord {
    pub fn new(
        width: u32,
        height: u32,
        density: u8,
        thresholds: [u8; 2],
        seed: u64,
        steps: u32,
    ) -> Result<Self, &'static str> {
        if thresholds.iter().any(|&t| t > 100) {
            return Err("invalid threshold");
        }
        let model = Schelling::new(width, height, density, thresholds[0], seed)?;
        Ok(Self {
            format_version: 1,
            engine_version: env!("CARGO_PKG_VERSION").into(),
            rng: "splitmix64-keyed-v1".into(),
            update: "synchronous-v1".into(),
            width,
            height,
            density,
            thresholds,
            seed: seed.to_string(),
            steps,
            initial_fnv1a64: fingerprint(model.snapshot()),
        })
    }
    pub fn replay(&self) -> Result<Replay, &'static str> {
        if self.format_version != 1 {
            return Err("unsupported record format");
        }
        if self.engine_version != env!("CARGO_PKG_VERSION") {
            return Err("engine version mismatch");
        }
        if self.rng != "splitmix64-keyed-v1" {
            return Err("random algorithm mismatch");
        }
        if self.update != "synchronous-v1" {
            return Err("update rule mismatch");
        }
        if self.thresholds.iter().any(|&t| t > 100) {
            return Err("invalid threshold");
        }
        let seed = self.seed.parse().map_err(|_| "invalid seed")?;
        let mut a = Schelling::new(
            self.width,
            self.height,
            self.density,
            self.thresholds[0],
            seed,
        )?;
        if fingerprint(a.snapshot()) != self.initial_fnv1a64 {
            return Err("initial state fingerprint mismatch");
        }
        let mut b = Schelling::new(
            self.width,
            self.height,
            self.density,
            self.thresholds[1],
            seed,
        )?;
        let (mut decision, mut movement) = (None, None);
        for tick in 1..=self.steps {
            let left = a.step_traced();
            let right = b.step_traced();
            for (x, y) in left.into_iter().zip(right) {
                if decision.is_none() && x != y {
                    decision = Some(Divergence {
                        tick: u64::from(tick),
                        baseline: x.clone(),
                        treatment: y.clone(),
                    });
                }
                let apos = if x.moved {
                    x.target.unwrap_or(x.from)
                } else {
                    x.from
                };
                let bpos = if y.moved {
                    y.target.unwrap_or(y.from)
                } else {
                    y.from
                };
                if movement.is_none() && apos != bpos {
                    movement = Some(Divergence {
                        tick: u64::from(tick),
                        baseline: x,
                        treatment: y,
                    });
                }
            }
        }
        Ok(Replay {
            baseline: a.observe(),
            treatment: b.observe(),
            first_decision: decision,
            first_movement: movement,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn serialized_record_replays_and_rejects_mismatches() {
        let r = ExperimentRecord::new(256, 256, 80, [30, 40], 75, 2).unwrap();
        let s = serde_json::to_string(&r).unwrap();
        let mut restored: ExperimentRecord = serde_json::from_str(&s).unwrap();
        let result = restored.replay().unwrap();
        let first = result.first_decision.unwrap();
        assert_eq!(
            (
                first.tick,
                first.baseline.id,
                first.baseline.same,
                first.baseline.occupied
            ),
            (1, 4, 3, 8)
        );
        assert!(!first.baseline.unhappy && first.treatment.unhappy);
        assert!(!first.baseline.moved && !first.treatment.moved);
        restored.initial_fnv1a64 = "wrong".into();
        assert_eq!(
            restored.replay().unwrap_err(),
            "initial state fingerprint mismatch"
        );
        restored.rng = "other".into();
        assert_eq!(restored.replay().unwrap_err(), "random algorithm mismatch");
    }

    #[test]
    fn provenance_round_trips_and_replays_existing_records() {
        let record = ExperimentRecord::new(10, 10, 80, [30, 40], u64::MAX, 2).unwrap();
        let expected = serde_json::to_value(record.replay().unwrap()).unwrap();
        let envelope = ExperimentEnvelope::new(record.clone(), "a".repeat(40), true).unwrap();
        let json = serde_json::to_string(&envelope).unwrap();
        let restored: ExperimentEnvelope = serde_json::from_str(&json).unwrap();
        assert!(restored.source_dirty);
        assert_eq!(
            serde_json::to_value(restored.replay().unwrap()).unwrap(),
            expected
        );
        assert!(ExperimentEnvelope::new(record.clone(), "abc".into(), false).is_err());
        assert!(ExperimentEnvelope::new(record, "x".repeat(64), false).is_err());
        let mut invalid = restored;
        invalid.format_version = 2;
        assert_eq!(invalid.replay().unwrap_err(), "unsupported envelope format");
    }
}
