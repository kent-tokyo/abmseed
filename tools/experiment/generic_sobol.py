"""Model-independent Sobol sensitivity analysis using optional SALib.

Callbacks execute trusted Python code. The estimand is the mean response over
the supplied simulation seeds, conditional on independent uniform parameters.
"""
import copy
import csv
import io
import math
import numbers
import platform
import re
from importlib import metadata
from .digest import canonical, verify, wrap

MAX_ROWS = 32768
MAX_VALUES = 250000
NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')


def _dependencies():
    try:
        import numpy as np
        import scipy
        from SALib.sample import sobol as sampling
        from SALib.analyze import sobol as analysis
        version = metadata.version('SALib')
    except ImportError as exc:
        raise ImportError('Install SALib, NumPy and SciPy for Sobol analysis') from exc
    return np, scipy, sampling, analysis, version


def _name(value):
    if type(value) is not str or not NAME.fullmatch(value): raise ValueError('invalid name')
    return value


def _number(value, name, limit=1e100):
    if isinstance(value, bool) or not isinstance(value, numbers.Real): raise ValueError(f'{name} must be a finite number')
    try: result = float(value)
    except (ValueError, OverflowError): raise ValueError(f'{name} is out of range') from None
    if not math.isfinite(result) or abs(result) > limit or (isinstance(value, numbers.Integral) and int(result) != value):
        raise ValueError(f'{name} must be finite and representable')
    return result


def _seed(value):
    if type(value) is int: number = value
    elif type(value) is str and value.isascii() and value.isdecimal() and len(value) <= 20 and str(int(value)) == value: number = int(value)
    else: raise ValueError('seed must be canonical u64')
    if not 0 <= number < 2**64: raise ValueError('seed must fit u64')
    return str(number)


def _seeds(values):
    if type(values) is not list or not 1 <= len(values) <= 32: raise ValueError('provide 1 to 32 simulation seeds')
    result = [_seed(value) for value in values]
    if len(set(result)) != len(result): raise ValueError('simulation seeds must be distinct')
    return result


def _spec(spec):
    if type(spec) is not dict or set(spec) != {'model','revision','parameters','base_samples','second_order','design_seed'}:
        raise ValueError('invalid design specification')
    parameters = spec['parameters']
    if type(parameters) is not list or not 2 <= len(parameters) <= 8: raise ValueError('provide 2 to 8 parameters')
    axes, names = [], set()
    for axis in parameters:
        if type(axis) is not dict or set(axis) != {'name','lower','upper'}: raise ValueError('invalid parameter')
        name = _name(axis['name'])
        if name in names: raise ValueError('parameter names must be distinct')
        names.add(name)
        low, high = _number(axis['lower'],'lower',1e6), _number(axis['upper'],'upper',1e6)
        if high-low < 1e-12: raise ValueError('parameter bounds must increase by at least 1e-12')
        axes.append({'name':name,'lower':low,'upper':high})
    n = spec['base_samples']
    if type(n) is not int or not 4 <= n <= 4096 or n & (n-1): raise ValueError('base_samples must be a power of two from 4 to 4096')
    if type(spec['second_order']) is not bool: raise ValueError('second_order must be boolean')
    if n * (2 + len(axes)*(2 if spec['second_order'] else 1)) > MAX_ROWS: raise ValueError('design exceeds row limit')
    return {'model':_name(spec['model']),'revision':_name(spec['revision']),'parameters':axes,
            'base_samples':n,'second_order':spec['second_order'],'design_seed':_seed(spec['design_seed'])}


def _runtime():
    np, scipy, _, _, salib = _dependencies()
    return {'python':platform.python_version(), 'implementation':platform.python_implementation(),
            'numpy':np.__version__, 'scipy':scipy.__version__, 'salib':salib}


def _problem(spec):
    return {'num_vars':len(spec['parameters']), 'names':[a['name'] for a in spec['parameters']],
            'bounds':[[a['lower'],a['upper']] for a in spec['parameters']]}


def create_design(spec):
    """Generate a scrambled Sobol design with independent uniform parameters."""
    spec = _spec(spec)
    _, _, sampling, _, _ = _dependencies()
    points = sampling.sample(_problem(spec), spec['base_samples'], calc_second_order=spec['second_order'],
                             scramble=True, skip_values=0, seed=int(spec['design_seed']))
    return wrap({'kind':'generic-sobol-design','version':1,'spec':spec,'runtime':_runtime(),
                 'points':[[float(x) for x in row] for row in points]})


