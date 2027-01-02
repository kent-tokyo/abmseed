//! Native side of `abmseed.inequality`, `abmseed.diversity` and `abmseed.timeseries`.
use abmseed_core::{diversity as d, inequality as q, timeseries as t};
use pyo3::{exceptions::PyValueError, prelude::*};

type Measure = Result<Option<f64>, &'static str>;
type Curve = Vec<q::CurvePoint>;
type GroupRow = (
    String,
    usize,
    Option<f64>,
    Option<f64>,
    Option<f64>,
    Option<f64>,
);
type Split = (Option<f64>, Option<f64>, Option<f64>, Vec<GroupRow>);

fn run<T: Send>(
    py: Python<'_>,
    call: impl FnOnce() -> Result<T, &'static str> + Send,
) -> PyResult<T> {
    py.detach(call).map_err(PyValueError::new_err)
}

/// Measures named by the function of the same name in the Rust module.
#[pyfunction]
fn _inequality(
    py: Python<'_>,
    name: &str,
    values: Vec<f64>,
    options: Vec<f64>,
) -> PyResult<Option<f64>> {
    let values = &values[..];
    run(py, || -> Measure {
        match (name, &options[..]) {
            ("total", []) => q::total(values),
            ("mean", []) => q::mean(values),
            ("median", []) => q::median(values),
            ("quantile", &[p]) => q::quantile(values, p),
            ("variance", &[ddof]) => q::variance(values, ddof as usize),
            ("standard_deviation", &[ddof]) => q::standard_deviation(values, ddof as usize),
            ("coefficient_of_variation", []) => q::coefficient_of_variation(values),
            ("zero_fraction", []) => q::zero_fraction(values),
            ("gini", []) => q::gini(values),
            ("hoover", []) => q::hoover(values),
            ("relative_mean_deviation", []) => q::relative_mean_deviation(values),
            ("theil_t", []) => q::theil_t(values),
            ("mean_log_deviation", []) => q::mean_log_deviation(values),
            ("generalized_entropy", &[alpha]) => q::generalized_entropy(values, alpha),
            ("atkinson", &[epsilon]) => q::atkinson(values, epsilon),
            ("bottom_share", &[fraction]) => q::bottom_share(values, fraction),
            ("top_share", &[fraction]) => q::top_share(values, fraction),
            ("palma_ratio", []) => q::palma_ratio(values),
            ("percentile_ratio", &[low, high]) => q::percentile_ratio(values, low, high),
            ("income_range", []) => q::income_range(values),
            ("interquantile_range", &[low, high]) => q::interquantile_range(values, low, high),
            ("fgt_index", &[line, alpha]) => q::fgt_index(values, line, alpha),
            ("watts_poverty", &[line]) => q::watts_poverty(values, line),
            _ => Err("unknown measure"),
        }
    })
}

#[pyfunction]
fn _lorenz_curve(py: Python<'_>, values: Vec<f64>) -> PyResult<Option<Curve>> {
    run(py, || q::lorenz_curve(&values))
}

#[pyfunction]
fn _generalized_lorenz_curve(py: Python<'_>, values: Vec<f64>) -> PyResult<Curve> {
    run(py, || q::generalized_lorenz_curve(&values))
}

#[pyfunction]
fn _poverty_count(py: Python<'_>, values: Vec<f64>, line: f64) -> PyResult<usize> {
    run(py, || q::poverty_count(&values, line))
}

#[pyfunction]
fn _theil_decomposition(
    py: Python<'_>,
    values: Vec<f64>,
    groups: Vec<String>,
) -> PyResult<Option<Split>> {
    let split = run(py, || q::theil_decomposition(&values, &groups))?;
    Ok(split.map(|s| {
        let rows = s.groups.into_iter();
        let rows = rows.map(|g| (g.group, g.count, g.share, g.mean, g.theil, g.within));
        (s.total, s.within, s.between, rows.collect())
    }))
}

/// Single-vector measures; `order` is used only where the measure has one.
#[pyfunction]
#[pyo3(signature = (name, values, order=None))]
fn _diversity(
    py: Python<'_>,
    name: &str,
    values: Vec<f64>,
    order: Option<f64>,
) -> PyResult<Option<f64>> {
    let values = &values[..];
    run(py, || -> Measure {
        match (name, order) {
            ("shannon_entropy", None) => d::shannon_entropy(values),
            ("shannon_effective", None) => d::shannon_effective(values),
            ("pielou_evenness", None) => d::pielou_evenness(values),
            ("simpson_concentration", None) => d::simpson_concentration(values),
            ("gini_simpson", None) => d::gini_simpson(values),
            ("inverse_simpson", None) => d::inverse_simpson(values),
            ("berger_parker", None) => d::berger_parker(values),
            ("inverse_berger_parker", None) => d::inverse_berger_parker(values),
            ("hill_number", Some(order)) => d::hill_number(values, order),
            ("renyi_entropy", Some(order)) => d::renyi_entropy(values, order),
            ("tsallis_entropy", Some(order)) => d::tsallis_entropy(values, order),
            ("margalef_index", None) => d::margalef_index(values),
            ("menhinick_index", None) => d::menhinick_index(values),
            ("unbiased_gini_simpson", None) => d::unbiased_gini_simpson(values),
            ("miller_madow_entropy", None) => d::miller_madow_entropy(values),
            ("chao1", None) => d::chao1(values),
            _ => Err("unknown measure"),
        }
    })
}

