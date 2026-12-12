use abmseed_models::{Model, Schelling, SchellingCheckpoint};

#[test]
fn checkpoint_round_trip_preserves_agent_ids_and_trajectory() {
    let mut uninterrupted = Schelling::new(24, 18, 80, 45, u64::MAX).unwrap();
    uninterrupted.run(17);
    let encoded = serde_json::to_string(&uninterrupted.checkpoint()).unwrap();
    let checkpoint: SchellingCheckpoint = serde_json::from_str(&encoded).unwrap();
    let mut resumed = Schelling::from_checkpoint(checkpoint).unwrap();
    assert_eq!(uninterrupted.observe(), resumed.observe());
    assert_eq!(uninterrupted.agent_positions(), resumed.agent_positions());
    for _ in 0..20 {
        assert_eq!(uninterrupted.step_traced(), resumed.step_traced());
        assert_eq!(uninterrupted.snapshot(), resumed.snapshot());
        assert_eq!(uninterrupted.observe(), resumed.observe());
    }
}

#[test]
fn malformed_checkpoints_are_rejected() {
    let original = Schelling::new(4, 4, 80, 40, 1).unwrap().checkpoint();
    let mut invalid = original.clone();
    invalid.positions[1] = invalid.positions[0];
    assert!(Schelling::from_checkpoint(invalid).is_err());
    let mut invalid = original.clone();
    invalid.positions[0] = u32::MAX;
    assert!(Schelling::from_checkpoint(invalid).is_err());
    let mut invalid = original.clone();
    invalid.seed = "not a seed".into();
    assert!(Schelling::from_checkpoint(invalid).is_err());
    let mut invalid = original;
    invalid.format_version += 1;
    assert!(Schelling::from_checkpoint(invalid).is_err());
}