def inspect_design(record):
    data = verify(record)
    if type(data) is not dict or set(data) != {'kind','version','spec','runtime','points'} or data['kind'] != 'generic-sobol-design' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid design record')
    spec = _spec(data['spec'])
    if canonical(spec) != canonical(data['spec']): raise ValueError('noncanonical specification')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation','numpy','scipy','salib'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    axes = spec['parameters']
    dimensions = len(axes)
    stride = 2 + dimensions*(2 if spec['second_order'] else 1)
    points = data['points']
    if type(points) is not list or len(points) != spec['base_samples']*stride: raise ValueError('invalid design length')
    for row in points:
        if type(row) is not list or len(row) != dimensions: raise ValueError('invalid design row')
        for x, axis in zip(row, axes):
            if type(x) is not float: raise ValueError('noncanonical design value')
            x = _number(x, 'design value', 1e6)
            if not axis['lower'] <= x <= axis['upper']: raise ValueError('design point outside bounds')
    for offset in range(0,len(points),stride):
        a,b = points[offset],points[offset+stride-1]
        for j in range(dimensions):
            ab = [b[k] if k == j else a[k] for k in range(dimensions)]
            if points[offset+1+j] != ab: raise ValueError('invalid A/B hybrid')
            if spec['second_order']:
                ba = [a[k] if k == j else b[k] for k in range(dimensions)]
                if points[offset+1+dimensions+j] != ba: raise ValueError('invalid B/A hybrid')
    return copy.deepcopy(data)


def replay_design(record):
    data = inspect_design(record)
    if data['runtime'] != _runtime(): raise ValueError('runtime differs from design')
    return canonical(create_design(data['spec'])) == canonical(record)


def design_points(record):
    data = inspect_design(record)
    return [dict(zip((a['name'] for a in data['spec']['parameters']), point)) for point in data['points']]


def design_csv(record):
    data = inspect_design(record)
    names = [a['name'] for a in data['spec']['parameters']]
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['row'] + ['parameter:'+name for name in names])
    for i,point in enumerate(data['points']): writer.writerow([i]+point)
    return output.getvalue()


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
    return wrap({'kind':'generic-sobol-evaluation','version':1,'design':copy.deepcopy(design),
                 'seeds':seeds, 'metrics':metric_names, 'outputs':outputs,
                 'runtime':runtime})


def inspect_evaluation(record):
    data = verify(record)
    fields = {'kind','version','design','seeds','metrics','outputs','runtime'}
    if type(data) is not dict or set(data) != fields or data['kind'] != 'generic-sobol-evaluation' or type(data['version']) is not int or data['version'] != 1:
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
    confidence = _number(confidence, 'confidence')
    if not 0 < confidence < 1: raise ValueError('confidence must be strictly between 0 and 1')
    seed = _seed(seed)
    spec = data['design']['payload']['spec']
    d, n = len(spec['parameters']), spec['base_samples']
    if n*resamples*(d*d if spec['second_order'] else d) > 2_000_000: raise ValueError('bootstrap work budget exceeded')
    return metric, resamples, confidence, seed


def analyze(record, metric, *, resamples=100, confidence=.95, seed=0):
    """Estimate Sobol indices for the mean over the recorded simulation seeds."""
    data = inspect_evaluation(record)
    metric, resamples, confidence, seed = _analysis_options(data,metric,resamples,confidence,seed)
    np, _, _, analysis, _ = _dependencies()
    spec = data['design']['payload']['spec']
    values = [math.fsum(sample[metric] for sample in row)/len(row) for row in data['outputs']]
    low, high = min(values), max(values)
    if low == high: raise ValueError('constant response has undefined sensitivity indices')
    # Center before scaling to preserve represented differences on large offsets.
    center = low/2 + high/2
    scale = max(abs(value-center) for value in values)
    if not scale: raise ValueError('response variation is not representable')
    normalized = np.asarray([(value-center)/scale for value in values],dtype=float)
    stride = 2 + len(spec['parameters'])*(2 if spec['second_order'] else 1)
    base = np.concatenate((normalized[::stride], normalized[stride-1::stride]))
    # SALib treats base variance below machine epsilon after global normalization
    # as zero. Reject instead of reporting misleading zero sensitivity.
    if np.var(base) <= np.finfo(float).eps*np.var(normalized):
        raise ValueError('base A/B variance is too small for reliable sensitivity estimates')
    result = analysis.analyze(_problem(spec), normalized, calc_second_order=spec['second_order'],
                              num_resamples=resamples, conf_level=confidence,
                              seed=np.random.default_rng(int(seed)), print_to_console=False, parallel=False)
    names = [axis['name'] for axis in spec['parameters']]
    def entry(name, estimate, interval):
        estimate, interval = _number(estimate,'index'), _number(interval,'confidence half-width')
        if interval < 0: raise ValueError('invalid confidence half-width')
        return {'parameter':name,'estimate':estimate,'confidence_half_width':interval}
    first = [entry(name,result['S1'][i],result['S1_conf'][i]) for i,name in enumerate(names)]
    total = [entry(name,result['ST'][i],result['ST_conf'][i]) for i,name in enumerate(names)]
    interactions = []
    if spec['second_order']:
        for i in range(len(names)):
            for j in range(i+1,len(names)):
                item = entry(names[i],result['S2'][i,j],result['S2_conf'][i,j])
                item['other'] = names[j]
                interactions.append(item)
    return wrap({'kind':'generic-sobol-analysis','version':1,'evaluation_digest':record['digest'],
                 'metric':metric,'resamples':resamples,'confidence':confidence,'seed':seed,
                 'first':first,'total':total,'second':interactions,'runtime':_runtime()})


