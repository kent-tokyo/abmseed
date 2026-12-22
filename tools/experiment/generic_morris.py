"""Model-independent Morris sensitivity screening using optional SALib.

Callbacks execute trusted Python code. The estimand is the mean response over
the supplied simulation seeds, conditional on independent uniform parameters.
"""
import copy
import csv
import io
import math
import platform
import re
from importlib import metadata
from .digest import canonical, verify, wrap
from .sensitivity_common import (
    MAX_ROWS, MAX_VALUES, _name, _number, _seed, _seeds, _problem, design_table, evaluation_rows, point_dicts, samples_table,
)



def _dependencies():
    try:
        import numpy as np
        import scipy
        from SALib.sample import morris as sampling
        from SALib.analyze import morris as analysis
        version = metadata.version('SALib')
    except ImportError as exc:
        raise ImportError('Install SALib, NumPy and SciPy for Morris analysis') from exc
    match = re.match(r'^(\d+)\.(\d+)\.', version)
    if not match or int(match.group(1)) != 1 or int(match.group(2)) < 6:
        raise ImportError('Morris analysis requires SALib >= 1.6 and < 2')
    return np, scipy, sampling, analysis, version


def _spec(spec):
    if type(spec) is not dict or set(spec) != {'model','revision','parameters','trajectories','levels','design_seed'}:
        raise ValueError('invalid design specification')
    parameters = spec['parameters']
    if type(parameters) is not list or not 2 <= len(parameters) <= 8: raise ValueError('provide 2 to 8 parameters')
    levels = spec['levels']
    if type(levels) is not int or not 4 <= levels <= 20 or levels % 2: raise ValueError('levels must be even and between 4 and 20')
    axes, names = [], set()
    for axis in parameters:
        if type(axis) is not dict or set(axis) != {'name','lower','upper'}: raise ValueError('invalid parameter')
        name = _name(axis['name'])
        if name in names: raise ValueError('parameter names must be distinct')
        names.add(name)
        low, high = _number(axis['lower'],'lower',1e6), _number(axis['upper'],'upper',1e6)
        if high-low < 1e-12 or high-low <= 16*levels*max(math.ulp(low),math.ulp(high)):
            raise ValueError('parameter bounds are too narrow or not increasing')
        axes.append({'name':name,'lower':low,'upper':high})
    n = spec['trajectories']
    if type(n) is not int or not 2 <= n <= 4096: raise ValueError('trajectories must be between 2 and 4096')
    if n*(len(axes)+1) > MAX_ROWS: raise ValueError('design exceeds row limit')
    return {'model':_name(spec['model']),'revision':_name(spec['revision']), 'parameters':axes,
            'trajectories':n,'levels':levels,'design_seed':_seed(spec['design_seed'])}


def _runtime():
    np, scipy, _, _, salib = _dependencies()
    return {'python':platform.python_version(),'implementation':platform.python_implementation(),
            'numpy':np.__version__,'scipy':scipy.__version__,'salib':salib}


def create_design(spec):
    """Generate seeded Morris trajectories across independent uniform ranges."""
    spec = _spec(spec)
    _, _, sampling, _, _ = _dependencies()
    points = sampling.sample(_problem(spec), spec['trajectories'], num_levels=spec['levels'],
                             optimal_trajectories=None, seed=int(spec['design_seed']))
    return wrap({'kind':'generic-morris-design','version':1,'spec':spec,'runtime':_runtime(),
                 'points':[[float(x) for x in row] for row in points]})


def _grid_index(value, axis, levels):
    low, high = axis['lower'],axis['upper']
    if type(value) is not float or not low <= _number(value,'design value',1e6) <= high:
        raise ValueError('design point outside bounds or noncanonical')
    index = round((value-low)/(high-low)*(levels-1))
    expected = low + index*(high-low)/(levels-1)
    tolerance = 4*max(math.ulp(low),math.ulp(high),math.ulp(value))
    if not 0 <= index < levels or abs(expected-value) > tolerance:
        raise ValueError('design point is not on the specified grid')
    return index


