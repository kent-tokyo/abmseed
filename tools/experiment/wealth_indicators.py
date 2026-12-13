"""Distributional indicators for nonnegative integer agent wealth."""
from fractions import Fraction
import json
import math
import statistics
import sys

from .quantile_utils import linear_quantile
from . import exchange_experiment as exchange
from .digest import load_json

MAX_AGENTS = 100_000
MAX_BALANCE = 2**53


def _values(values):
    if type(values) is not list or not 1 <= len(values) <= MAX_AGENTS:
        raise ValueError('balances must be a nonempty array within the agent limit')
    if any(type(v) is not int or not 0 <= v <= MAX_BALANCE for v in values):
        raise ValueError('balances must be nonnegative exactly representable integers')
    return values


def _number(value, name, low, high, include_low=True):
    if type(value) not in (int,float):
        raise ValueError(f'invalid {name}')
    try:
        value=float(value)
    except OverflowError:
        raise ValueError(f'invalid {name}') from None
    if not math.isfinite(value) or not (low <= value <= high if include_low else low < value <= high):
        raise ValueError(f'invalid {name}')
    return value


def _mean(values):
    return sum(values)/len(values)


def _quantile(values, p):
    return linear_quantile(sorted(values), p)


def _gini(values):
    total=sum(values)
    if total == 0:
        return None
    n=len(values)
    return sum((2*i-n-1)*v for i,v in enumerate(sorted(values),1))/(n*total)


def _deviations(values):
    total=sum(values);n=len(values)
    return [(v*n-total)/total for v in values]


def _theil_term(d):
    if d == -1:
        return 1.0
    if abs(d) < 1e-4:
        return d*d*(.5+d*(-1/6+d*(1/12+d*(-1/20+d/30))))
    return (1+d)*math.log1p(d)-d


def _mld_term(d):
    if abs(d) < 1e-4:
        return d*d*(.5+d*(-1/3+d*(1/4+d*(-1/5+d/6))))
    return d-math.log1p(d)


def mean_absolute_deviation(values):
    values=_values(values);n=len(values);total=sum(values)
    # Integer deviations avoid rounding a large non-integral mean first.
    return sum(abs(v*n-total) for v in values)/(n*n)


