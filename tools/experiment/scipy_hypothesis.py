"""Optional SciPy hypothesis tests for matched or independent experiment data.

These wrappers reject missing/non-finite values instead of dropping observations.
They return statistics and p-values, not conclusions about model validity.
"""
import math

MAX_SAMPLE = 100_000
MAX_ABS = 1e100


def _stats():
    try:
        from scipy import stats
    except ImportError as exc:
        raise ImportError('Install scipy to use statistical hypothesis tests') from exc
    return stats


def _sample(values, minimum=2):
    if not isinstance(values, (list, tuple)) or not minimum <= len(values) <= MAX_SAMPLE:
        raise ValueError(f'sample must contain {minimum} to {MAX_SAMPLE} observations')
    result = []
    for v in values:
        if type(v) not in (int, float): raise ValueError('observations must be finite numbers')
        original = v
        try:
            v = float(v)
        except OverflowError:
            raise ValueError('observation is outside the supported range') from None
        if not math.isfinite(v) or abs(v) > MAX_ABS or (type(original) is int and int(v) != original):
            raise ValueError('observations must be finite, bounded and exactly representable')
        result.append(v)
    return result


def _paired(x, y, minimum=2):
    x, y = _sample(x, minimum), _sample(y, minimum)
    if len(x) != len(y): raise ValueError('paired samples must have the same length')
    return x, y


def _groups(groups, minimum=2, paired=False):
    if not isinstance(groups, (list, tuple)) or not 2 <= len(groups) <= 100:
        raise ValueError('provide 2 to 100 groups')
    samples = [_sample(x, minimum) for x in groups]
    if paired and len({len(x) for x in samples}) != 1:
        raise ValueError('paired groups must have equal lengths')
    if sum(map(len, samples)) > MAX_SAMPLE:
        raise ValueError('combined groups exceed sample limit')
    return samples


def _alternative(value):
    if value not in ('two-sided', 'less', 'greater'):
        raise ValueError('invalid alternative')
    return value


def _result(result, *, allow_infinite_statistic=False):
    statistic, pvalue = float(result.statistic), float(result.pvalue)
    if math.isnan(statistic) or not math.isfinite(pvalue) or not 0 <= pvalue <= 1:
        raise ValueError('test statistic or p-value is undefined')
    if not math.isfinite(statistic):
        if not allow_infinite_statistic:
            raise ValueError('test statistic is not finite')
        statistic = None
    return {'statistic': statistic, 'pvalue': pvalue}


def one_sample_t(sample, population_mean=0, alternative='two-sided'):
    """One-sample Student t test against a specified population mean."""
    mean = _sample([population_mean], 1)[0]
    return _result(_stats().ttest_1samp(_sample(sample), mean, alternative=_alternative(alternative)))


def welch_t(x, y, alternative='two-sided'):
    """Independent two-sample t test without equal-variance assumption."""
    return _result(_stats().ttest_ind(_sample(x), _sample(y), equal_var=False, alternative=_alternative(alternative)))


def paired_t(x, y, alternative='two-sided'):
    x, y = _paired(x, y)
    return _result(_stats().ttest_rel(x, y, alternative=_alternative(alternative)))


def one_way_anova(groups):
    return _result(_stats().f_oneway(*_groups(groups)))


def kruskal_wallis(groups):
    return _result(_stats().kruskal(*_groups(groups)))


def mann_whitney(x, y, alternative='two-sided'):
    return _result(_stats().mannwhitneyu(_sample(x), _sample(y), alternative=_alternative(alternative), method='asymptotic'))


def wilcoxon_signed_rank(x, y, alternative='two-sided'):
    x, y = _paired(x, y)
    if all(a == b for a, b in zip(x, y)):
        raise ValueError('all paired differences are zero')
    return _result(_stats().wilcoxon(x, y, alternative=_alternative(alternative), method='approx'))


def kolmogorov_smirnov_two_sample(x, y, alternative='two-sided'):
    return _result(_stats().ks_2samp(_sample(x), _sample(y), alternative=_alternative(alternative), method='asymp'))


