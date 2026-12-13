# Audit observed data before calibration

`tools.experiment.observation_audit` checks a list of observation dictionaries before model calibration or validation. It is a repository tool; it is not included in the published Python wheel. It uses only the standard library and never edits the input data.

```python
from tools.experiment.observation_audit import audit, issues_csv

observations = [
    {'tick': 0, 'metric': 'population', 'value': 80, 'weight': 1},
    {'tick': 2, 'metric': 'population', 'value': 74, 'weight': 1},
]
report = audit(observations, {
    'expected_metrics': ['population'],
    'expected_interval': 1,
    'nonnegative_metrics': ['population'],
    'bounds': {'population': [0, 100]},
    'max_change': {'population': 10},
})
print(report['counts']['missing_interval'])  # 1
print(issues_csv(report))
```

Rows use integer `tick`, identifier `metric`, numeric `value`, and optional positive `weight`; tick zero is allowed. Missing values and malformed rows are reported as errors. Expected metrics, cadence, bounds, nonnegative metrics, maximum absolute change, outlier threshold, and shared-timeline checks are optional policy choices. `min_count` defaults to two. Identifiers start with an ASCII letter and contain only ASCII letters, digits, or underscores.

The report includes all 21 diagnostic counts, the normalized policy, row and metric counts, issue details, and error/warning totals. It detects an empty dataset, malformed records, invalid ticks, invalid metric identifiers, missing values, invalid values, invalid weights, duplicate tick/metric pairs, rows out of order within a metric, missing expected metrics, unexpected metrics, too few valid points, constant series, values below and above configured bounds, negative values for designated metrics, irregular intervals, missing expected grid points, excessive changes between successive points, median absolute deviation outliers, and metrics missing ticks present in other series. Warnings require domain interpretation; they are not automatic evidence of bad data.

Series diagnostics use the first finite value at each tick and ignore later duplicates. Duplicate observations are warnings, because calibration may legitimately use repeated measurements as separate weighted terms. Check repeated measurements deliberately before interpreting series diagnostics. Missing and invalid values are excluded from the series, so an interval warning may indicate an invalid measurement rather than a physically absent row. An irregular interval may be intentional; cadence and shared-timeline checks should only be enabled when the sampling design warrants them.

The optional outlier rule compares `abs(value - median) / MAD` with the supplied positive threshold; it does not apply a normal-consistency multiplier. When MAD is zero, values different from the median are flagged. This heuristic can flag valid observations, and no observations are removed or replaced. Maximum change is an absolute difference per adjacent observed point, not a rate per unit time. Bounds and weights are user choices; units and dataset provenance remain the researcher's responsibility. This audit does not establish scientific validity or guarantee compatibility with every calibration workflow.

The report is deterministic and JSON serializable for valid inputs. `issues_csv` returns a CSV string with code, severity, metric, tick and input row index; detailed statistics remain in the report. Metrics are validated before export to prevent spreadsheet formula injection. The tool limits inputs to 10,000 rows and 100 metrics and summarizes shared-timeline gaps without expanding missing ticks into separate rows.
