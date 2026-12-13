# Validating binary model outcomes

Use this tool to compare observed and simulated binary outcomes for matched observations. The inputs must use the same order and contain only booleans or integers 0 and 1. One denotes the positive class.

```python
from tools.experiment.binary_validation import report, threshold

observed = [1, 1, 0, 0]
predicted = threshold([0.9, 0.4, 0.6, 0.1], cutoff=0.5)
summary = report(observed, predicted)
assert (summary['tp'], summary['tn'], summary['fp'], summary['fn']) == (1, 1, 1, 1)
assert summary['balanced_accuracy'] == 0.5
```

`report` returns unweighted confusion counts and these 22 metrics:

1. Accuracy
2. Error rate
3. Recall (sensitivity)
4. Specificity
5. Precision (positive predictive value)
6. Negative predictive value
7. False positive rate
8. False negative rate
9. False discovery rate
10. False omission rate
11. Observed prevalence
12. Predicted positive rate
13. F1 score
14. F2 score
15. F0.5 score
16. Jaccard index
17. Balanced accuracy
18. Matthews correlation coefficient
19. Informedness
20. Markedness
21. Positive likelihood ratio
22. Negative likelihood ratio

Undefined quantities, including likelihood ratios with a zero denominator, are `None`. `threshold` classifies equality with the cutoff as positive. Values must be finite probabilities in [0, 1]. Metrics describe this particular matched sample. They do not establish calibration, uncertainty, out-of-sample performance or causal validity. Separate data by experiment or holdout before calling this tool, and avoid treating correlated individual outcomes as independent samples.

Run `python -m unittest discover -s tests/experiment -p test_binary_validation.py` from the repository root.
