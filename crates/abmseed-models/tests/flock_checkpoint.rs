use abmseed_models::{Boid, Flock, FlockCheckpoint, FlockConfig, Model};

fn flock() -> Flock {
    Flock::new(
        FlockConfig {
            width: 10.0,
            height: 10.0,
            radius: 2.0,
            separation: 1.0,
            speed: 1.0,
            dt: 0.1,
        },
        vec![
            Boid {
                x: 1.0,
                y: 1.0,
                vx: 0.5,
                vy: 0.0,
            },
            Boid {
                x: 2.0,
                y: 2.0,
                vx: 0.0,
                vy: 0.5,
            },
        ],
    )
    .unwrap()
}

#[test]
fn checkpoint_preserves_trajectory_and_observations() {
    let mut original = flock();
    original.run(17);
    let json = serde_json::to_string(&original.checkpoint()).unwrap();
    let checkpoint: FlockCheckpoint = serde_json::from_str(&json).unwrap();
    let mut restored = Flock::from_checkpoint(checkpoint).unwrap();
    assert_eq!(original.observe(), restored.observe());
    for _ in 0..20 {
        original.step();
        restored.step();
        assert_eq!(original.snapshot(), restored.snapshot());
        assert_eq!(original.observe(), restored.observe());
    }
}

#[test]
fn invalid_checkpoints_are_rejected() {
    let original = flock().checkpoint();
    let mut invalid = original.clone();
    invalid.boids[0].x = -1.0;
    assert!(Flock::from_checkpoint(invalid).is_err());
    let mut invalid = original.clone();
    invalid.tick = "invalid".into();
    assert!(Flock::from_checkpoint(invalid).is_err());
    let mut invalid = original;
    invalid.engine_version = "other".into();
    assert!(Flock::from_checkpoint(invalid).is_err());
}

#[test]
fn checkpoint_json_preserves_float_bits() {
    let mut original = flock();
    // This value rounds to the adjacent float with serde_json's default parser.
    let mut checkpoint = original.checkpoint();
    checkpoint.boids[0].x = f64::from_bits(4609795308118888390);
    original = Flock::from_checkpoint(checkpoint).unwrap();
    let json = serde_json::to_string(&original.checkpoint()).unwrap();
    let restored: FlockCheckpoint = serde_json::from_str(&json).unwrap();
    assert_eq!(
        restored.boids[0].x.to_bits(),
        original.snapshot()[0].x.to_bits()
    );
    let mut resumed = Flock::from_checkpoint(restored).unwrap();
    for _ in 0..20 {
        original.step();
        resumed.step();
        assert_eq!(original.snapshot(), resumed.snapshot());
    }
}
