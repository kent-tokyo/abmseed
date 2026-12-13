use abmseed_models::{pearson_correlation, quantiles};
use serde_json::Value;

fn floats(value: &Value) -> Vec<f64> {
    value
        .as_array()
        .unwrap()
        .iter()
        .map(|v| v.as_f64().unwrap())
        .collect()
}

#[test]
fn shared_statistical_vectors() {
    let cases: Value = serde_json::from_str(include_str!(
        "../../../tests/statistics_bindings/cases.json"
    ))
    .unwrap();
    for case in cases["quantiles"].as_array().unwrap() {
        let result = quantiles(&floats(&case["values"]), &floats(&case["probabilities"]));
        if case["expected"].is_null() {
            assert!(result.is_err(), "{case}");
        } else {
            assert_eq!(result.unwrap(), floats(&case["expected"]), "{case}");
        }
    }
    for case in cases["correlations"].as_array().unwrap() {
        let result = pearson_correlation(&floats(&case["left"]), &floats(&case["right"]));
        if case["expected"].is_null() {
            assert!(result.is_none(), "{case}");
        } else {
            assert!(
                (result.unwrap() - case["expected"].as_f64().unwrap()).abs() <= 1e-14,
                "{case}"
            );
        }
    }
}
