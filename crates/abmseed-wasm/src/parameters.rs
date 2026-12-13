use abmseed_models as m;
use wasm_bindgen::prelude::*;

/// Minimize a JavaScript objective over numeric parameter combinations.
#[wasm_bindgen]
pub fn grid_search(axes_json: &str, objective: &js_sys::Function) -> Result<String, JsValue> {
    let axes: Vec<Vec<f64>> =
        serde_json::from_str(axes_json).map_err(|error| JsValue::from_str(&error.to_string()))?;
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(JsValue::from_str("parameter values must be finite"));
    }
    let result = m::grid_search(axes, |parameters| {
        let array = js_sys::Float64Array::from(parameters);
        objective
            .call1(&JsValue::UNDEFINED, &array.into())?
            .as_f64()
            .ok_or_else(|| JsValue::from_str("objective must return a number"))
    })
    .map_err(|error| match error {
        m::GridSearchError::Evaluation(error) => error,
        m::GridSearchError::NonFiniteScore => JsValue::from_str("objective score must be finite"),
        m::GridSearchError::CountOverflow => JsValue::from_str("candidate count overflow"),
    })?;
    let result = result.map(|result| {
        serde_json::json!({"parameters": result.parameters,
        "score": result.score, "evaluated": result.evaluated})
    });
    Ok(m::json(&result))
}

/// Lazily vary one numeric parameter at a time around a baseline.
#[wasm_bindgen]
pub struct OneAtATime(m::OneAtATime<f64>);
#[wasm_bindgen]
impl OneAtATime {
    #[wasm_bindgen(constructor)]
    pub fn new(baseline: Vec<f64>, axes_json: &str) -> Result<OneAtATime, String> {
        let axes: Vec<Vec<f64>> =
            serde_json::from_str(axes_json).map_err(|error| error.to_string())?;
        if baseline
            .iter()
            .chain(axes.iter().flatten())
            .any(|value| !value.is_finite())
        {
            return Err("parameter values must be finite".into());
        }
        Ok(Self(m::OneAtATime::new(baseline, axes)?))
    }
    /// Return a JSON [axis, parameters] pair, or undefined when exhausted.
    pub fn next_combination(&mut self) -> Option<String> {
        self.0.next().map(|candidate| m::json(&candidate))
    }
}

/// Rank numeric parameter candidates using a JavaScript objective.
#[wasm_bindgen]
pub fn rank_grid(
    axes_json: &str,
    limit: u32,
    objective: &js_sys::Function,
) -> Result<String, JsValue> {
    let axes: Vec<Vec<f64>> =
        serde_json::from_str(axes_json).map_err(|error| JsValue::from_str(&error.to_string()))?;
    if axes.iter().flatten().any(|value| !value.is_finite()) {
        return Err(JsValue::from_str("parameter values must be finite"));
    }
    let result = m::rank_grid(axes, limit as usize, |parameters| {
        let array = js_sys::Float64Array::from(parameters);
        objective
            .call1(&JsValue::UNDEFINED, &array.into())?
            .as_f64()
            .ok_or_else(|| JsValue::from_str("objective must return a number"))
    })
    .map_err(|error| match error {
        m::RankingError::ZeroLimit => JsValue::from_str("limit must be positive"),
        m::RankingError::Evaluation(error) => error,
        m::RankingError::NonFiniteScore => JsValue::from_str("objective score must be finite"),
        m::RankingError::CountOverflow => JsValue::from_str("candidate count overflow"),
    })?;
    let ranked: Vec<_> = result
        .ranked
        .into_iter()
        .map(|item| serde_json::json!({"parameters": item.parameters, "score": item.score}))
        .collect();
    Ok(serde_json::json!({"ranked": ranked, "evaluated": result.evaluated}).to_string())
}