def inspect_design(record):
    data = verify(record)
    if type(data) is not dict or set(data) != {'kind','version','spec','runtime','points'} or data['kind'] != 'generic-morris-design' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid design record')
    spec = _spec(data['spec'])
    if canonical(spec) != canonical(data['spec']): raise ValueError('noncanonical specification')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation','numpy','scipy','salib'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    axes, levels = spec['parameters'],spec['levels']
    d, points = len(axes),data['points']
    if type(points) is not list or len(points) != spec['trajectories']*(d+1): raise ValueError('invalid design length')
    grids = []
    for row in points:
        if type(row) is not list or len(row) != d: raise ValueError('invalid design row')
        grids.append([_grid_index(value,axis,levels) for value,axis in zip(row,axes)])
    for start in range(0,len(points),d+1):
        changed = []
        for left,right in zip(grids[start:start+d],grids[start+1:start+d+1]):
            axes_changed = [i for i in range(d) if left[i] != right[i]]
            if len(axes_changed) != 1 or abs(left[axes_changed[0]]-right[axes_changed[0]]) != levels//2:
                raise ValueError('invalid Morris trajectory step')
            changed.append(axes_changed[0])
        if len(set(changed)) != d: raise ValueError('each trajectory must change each parameter exactly once')
    return copy.deepcopy(data)


def replay_design(record):
    data = inspect_design(record)
    if data['runtime'] != _runtime(): raise ValueError('runtime differs from design')
    return canonical(create_design(data['spec'])) == canonical(record)


def design_points(record):
    return point_dicts(inspect_design(record))


def design_csv(record):
    return design_table(inspect_design(record))


def evaluate(design, simulator, seeds):
    """Evaluate every design point with the same explicit simulation seeds."""
    if not callable(simulator): raise ValueError('simulator must be callable')
    data = inspect_design(design)
    runtime = _runtime()
    seeds = _seeds(seeds)
    if len(data['points'])*len(seeds) > MAX_VALUES: raise ValueError('simulation budget exceeded')
    names = [a['name'] for a in data['spec']['parameters']]
    outputs, metric_names = [], None
    for point in data['points']:
        samples = []
        for seed in seeds:
            value = simulator(dict(zip(names,point)), int(seed))
            if type(value) is not dict or not 1 <= len(value) <= 16 or any(type(k) is not str for k in value):
                raise ValueError('simulator must return 1 to 16 named metrics')
            current = sorted(_name(key) for key in value)
            if metric_names is None:
                metric_names = current
                if len(data['points'])*len(seeds)*len(current) > MAX_VALUES: raise ValueError('metric budget exceeded')
            if current != metric_names: raise ValueError('metric names differ between simulations')
            samples.append({name:_number(value[name],name) for name in current})
        outputs.append(samples)
    return wrap({'kind':'generic-morris-evaluation','version':1,'design':copy.deepcopy(design),
                 'seeds':seeds, 'metrics':metric_names, 'outputs':outputs,
                 'runtime':runtime})


def inspect_evaluation(record):
    data = verify(record)
    fields = {'kind','version','design','seeds','metrics','outputs','runtime'}
    if type(data) is not dict or set(data) != fields or data['kind'] != 'generic-morris-evaluation' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid evaluation record')
    design = inspect_design(data['design'])
    if _seeds(data['seeds']) != data['seeds']: raise ValueError('noncanonical seeds')
    if type(data['metrics']) is not list or not 1 <= len(data['metrics']) <= 16 or any(type(k) is not str for k in data['metrics']): raise ValueError('invalid metrics')
    if sorted(set(data['metrics'])) != data['metrics'] or any(_name(k) != k for k in data['metrics']): raise ValueError('invalid metrics')
    outputs = data['outputs']
    if type(outputs) is not list or len(outputs) != len(design['points']) or len(outputs)*len(data['seeds'])*len(data['metrics']) > MAX_VALUES:
        raise ValueError('invalid or oversized output')
    for row in outputs:
        if type(row) is not list or len(row) != len(data['seeds']): raise ValueError('invalid simulation results')
        for value in row:
            if type(value) is not dict or set(value) != set(data['metrics']): raise ValueError('invalid simulation metrics')
            for item in value.values():
                if type(item) is not float: raise ValueError('noncanonical simulation metric')
                _number(item,'simulation metric')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation','numpy','scipy','salib'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    return copy.deepcopy(data)


