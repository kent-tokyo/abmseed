"""Confusion-matrix diagnostics for observed and predicted binary outcomes.

Zero denominators produce None. Counts are unweighted integers. Positive means
True or 1. This is a descriptive sample report, not a causal assessment.
"""
import math


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _binary(value):
    if type(value) not in (bool, int) or value not in (0, 1):
        raise ValueError('outcomes must be booleans or integers 0 and 1')
    return int(value)


def report(observed, predicted):
    """Return counts and 22 classification metrics for paired observations."""
    truth, guess = list(observed), list(predicted)
    if not truth or len(truth) != len(guess):
        raise ValueError('paired inputs must have equal nonzero length')
    tp = tn = fp = fn = 0
    for actual, estimate in zip(truth, guess):
        actual, estimate = _binary(actual), _binary(estimate)
        if actual and estimate:
            tp += 1
        elif actual:
            fn += 1
        elif estimate:
            fp += 1
        else:
            tn += 1
    total = tp + tn + fp + fn
    recall = _ratio(tp, tp + fn)
    specificity = _ratio(tn, tn + fp)
    precision = _ratio(tp, tp + fp)
    npv = _ratio(tn, tn + fn)
    fpr = _ratio(fp, fp + tn)
    fnr = _ratio(fn, fn + tp)
    fdr = _ratio(fp, fp + tp)
    forate = _ratio(fn, fn + tn)
    mcc_denominator = (tp + fp) * (tp + fn) * (tn + fp) * (tn + fn)
    return {
        'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn, 'n': total,
        'accuracy': _ratio(tp + tn, total),
        'error_rate': _ratio(fp + fn, total),
        'recall': recall,
        'specificity': specificity,
        'precision': precision,
        'negative_predictive_value': npv,
        'false_positive_rate': fpr,
        'false_negative_rate': fnr,
        'false_discovery_rate': fdr,
        'false_omission_rate': forate,
        'prevalence': _ratio(tp + fn, total),
        'predicted_positive_rate': _ratio(tp + fp, total),
        'f1': _ratio(2 * tp, 2 * tp + fp + fn),
        'f2': _ratio(5 * tp, 5 * tp + 4 * fn + fp),
        'f_half': _ratio(5 * tp, 5 * tp + fn + 4 * fp),
        'jaccard': _ratio(tp, tp + fp + fn),
        'balanced_accuracy': (recall + specificity) / 2 if recall is not None and specificity is not None else None,
        'matthews_correlation': _ratio(tp * tn - fp * fn, math.sqrt(mcc_denominator)),
        'informedness': recall + specificity - 1 if recall is not None and specificity is not None else None,
        'markedness': precision + npv - 1 if precision is not None and npv is not None else None,
        'positive_likelihood_ratio': _ratio(recall, fpr) if recall is not None and fpr is not None else None,
        'negative_likelihood_ratio': _ratio(fnr, specificity) if fnr is not None and specificity is not None else None,
    }


def threshold(probabilities, cutoff=0.5):
    """Convert finite probabilities to predictions; equality is positive."""
    if type(cutoff) not in (float, int) or not math.isfinite(cutoff) or not 0 <= cutoff <= 1:
        raise ValueError('cutoff must be finite and between zero and one')
    result = []
    for value in probabilities:
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError('probabilities must be finite and between zero and one')
        result.append(value >= cutoff)
    return result
