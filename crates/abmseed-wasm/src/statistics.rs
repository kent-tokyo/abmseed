use abmseed_models as m;
use wasm_bindgen::prelude::*;

/// Incremental mean and variance of finite observations.
#[wasm_bindgen]
pub struct OnlineStatistics(m::OnlineStatistics);

#[wasm_bindgen]
impl OnlineStatistics {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Self {
        Self(m::OnlineStatistics::new())
    }
    pub fn push(&mut self, observation: f64) -> Result<(), String> {
        Ok(self.0.push(observation)?)
    }
    #[wasm_bindgen(getter)]
    pub fn count(&self) -> u64 {
        self.0.count()
    }
    #[wasm_bindgen(getter)]
    pub fn mean(&self) -> Option<f64> {
        self.0.mean()
    }
    #[wasm_bindgen(getter)]
    pub fn population_variance(&self) -> Option<f64> {
        self.0.population_variance()
    }
    #[wasm_bindgen(getter)]
    pub fn sample_variance(&self) -> Option<f64> {
        self.0.sample_variance()
    }
}
impl Default for OnlineStatistics {
    fn default() -> Self {
        Self::new()
    }
}

/// Return paired bias, MAE, and RMSE as JSON.
#[wasm_bindgen]
pub fn error_metrics(simulated: Vec<f64>, observed: Vec<f64>) -> Result<String, String> {
    let result = m::error_metrics(&simulated, &observed)?;
    Ok(
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Return weighted bias, MAE, and RMSE for paired observations as JSON.
#[wasm_bindgen]
pub fn weighted_error_metrics(
    simulated: Vec<f64>,
    observed: Vec<f64>,
    weights: Vec<f64>,
) -> Result<String, String> {
    let result = m::weighted_error_metrics(&simulated, &observed, &weights)?;
    Ok(
        serde_json::json!({"count": result.count, "bias": result.bias,
        "mae": result.mae, "rmse": result.rmse})
        .to_string(),
    )
}

/// Bootstrap matched treatment-minus-baseline differences, returning JSON.
#[wasm_bindgen]
pub fn paired_bootstrap(
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    seed: u64,
    confidence: f64,
    resamples: u32,
) -> Result<String, String> {
    let result = m::paired_bootstrap_interval(&baseline, &treatment, seed, confidence, resamples)
        .ok_or("invalid paired observations or bootstrap settings")?;
    Ok(
        serde_json::json!({"mean": result.mean, "lower": result.lower, "upper": result.upper,
        "observations": result.observations, "confidence": result.confidence,
        "resamples": result.resamples, "seed": seed.to_string()})
        .to_string(),
    )
}

/// Student t interval for the mean of finite observations, as JSON.
#[wasm_bindgen]
pub fn mean_t_interval(values: Vec<f64>, confidence: f64) -> Result<String, String> {
    t_interval(m::mean_t_interval(&values, confidence))
}

/// Student t interval for matched treatment-minus-baseline differences, as JSON.
#[wasm_bindgen]
pub fn paired_t_interval(
    baseline: Vec<f64>,
    treatment: Vec<f64>,
    confidence: f64,
) -> Result<String, String> {
    t_interval(m::paired_t_interval(&baseline, &treatment, confidence))
}

fn t_interval(result: Option<m::TInterval>) -> Result<String, String> {
    let r = result.ok_or("need at least two finite observations and 0 < confidence < 1")?;
    Ok(
        serde_json::json!({"mean": r.mean, "lower": r.lower, "upper": r.upper,
        "standard_error": r.standard_error, "observations": r.observations,
        "confidence": r.confidence})
        .to_string(),
    )
}

/// Sample quantiles using linear interpolation at rank p * (n - 1).
#[wasm_bindgen]
pub fn quantiles(values: Vec<f64>, probabilities: Vec<f64>) -> Result<Vec<f64>, String> {
    Ok(m::quantiles(&values, &probabilities)?)
}

/// Compute Pearson correlation of two matched finite series.
#[wasm_bindgen]
pub fn pearson_correlation(left: Vec<f64>, right: Vec<f64>) -> Result<f64, String> {
    m::pearson_correlation(&left, &right).ok_or_else(|| "invalid or constant paired series".into())
}

/// Return Cohen's dz for matched treatment-minus-baseline differences as JSON.
#[wasm_bindgen]
pub fn paired_effect_size(baseline: Vec<f64>, treatment: Vec<f64>) -> Result<String, String> {
    let result =
        m::paired_effect_size(&baseline, &treatment).ok_or("invalid pairs or zero variance")?;
    Ok(serde_json::json!({"observations": result.observations,
        "mean_difference": result.mean_difference, "sample_stddev": result.sample_stddev,
        "cohen_dz": result.cohen_dz})
    .to_string())
}
