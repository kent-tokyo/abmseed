use abmseed_models::{draw, sample};
use serde_json::Value;

#[test]
fn random_vectors_match_core() {
    let cases: Vec<Value> =
        serde_json::from_str(include_str!("../../../tests/random_bindings/cases.json")).unwrap();
    for case in cases {
        let seed = case["seed"].as_str().unwrap().parse().unwrap();
        let tick = case["tick"].as_str().unwrap().parse().unwrap();
        let agent = u32::try_from(case["agent"].as_u64().unwrap()).unwrap();
        let stream = u32::try_from(case["stream"].as_u64().unwrap()).unwrap();
        let bound = u32::try_from(case["bound"].as_u64().unwrap()).unwrap();
        let expected_draw: u64 = case["draw"].as_str().unwrap().parse().unwrap();
        let expected_sample = u32::try_from(case["sample"].as_u64().unwrap()).unwrap();
        assert_eq!(draw(seed, tick, agent, stream), expected_draw, "{case}");
        assert_eq!(
            sample(seed, tick, agent, stream, bound),
            expected_sample,
            "{case}"
        );
    }
}