#[pyfunction]
fn _dissimilarity(
    py: Python<'_>,
    name: &str,
    left: Vec<f64>,
    right: Vec<f64>,
) -> PyResult<Option<f64>> {
    let measure: fn(&[f64], &[f64]) -> Measure = match name {
        "jaccard_similarity" => d::jaccard_similarity,
        "sorensen_similarity" => d::sorensen_similarity,
        "bray_curtis" => d::bray_curtis,
        "hellinger_distance" => d::hellinger_distance,
        "jensen_shannon_divergence" => d::jensen_shannon_divergence,
        "jensen_shannon_distance" => d::jensen_shannon_distance,
        "kullback_leibler" => d::kullback_leibler,
        "overlap_coefficient" => d::overlap_coefficient,
        "cosine_similarity" => d::cosine_similarity,
        "aitchison_distance" => d::aitchison_distance,
        _ => return Err(PyValueError::new_err("unknown measure")),
    };
    run(py, || measure(&left, &right))
}

#[pyfunction]
fn _richness(py: Python<'_>, values: Vec<f64>) -> PyResult<usize> {
    run(py, || d::richness(&values))
}

#[pyfunction]
fn _shared_richness(py: Python<'_>, left: Vec<f64>, right: Vec<f64>) -> PyResult<usize> {
    run(py, || d::shared_richness(&left, &right))
}

#[pyfunction]
fn _relative_abundances(py: Python<'_>, values: Vec<f64>) -> PyResult<Option<Vec<Option<f64>>>> {
    run(py, || d::relative_abundances(&values))
}

/// Aligned series functions; `count` is their lag, order, window or `ddof`.
#[pyfunction]
fn _timeseries(
    py: Python<'_>,
    name: &str,
    values: Vec<f64>,
    counts: Vec<usize>,
) -> PyResult<t::Aligned> {
    let values = &values[..];
    run(py, || match (name, &counts[..]) {
        ("difference", &[periods]) => t::difference(values, periods),
        ("nth_difference", &[order]) => t::nth_difference(values, order),
        ("percent_change", &[periods]) => t::percent_change(values, periods),
        ("log_returns", &[periods]) => t::log_returns(values, periods),
        ("cumulative_sum", []) => t::cumulative_sum(values),
        ("cumulative_product", []) => t::cumulative_product(values),
        ("expanding_mean", []) => t::expanding_mean(values),
        ("rolling_sum", &[window]) => t::rolling_sum(values, window),
        ("rolling_mean", &[window]) => t::rolling_mean(values, window),
        ("rolling_variance", &[window, ddof]) => t::rolling_variance(values, window, ddof),
        ("rolling_std", &[window, ddof]) => t::rolling_std(values, window, ddof),
        ("rolling_min", &[window]) => t::rolling_min(values, window),
        ("rolling_max", &[window]) => t::rolling_max(values, window),
        ("rolling_median", &[window]) => t::rolling_median(values, window),
        ("zscore", &[ddof]) => t::zscore(values, ddof),
        ("minmax_scale", []) => t::minmax_scale(values),
        ("detrend_linear", []) => t::detrend_linear(values),
        _ => Err("unknown function"),
    })
}

#[pyfunction]
fn _rolling_quantile(
    py: Python<'_>,
    values: Vec<f64>,
    window: usize,
    probability: f64,
) -> PyResult<t::Aligned> {
    run(py, || t::rolling_quantile(&values, window, probability))
}

#[pyfunction]
fn _exponential_moving_average(
    py: Python<'_>,
    values: Vec<f64>,
    alpha: f64,
) -> PyResult<t::Aligned> {
    run(py, || t::exponential_moving_average(&values, alpha))
}

#[pyfunction]
fn _autocovariance(
    py: Python<'_>,
    values: Vec<f64>,
    lag: usize,
    adjusted: bool,
) -> PyResult<Option<f64>> {
    run(py, || t::autocovariance(&values, lag, adjusted))
}

#[pyfunction]
fn _autocorrelation(
    py: Python<'_>,
    values: Vec<f64>,
    lag: usize,
    adjusted: bool,
) -> PyResult<Option<f64>> {
    run(py, || t::autocorrelation(&values, lag, adjusted))
}

#[pyfunction]
fn _cross_correlation(
    py: Python<'_>,
    left: Vec<f64>,
    right: Vec<f64>,
    lag: usize,
) -> PyResult<Option<f64>> {
    run(py, || t::cross_correlation(&left, &right, lag))
}

#[pyfunction]
fn _linear_trend(py: Python<'_>, values: Vec<f64>) -> PyResult<(Option<f64>, Option<f64>)> {
    let trend = run(py, || t::linear_trend(&values))?;
    Ok((trend.intercept, trend.slope))
}

pub(super) fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(_inequality, module)?)?;
    module.add_function(wrap_pyfunction!(_lorenz_curve, module)?)?;
    module.add_function(wrap_pyfunction!(_generalized_lorenz_curve, module)?)?;
    module.add_function(wrap_pyfunction!(_poverty_count, module)?)?;
    module.add_function(wrap_pyfunction!(_theil_decomposition, module)?)?;
    module.add_function(wrap_pyfunction!(_diversity, module)?)?;
    module.add_function(wrap_pyfunction!(_dissimilarity, module)?)?;
    module.add_function(wrap_pyfunction!(_richness, module)?)?;
    module.add_function(wrap_pyfunction!(_shared_richness, module)?)?;
    module.add_function(wrap_pyfunction!(_relative_abundances, module)?)?;
    module.add_function(wrap_pyfunction!(_timeseries, module)?)?;
    module.add_function(wrap_pyfunction!(_rolling_quantile, module)?)?;
    module.add_function(wrap_pyfunction!(_exponential_moving_average, module)?)?;
    module.add_function(wrap_pyfunction!(_autocovariance, module)?)?;
    module.add_function(wrap_pyfunction!(_autocorrelation, module)?)?;
    module.add_function(wrap_pyfunction!(_cross_correlation, module)?)?;
    module.add_function(wrap_pyfunction!(_linear_trend, module)?)?;
    Ok(())
}