def replay_evaluation(record, simulator):
    data = inspect_evaluation(record)
    if data['runtime'] != _runtime(): raise ValueError('runtime differs from evaluation')
    return canonical(evaluate(data['design'],simulator,data['seeds'])) == canonical(record)


def reevaluate_independent(record, simulator, seeds):
    data = inspect_evaluation(record)
    seeds = _seeds(seeds)
    if set(seeds) & set(data['seeds']): raise ValueError('reevaluation seeds must be disjoint')
    return evaluate(data['design'], simulator, seeds)




def _analysis_options(data, metric, resamples, confidence, seed):
    if type(metric) is not str or metric not in data['metrics']: raise ValueError('unknown metric')
    if type(resamples) is not int or not 2 <= resamples <= 1000: raise ValueError('resamples must be between 2 and 1000')
    confidence = _number(confidence,'confidence')
    if not 0 < confidence < 1: raise ValueError('confidence must be strictly between 0 and 1')
    seed = _seed(seed)
    spec = data['design']['payload']['spec']
    if spec['trajectories']*len(spec['parameters'])*resamples > 2_000_000: raise ValueError('bootstrap work budget exceeded')
    return metric,resamples,confidence,seed


def _averages(data, metric):
    return [math.fsum(sample[metric] for sample in row)/len(row) for row in data['outputs']]


def _effects(data, metric):
    design = data['design']['payload']
    spec, points = design['spec'],design['points']
    names = [axis['name'] for axis in spec['parameters']]
    d = len(names)
    delta = spec['levels']/(2*(spec['levels']-1))
    averages = _averages(data, metric)
    result = []
    for trajectory,start in enumerate(range(0,len(points),d+1)):
        for step in range(d):
            before,after = points[start+step],points[start+step+1]
            changed = [i for i in range(d) if before[i] != after[i]]
            if len(changed) != 1: raise ValueError('invalid trajectory step')
            index = changed[0]
            direction = 1 if after[index] > before[index] else -1
            value = (averages[start+step+1]-averages[start+step])/(direction*delta)
            result.append({'trajectory':trajectory,'parameter':names[index], 'effect':_number(value,'elementary effect',1e102)})
    return result


def _mean(values):
    anchor = values[0]
    return anchor + math.fsum(value-anchor for value in values)/len(values)


def _stddev(values):
    anchor = values[0]
    center = math.fsum(value-anchor for value in values)/len(values)
    deviations = [value-anchor-center for value in values]
    scale = max(map(abs,deviations))
    return scale*math.sqrt(math.fsum((value/scale)**2 for value in deviations)/(len(values)-1)) if scale else 0.0


def analyze(record, metric, *, resamples=100, confidence=.95, seed=0):
    """Estimate unscaled Morris elementary effects for the finite-seed mean."""
    data = inspect_evaluation(record)
    metric,resamples,confidence,seed = _analysis_options(data,metric,resamples,confidence,seed)
    np, scipy, _, _, _ = _dependencies()
    spec = data['design']['payload']['spec']
    names = [axis['name'] for axis in spec['parameters']]
    effects = _effects(data,metric)
    rng = np.random.default_rng(int(seed))
    z = float(scipy.stats.norm.isf((1-confidence)/2))
    summary = []
    for name in names:
        values = [row['effect'] for row in effects if row['parameter'] == name]
        absolute = [abs(value) for value in values]
        indices = rng.integers(len(values),size=(resamples,len(values)))
        boot = [_mean([absolute[int(index)] for index in row]) for row in indices]
        row = {'parameter':name, 'mu':_number(_mean(values),'mu',1e102),
               'mu_star':_number(_mean(absolute),'mu_star',1e102),
               'sigma':_number(_stddev(values),'sigma',1e102),
               'confidence_half_width':_number(z*_stddev(boot),'confidence half-width',1e102)}
        summary.append(row)
    return wrap({'kind':'generic-morris-analysis','version':1,'evaluation_digest':record['digest'],
                 'metric':metric,'resamples':resamples,'confidence':confidence,'seed':seed,
                 'summary':summary,'effects':effects,'runtime':_runtime()})


