use abmseed_models::{Exchange, ExchangeCheckpoint, Model};

#[test]
fn checkpoint_preserves_balances_and_future_steps() {
    let mut original = Exchange::new(64, 2, u64::MAX).unwrap();
    original.run(31);
    let json = serde_json::to_string(&original.checkpoint()).unwrap();
    let checkpoint: ExchangeCheckpoint = serde_json::from_str(&json).unwrap();
    let mut resumed = Exchange::from_checkpoint(checkpoint).unwrap();
    assert_eq!(resumed.balances(), original.balances());
    assert_eq!(resumed.observe(), original.observe());
    for _ in 0..50 {
        resumed.step();
        original.step();
        assert_eq!(resumed.balances(), original.balances());
        assert_eq!(resumed.observe(), original.observe());
    }
}

#[test]
fn rejects_invalid_checkpoints() {
    let checkpoint = Exchange::new(4, 1, 17).unwrap().checkpoint();
    let mut invalid = checkpoint.clone();
    invalid.balances[0] += 1;
    assert!(Exchange::from_checkpoint(invalid).is_err());
    let mut invalid = checkpoint.clone();
    invalid.balances[0] = u64::MAX;
    assert!(Exchange::from_checkpoint(invalid).is_err());
    let mut invalid = checkpoint.clone();
    invalid.minimum = "0".into();
    assert!(Exchange::from_checkpoint(invalid).is_err());
    let mut invalid = checkpoint;
    invalid.format_version = 2;
    assert!(Exchange::from_checkpoint(invalid).is_err());
}