def median_absolute_deviation(values):
    values=sorted(_values(values));n=len(values)
    # Keep the midpoint and deviations integral until the final conversion.
    median_twice=values[(n-1)//2]+values[n//2]
    deviations=sorted(abs(2*v-median_twice) for v in values)
    return (deviations[(n-1)//2]+deviations[n//2])/4


def interquartile_range(values):
    values=sorted(_values(values))
    def quartile(numerator):
        position=Fraction((len(values)-1)*numerator,4)
        lo=position.numerator//position.denominator
        hi=min(lo+1,len(values)-1)
        return values[lo]+(values[hi]-values[lo])*(position-lo)
    return float(quartile(3)-quartile(1))


def population_stddev(values):
    return statistics.pstdev(_values(values))


def coefficient_of_variation(values):
    values=_values(values);mean=_mean(values)
    return statistics.pstdev(values)/mean if mean else None


def relative_mean_deviation(values):
    values=_values(values);n=len(values);total=sum(values)
    return sum(abs(v*n-total) for v in values)/(n*total) if total else None


def gini_coefficient(values):
    return _gini(_values(values))


def hoover_index(values):
    result=relative_mean_deviation(values)
    return result/2 if result is not None else None


def theil_t(values):
    values=_values(values);total=sum(values)
    if not total:
        return None
    return statistics.fmean(_theil_term(d) for d in _deviations(values))


def mean_log_deviation(values):
    values=_values(values);mean=_mean(values)
    if not mean or any(v==0 for v in values):
        return None
    return statistics.fmean(_mld_term(d) for d in _deviations(values))


def atkinson_index(values, epsilon):
    values=_values(values);epsilon=_number(epsilon,'epsilon',0,2,False);mean=_mean(values)
    if epsilon < 1e-9:
        raise ValueError('epsilon must be at least 1e-9 for numerical stability')
    if not mean:
        return None
    if epsilon >= 1 and any(v==0 for v in values):
        return 1.0
    deviations=_deviations(values)
    if epsilon == 1:
        return max(0.0,min(1.0,-math.expm1(-statistics.fmean(_mld_term(d) for d in deviations))))
    power=1-epsilon
    def term(d):
        if d == -1:
            return power-1
        if abs(d) < 1e-4:
            return power*(power-1)*d*d*(.5+(power-2)*d/6+(power-2)*(power-3)*d*d/24)
        return math.expm1(power*math.log1p(d))-power*d
    result=-math.expm1(math.log1p(statistics.fmean(term(d) for d in deviations))/power)
    return max(0.0,min(1.0,result))


def generalized_entropy_2(values):
    values=_values(values);mean=_mean(values)
    if not mean:
        return None
    return statistics.pvariance(values)/(2*mean*mean)


def jain_fairness(values):
    values=_values(values);total=sum(values)
    return (total*total)/(len(values)*sum(v*v for v in values)) if total else None


def poverty_headcount(values, line):
    values=_values(values);line=_number(line,'poverty line',0,MAX_BALANCE,False)
    return sum(v<line for v in values)/len(values)


def poverty_gap(values, line):
    values=_values(values);line=_number(line,'poverty line',0,MAX_BALANCE,False)
    return statistics.fmean((line-v)/line if v<line else 0 for v in values)


def poverty_severity(values, line):
    values=_values(values);line=_number(line,'poverty line',0,MAX_BALANCE,False)
    return statistics.fmean(((line-v)/line)**2 if v<line else 0 for v in values)


def watts_poverty_index(values, line):
    values=_values(values);line=_number(line,'poverty line',0,MAX_BALANCE,False)
    if any(v==0 for v in values):
        return None
    return statistics.fmean(math.log(line/v) if v<line else 0 for v in values)


def sen_poverty_index(values, line):
    values=_values(values);line=_number(line,'poverty line',0,MAX_BALANCE,False)
    poor=[v for v in values if v<line]
    if not poor:
        return 0.0
    headcount=len(poor)/len(values)
    gap=(line-_mean(poor))/line
    poor_gini=_gini(poor)
    return headcount*(gap+(1-gap)*(poor_gini if poor_gini is not None else 0.0))


def percentile_ratio(values, lower=.1, upper=.9):
    values=_values(values)
    lower=_number(lower,'lower quantile',0,1)
    upper=_number(upper,'upper quantile',0,1)
    if lower >= upper:
        raise ValueError('lower quantile must be less than upper quantile')
    bottom=_quantile(values,lower)
    return _quantile(values,upper)/bottom if bottom else None


def _portion(values, low_tenths, high_tenths):
    ordered=sorted(values);n=len(ordered)
    left,right=low_tenths*n,high_tenths*n
    # Integer tenths preserve fractional boundary weights without float drift.
    return sum(v*max(0,min((i+1)*10,right)-max(i*10,left)) for i,v in enumerate(ordered))


def palma_ratio(values):
    values=_values(values)
    bottom=_portion(values,0,4)
    return _portion(values,9,10)/bottom if bottom else None


def median_to_mean_ratio(values):
    values=_values(values);mean=_mean(values)
    return statistics.median(values)/mean if mean else None


def sen_social_welfare(values):
    values=_values(values);gini=_gini(values)
    return _mean(values)*(1-gini) if gini is not None else None


def shannon_wealth_entropy(values):
    values=_values(values);total=sum(values)
    if not total:
        return None
    return -math.fsum((v/total)*math.log(v/total) for v in values if v)


def effective_wealth_holders(values):
    entropy=shannon_wealth_entropy(values)
    return math.exp(entropy) if entropy is not None else None


def theil_decomposition(values, groups):
    values=_values(values)
    if type(groups) is not list or len(groups)!=len(values) or any(type(g) is not str or not g or len(g)>64 for g in groups):
        raise ValueError('groups must identify every agent with a nonempty string')
    total=sum(values)
    if not total:
        return None
    by_group={}
    for name,value in zip(groups,values):
        by_group.setdefault(name,[]).append(value)
    rows=[];within=between=0.0
    for name,group in sorted(by_group.items()):
        group_total=sum(group);weight=group_total/total
        local=theil_t(group)
        within_part=weight*local if local is not None else 0.0
        deviation=(group_total*len(values)-total*len(group))/(total*len(group))
        stable_between=(len(group)/len(values))*_theil_term(deviation)
        # Individual conventional contributions may be negative. Accumulate
        # the equivalent regularized form to preserve near-equality precision.
        between_part=(weight*(math.log(group_total)+math.log(len(values))-math.log(total)-math.log(len(group)))
                      if group_total else 0.0)
        within+=within_part;between+=stable_between
        rows.append({'group':name,'population':len(group),'wealth_share':weight,
                     'within':within_part,'between':between_part})
    return {'theil_t':theil_t(values),'within':within,'between':between,'groups':rows}


def from_exchange(record, offset):
    return list(exchange.snapshot(record,offset)['balances'])


_NAMES=('mean_absolute_deviation','median_absolute_deviation','interquartile_range','population_stddev',
        'coefficient_of_variation','relative_mean_deviation','gini_coefficient','hoover_index','theil_t',
        'mean_log_deviation','atkinson_index','generalized_entropy_2','jain_fairness','poverty_headcount',
        'poverty_gap','poverty_severity','watts_poverty_index','sen_poverty_index','percentile_ratio',
        'palma_ratio','median_to_mean_ratio','sen_social_welfare','shannon_wealth_entropy',
        'effective_wealth_holders','theil_decomposition')
_OPERATIONS={name.replace('_','-'):globals()[name] for name in _NAMES}


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in (*_OPERATIONS,'from-exchange'):
        raise SystemExit('usage: python -m tools.experiment.wealth_indicators OPERATION < request.json')
    request=load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    result=(from_exchange if sys.argv[1]=='from-exchange' else _OPERATIONS[sys.argv[1]])(**request)
    json.dump(result,sys.stdout,ensure_ascii=False,allow_nan=False)
    sys.stdout.write('\n')


if __name__=='__main__':
    main()
