use abmseed_models::{Model, observed_json, sampled_json};

#[derive(Default)]
struct Counter(u32);
impl Model for Counter {
    type Output = u32;
    fn step(&mut self) {
        self.0 += 1;
    }
    fn observe(&self) -> u32 {
        self.0
    }
}

#[test]
fn serializes_observations_and_preserves_sampling_semantics() {
    let mut model = Counter::default();
    assert_eq!(observed_json(&mut model, 0), "[]");
    assert_eq!(observed_json(&mut model, 3), "[1,2,3]");
    assert_eq!(sampled_json(&mut model, 5, 2).unwrap(), "[[2,5],[4,7]]");
    assert_eq!(model.0, 8);
    assert_eq!(
        sampled_json(&mut model, 3, 0),
        Err("observation interval must be positive")
    );
    assert_eq!(model.0, 8);
}