def inspect_analysis(record, evaluation):
    data = verify(record)
    fields = {'kind','version','evaluation_digest','metric','resamples','confidence','seed','first','total','second','runtime'}
    if type(data) is not dict or set(data) != fields or data['kind'] != 'generic-sobol-analysis' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid analysis record')
    eval_data = inspect_evaluation(evaluation)
    if data['evaluation_digest'] != evaluation['digest']: raise ValueError('evaluation digest mismatch')
    _analysis_options(eval_data,data['metric'],data['resamples'],data['confidence'],data['seed'])
    if type(data['seed']) is not str or _seed(data['seed']) != data['seed']: raise ValueError('noncanonical analysis seed')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation','numpy','scipy','salib'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    spec = eval_data['design']['payload']['spec']
    names = [axis['name'] for axis in spec['parameters']]
    for kind in ('first','total'):
        entries = data[kind]
        if type(entries) is not list or len(entries) != len(names): raise ValueError('invalid index entries')
        for entry,name in zip(entries,names):
            if type(entry) is not dict or set(entry) != {'parameter','estimate','confidence_half_width'} or entry['parameter'] != name:
                raise ValueError('invalid index entry')
            _number(entry['estimate'],'index')
            if _number(entry['confidence_half_width'],'confidence half-width') < 0: raise ValueError('invalid confidence half-width')
    pairs = [(a,b) for i,a in enumerate(names) for b in names[i+1:]] if spec['second_order'] else []
    if type(data['second']) is not list or len(data['second']) != len(pairs): raise ValueError('invalid interactions')
    for entry,(a,b) in zip(data['second'],pairs):
        if type(entry) is not dict or set(entry) != {'parameter','other','estimate','confidence_half_width'} or entry['parameter'] != a or entry['other'] != b:
            raise ValueError('invalid interaction')
        _number(entry['estimate'],'index')
        if _number(entry['confidence_half_width'],'confidence half-width') < 0: raise ValueError('invalid confidence half-width')
    return copy.deepcopy(data)


def first_order(record, evaluation):
    return inspect_analysis(record,evaluation)['first']


def total_order(record, evaluation):
    return inspect_analysis(record,evaluation)['total']


def second_order(record, evaluation):
    data = inspect_analysis(record,evaluation)
    if not evaluation['payload']['design']['payload']['spec']['second_order']: raise ValueError('second-order design was not requested')
    return data['second']


def rank_parameters(record, evaluation, order='total'):
    data = inspect_analysis(record,evaluation)
    if order not in ('first','total'): raise ValueError('order must be first or total')
    return sorted(data[order], key=lambda item:-item['estimate'])


def rank_interactions(record, evaluation):
    return sorted(second_order(record,evaluation), key=lambda item:-item['estimate'])


def confidence_intervals(record, evaluation, order='total'):
    data = inspect_analysis(record,evaluation)
    if order not in ('first','total','second'): raise ValueError('invalid index order')
    if order == 'second' and not evaluation['payload']['design']['payload']['spec']['second_order']:
        raise ValueError('second-order design was not requested')
    result = []
    for item in data[order]:
        low = _number(item['estimate']-item['confidence_half_width'],'interval')
        high = _number(item['estimate']+item['confidence_half_width'],'interval')
        row = {'parameter':item['parameter'],'lower':low,'upper':high}
        if order == 'second': row['other'] = item['other']
        result.append(row)
    return result


def sample_rows(record):
    data = inspect_evaluation(record)
    design = data['design']['payload']
    names = [axis['name'] for axis in design['spec']['parameters']]
    result = []
    for index,(point,samples) in enumerate(zip(design['points'],data['outputs'])):
        for seed,metrics in zip(data['seeds'],samples):
            result.append({'row':index,'seed':seed,'parameters':dict(zip(names,point)), 'metrics':dict(metrics)})
    return result


def samples_csv(record):
    data = inspect_evaluation(record)
    names = [a['name'] for a in data['design']['payload']['spec']['parameters']]
    columns = ['row','seed'] + ['parameter:'+n for n in names] + ['metric:'+n for n in data['metrics']]
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=columns,lineterminator='\n')
    writer.writeheader()
    for row in sample_rows(record):
        item = {'row':row['row'],'seed':row['seed']}
        item.update({'parameter:'+n:row['parameters'][n] for n in names})
        item.update({'metric:'+n:row['metrics'][n] for n in data['metrics']})
        writer.writerow(item)
    return output.getvalue()


def indices_csv(record, evaluation):
    data = inspect_analysis(record,evaluation)
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=['order','parameter','other','estimate','confidence_half_width'],lineterminator='\n')
    writer.writeheader()
    for order in ('first','total','second'):
        for entry in data[order]: writer.writerow({'order':order, **entry})
    return output.getvalue()


def describe(record):
    data = inspect_evaluation(record)
    design = data['design']['payload']
    return {'model':design['spec']['model'],'revision':design['spec']['revision'],
            'parameters':[axis['name'] for axis in design['spec']['parameters']],
            'rows':len(design['points']),'simulations':len(design['points'])*len(data['seeds']),
            'seeds':data['seeds'][:], 'metrics':data['metrics'][:], 'second_order':design['spec']['second_order']}
