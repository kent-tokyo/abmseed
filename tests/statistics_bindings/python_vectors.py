"""Verify the installed Python binding against shared statistical cases."""
import json
import math
from pathlib import Path
import abmseed

cases = json.loads(Path('tests/statistics_bindings/cases.json').read_text())
for case in cases['quantiles']:
    if case['expected'] is None:
        try:
            abmseed.quantiles(case['values'], case['probabilities'])
        except ValueError:
            continue
        raise AssertionError(f"invalid quantile input accepted: {case}")
    assert abmseed.quantiles(case['values'], case['probabilities']) == case['expected']
for case in cases['correlations']:
    if case['expected'] is None:
        try:
            abmseed.pearson_correlation(case['left'], case['right'])
        except ValueError:
            continue
        raise AssertionError(f"invalid correlation input accepted: {case}")
    actual = abmseed.pearson_correlation(case['left'], case['right'])
    assert math.isclose(actual, case['expected'], rel_tol=1e-14, abs_tol=1e-14), case
print('Python statistical vectors passed')