def inspect_analysis(record, evaluation):
    data = verify(record)
    fields = {'kind','version','evaluation_digest','metric','resamples','confidence','seed','summary','effects','runtime'}
    if type(data) is not dict or set(data) != fields or data['kind'] != 'generic-morris-analysis' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid analysis record')
    ev = inspect_evaluation(evaluation)
    if data['evaluation_digest'] != evaluation['digest']: raise ValueError('evaluation digest mismatch')
    _analysis_options(ev,data['metric'],data['resamples'],data['confidence'],data['seed'])
    if type(data['seed']) is not str or _seed(data['seed']) != data['seed']: raise ValueError('noncanonical analysis seed')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation','numpy','scipy','salib'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    names = [axis['name'] for axis in ev['design']['payload']['spec']['parameters']]
    if type(data['summary']) is not list or len(data['summary']) != len(names): raise ValueError('invalid sensitivity summary')
    for row,name in zip(data['summary'],names):
        if type(row) is not dict or set(row) != {'parameter','mu','mu_star','sigma','confidence_half_width'} or row['parameter'] != name:
            raise ValueError('invalid summary row')
        for field in ('mu','mu_star','sigma','confidence_half_width'):
            value = _number(row[field],field,1e102)
            if field != 'mu' and value < 0: raise ValueError('invalid sensitivity result')
    # Elementary effects are independently recomputed from the linked evaluation.
    if canonical(data['effects']) != canonical(_effects(ev,data['metric'])): raise ValueError('elementary effects differ from evaluation')
    for row in data['summary']:
        values = [item['effect'] for item in data['effects'] if item['parameter'] == row['parameter']]
        mean = _mean(values)
        mean_abs = _mean([abs(value) for value in values])
        stddev = _stddev(values)
        tolerance = max(1e-300, max(map(abs,values))*1e-10)
        if any(abs(row[field]-expected) > tolerance for field,expected in (('mu',mean),('mu_star',mean_abs),('sigma',stddev))):
            raise ValueError('sensitivity summary differs from elementary effects')
    return copy.deepcopy(data)


def elementary_effects(record, evaluation):
    return inspect_analysis(record,evaluation)['effects']


def mu(record, evaluation):
    return [{'parameter':row['parameter'],'value':row['mu']} for row in inspect_analysis(record,evaluation)['summary']]


def mu_star(record, evaluation):
    return [{'parameter':row['parameter'],'value':row['mu_star']} for row in inspect_analysis(record,evaluation)['summary']]


def sigma(record, evaluation):
    return [{'parameter':row['parameter'],'value':row['sigma']} for row in inspect_analysis(record,evaluation)['summary']]


def confidence_intervals(record, evaluation):
    return [{'parameter':row['parameter'],
             'lower':_number(row['mu_star']-row['confidence_half_width'],'confidence limit',1e102),
             'upper':_number(row['mu_star']+row['confidence_half_width'],'confidence limit',1e102)}
            for row in inspect_analysis(record,evaluation)['summary']]


def rank_parameters(record, evaluation):
    return sorted(inspect_analysis(record,evaluation)['summary'],key=lambda row:-row['mu_star'])


def sample_rows(record):
    return evaluation_rows(inspect_evaluation(record))


def samples_csv(record):
    data = inspect_evaluation(record)
    return samples_table(data, sample_rows(record))


def effects_csv(record, evaluation):
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=['trajectory','parameter','effect'],lineterminator='\n')
    writer.writeheader()
    writer.writerows(elementary_effects(record,evaluation))
    return output.getvalue()


def indices_csv(record, evaluation):
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=['parameter','mu','mu_star','sigma','confidence_half_width'],lineterminator='\n')
    writer.writeheader()
    writer.writerows(inspect_analysis(record,evaluation)['summary'])
    return output.getvalue()


def describe(record):
    data = inspect_evaluation(record)
    spec = data['design']['payload']['spec']
    return {'model':spec['model'],'revision':spec['revision'], 'parameters':[a['name'] for a in spec['parameters']],
            'trajectories':spec['trajectories'],'levels':spec['levels'], 'rows':len(data['outputs']),
            'simulations':len(data['outputs'])*len(data['seeds']), 'seeds':data['seeds'][:], 'metrics':data['metrics'][:]}
