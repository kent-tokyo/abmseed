# Compare observed and simulated continuous outcomes

`tools.experiment.continuous_validation` produces descriptive, unweighted scores for matched numeric observations and predictions. The tool is available from the repository, not from the published Python wheel. Both arrays must be nonempty and have equal length; the caller is responsible for matching metric, unit, time, individual and other relevant keys before calling it. No values are dropped, imputed or automatically paired.

```python
from tools.experiment.continuous_validation import evaluate, metrics_csv

report = evaluate([1, 2, 3], [2, 3, 5], tolerance=1)
print(report['scores']['mae'])                 # 1.333...
print(report['scores']['tolerance_coverage'])  # 0.666...
print(metrics_csv(report))
```

The report contains 26 scores:

- Observed and predicted means, signed bias (prediction minus observation), mean absolute error (MAE), mean squared error (MSE), and root mean squared error (RMSE).
- Median, maximum, and 90th-percentile absolute error. The percentile uses the nearest-rank method.
- Mean absolute percentage error (MAPE), symmetric MAPE (sMAPE), and weighted absolute percentage error (WAPE), expressed as percentages. These are unweighted across pairs; WAPE is the ratio of sums.
- Coefficient of determination (`1 - SSE/SST`), Pearson and tie-aware Spearman correlations, and explained variance.
- RMSE normalized by the observed range and by the absolute observed mean; relative bias as a percentage of the signed observed sum.
- Willmott's original index of agreement, Lin's concordance correlation coefficient, and Kling–Gupta efficiency (2009 form, using population standard deviations).
- Bias, standard-deviation, and covariance components of MSE divided by MSE. The three fractions sum to one apart from output rounding when MSE is nonzero.
- Fraction of pairs with absolute error at most the optional tolerance, including equality.

MAPE is undefined if any observation is zero. A pair with both values zero contributes zero to sMAPE; WAPE is undefined if the sum of absolute observed values is zero. A zero denominator, a constant series for correlation, an omitted tolerance, an overflow, or a nonzero result too small for a Python float produces `None`. Perfect predictions have undefined MSE fractions. A constant identical series has undefined agreement and concordance because their denominators are zero. The CSV output represents undefined scores as empty cells. It validates fixed metric names and numeric values before writing, avoiding spreadsheet formula injection from a modified report.

Computation uses 450-digit decimal arithmetic initialized from the Python values' decimal representations, then converts results to floats. This reduces cancellation for common large-offset inputs; it cannot recover precision already lost when a float was created. Input magnitude is limited to 1e100 and 10,000 pairs. Scores can be undefined in edge cases even when input values are finite. Percentage metrics behave poorly near zero and should be selected only when meaningful for the data. These descriptive summaries do not establish causality, independent validation, uncertainty, or goodness of fit in a statistical test. Select metrics and tolerance before inspecting results and retain dataset and model provenance separately.