def shapiro_wilk(sample):
    values = _sample(sample, 3)
    if len(values) > 5000: raise ValueError('Shapiro-Wilk p-values are restricted to 5000 observations')
    return _result(_stats().shapiro(values))


def dagostino_pearson(sample):
    return _result(_stats().normaltest(_sample(sample, 8)))


def _correlation(x, y, method, alternative):
    x, y = _paired(x, y, 3)
    if len(set(x)) == 1 or len(set(y)) == 1: raise ValueError('correlation requires varying samples')
    return _result(getattr(_stats(), method)(x, y, alternative=_alternative(alternative)))


def pearson_test(x, y, alternative='two-sided'):
    return _correlation(x, y, 'pearsonr', alternative)


def spearman_test(x, y, alternative='two-sided'):
    return _correlation(x, y, 'spearmanr', alternative)


def kendall_test(x, y, alternative='two-sided'):
    return _correlation(x, y, 'kendalltau', alternative)


def levene_median(groups):
    return _result(_stats().levene(*_groups(groups), center='median'))


def bartlett_variance(groups):
    return _result(_stats().bartlett(*_groups(groups)))


def fligner_variance(groups):
    return _result(_stats().fligner(*_groups(groups), center='median'))


def friedman_repeated(groups):
    data = _groups(groups, paired=True)
    if len(data) < 3: raise ValueError('Friedman test requires at least three groups')
    return _result(_stats().friedmanchisquare(*data))


def binomial_test(successes, trials, probability=.5, alternative='two-sided'):
    if type(trials) is not int or not 1 <= trials <= MAX_SAMPLE or type(successes) is not int or not 0 <= successes <= trials:
        raise ValueError('invalid binomial counts')
    probability = _sample([probability], 1)[0]
    if not 0 <= probability <= 1: raise ValueError('probability must be between zero and one')
    return _result(_stats().binomtest(successes, trials, probability, alternative=_alternative(alternative)))


def _table(table):
    if not isinstance(table, (list, tuple)) or not 2 <= len(table) <= 100:
        raise ValueError('contingency table must have at least two rows')
    if not isinstance(table[0], (list, tuple)) or not 2 <= len(table[0]) <= 100:
        raise ValueError('contingency table must have at least two columns')
    if any(not isinstance(row, (list, tuple)) or len(row) != len(table[0]) for row in table):
        raise ValueError('contingency table must be rectangular')
    if any(type(v) is not int or not 0 <= v <= MAX_SAMPLE for row in table for v in row):
        raise ValueError('counts must be nonnegative bounded integers')
    return [list(row) for row in table]


def chi_square_independence(table):
    """Pearson chi-square test without Yates continuity correction."""
    return _result(_stats().chi2_contingency(_table(table), correction=False))


def fisher_exact(table, alternative='two-sided'):
    """Two-by-two Fisher exact test; infinite odds ratios are returned as None."""
    table = _table(table)
    if len(table) != 2 or len(table[0]) != 2: raise ValueError('Fisher test requires a 2x2 table')
    return _result(_stats().fisher_exact(table, alternative=_alternative(alternative)), allow_infinite_statistic=True)


def adjust_pvalues(pvalues, method):
    """Adjust a complete family of p-values, preserving their original order.

    Methods are 'bonferroni', 'holm', and 'benjamini-hochberg'. The latter
    controls false discovery rate under its standard dependence assumptions.
    """
    if method not in ('bonferroni', 'holm', 'benjamini-hochberg'):
        raise ValueError('unknown correction method')
    values = _sample(pvalues, 1)
    if any(not 0 <= v <= 1 for v in values):
        raise ValueError('p-values must be between zero and one')
    n = len(values)
    if method == 'bonferroni':
        return [min(1.0, p*n) for p in values]
    order = sorted(range(n), key=values.__getitem__)
    result = [0.0]*n
    if method == 'holm':
        current = 0.0
        for rank, index in enumerate(order):
            current = max(current, min(1.0, values[index]*(n-rank)))
            result[index] = current
    else:
        current = 1.0
        for rank in range(n-1, -1, -1):
            index = order[rank]
            current = min(current, values[index]*n/(rank+1))
            result[index] = current
    return result
