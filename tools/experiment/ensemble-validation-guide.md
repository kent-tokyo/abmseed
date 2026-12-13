# Validate ensemble predictions

`tools.experiment.ensemble_validation` scores matched observations and finite ensembles. Use it to assess whether simulated uncertainty describes the observed outcome, in addition to checking the ensemble mean. The tool is in the repository and is not included in the published Python wheel.

```python
from tools.experiment import ensemble_validation as validation

cases = [
    {'observed': 1, 'members': [0, 1, 2]},
    {'observed': 4, 'members': [2, 3, 5]},
]
report = validation.evaluate(cases, quantiles=[0.1, 0.5, 0.9], intervals=[0.5, 0.9])
print(report['summary']['mean_crps'])
print(report['summary']['intervals'])
print(report['rank_histogram'])
print(validation.cases_csv(report))
```

Each case contains one finite observed value and 1–500 equally weighted member values. Cases must already be matched by time, metric and other relevant keys, and share appropriate units. All cases receive equal weight; missing or non-finite inputs cause an error instead of being dropped. Repeated observations are separate cases. At most 2,000 cases and 100,000 total members are accepted.

The report provides per-case ensemble mean, signed error, absolute and squared errors, population and sample spread, CRPS and fair CRPS; interpolated quantiles and pinball loss; central interval bounds, width, coverage, lower/upper misses and interval score. Summary results include mean error, MAE, RMSE, mean and RMS spread, spread-to-skill ratio, mean CRPS and fair CRPS, mean pinball loss, and per-interval coverage, coverage gap, average width, tail miss fractions and interval score. Cases can be exported as CSV. These are related diagnostics in one evaluation workflow, not independent experiments.

CRPS uses `mean(|x - y|) - sum(i<j, |x_i - x_j|) / m²`; fair CRPS uses `m × (m - 1)` in the second denominator and is undefined for a single member. The summary fair CRPS is undefined if any case has one member, rather than silently omitting that case. Fair CRPS is an ensemble-size adjustment whose interpretation relies on the ensemble sampling design. Sample spread uses `m - 1`; population spread uses `m`. The spread-to-skill ratio divides RMS population spread by RMSE and is undefined when RMSE is zero.

Quantiles use linear interpolation at `(m - 1) × probability`. Each central interval uses the corresponding symmetric quantiles and includes both endpoints. Its interval score is `width + 2/alpha × distance outside`, where `alpha = 1 - nominal coverage`. A favorable score or coverage does not establish independent validation or scientific validity. Choose levels before inspecting results and retain dataset and model provenance separately.

If every case has the same ensemble size, the rank histogram has `m + 1` bins. Ties split one case's contribution uniformly over every possible insertion rank; no random tie-breaking is used. For differing ensemble sizes, the histogram is `None`. Histogram counts are fractional for ties; frequencies divide by the number of cases. A flat rank histogram is meaningful only under suitable exchangeability assumptions.

`evaluate_calibration(record, candidate_id, metric)` first runs the existing `observed_calibration.check` replay and then evaluates the candidate's seed-level predictions for that metric. Replay can take as long as the original simulations. Calibration weights are **not** applied to these unweighted ensemble scores. The same observations may have been used for fitting; this adapter does not create an independent holdout. An undefined simulation prediction causes an error rather than being omitted.

Numeric calculations use 450-digit decimal arithmetic initialized from Python values' decimal representations, then return Python floats. This preserves common large-offset differences but cannot restore information already lost when input floats were constructed. Magnitudes above 1e100 are rejected. An undefined, overflowing or nonzero underflowing output is `None`, represented by an empty CSV cell. Case CSV fields are validated numeric values to avoid spreadsheet formula injection.
