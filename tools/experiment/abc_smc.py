"""Sequential approximate Bayesian computation for custom simulation models.

This reference implementation uses independent uniform priors, fixed tolerances,
a diagonal Gaussian proposal and likelihood-free weighted particles. Simulator
callbacks are trusted local code. See the guide for assumptions and limits.
"""
import copy
import csv
import io
import math
import numbers
import platform
import random
import re
from .digest import canonical, verify, wrap

MAX_PARTICLES = 200
MAX_PROPOSALS = 100_000
NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
FIELDS = {'kind','version','spec','runtime','rng_state','populations','pending','pending_attempts','attempts','simulations'}


def _number(value, name, low=-1e9, high=1e9):
    if isinstance(value, bool) or not isinstance(value, numbers.Real): raise ValueError(f'{name} must be numeric')
    original = value
    try: value = float(value)
    except OverflowError: raise ValueError(f'{name} is out of range') from None
    if not math.isfinite(value) or not low <= value <= high or (isinstance(original, numbers.Integral) and int(value) != original): raise ValueError(f'{name} is out of range')
    return value


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high: raise ValueError(f'invalid {name}')
    return value


def _seed(value):
    if type(value) is int: number = value
    elif type(value) is str and value.isascii() and value.isdecimal() and len(value) <= 20 and str(int(value)) == value: number = int(value)
    else: raise ValueError('seed must be canonical u64')
    return str(_integer(number, 'seed', 0, 2**64-1))


def _name(value):
    if type(value) is not str or not NAME.fullmatch(value): raise ValueError('invalid name')
    return value


def _spec(raw):
    fields = {'parameters','observed','particles','tolerances','seed','replicates'}
    if type(raw) is not dict or set(raw) != fields: raise ValueError('invalid specification')
    axes = raw['parameters']
    if type(axes) is not list or not 1 <= len(axes) <= 8: raise ValueError('provide 1 to 8 parameters')
    params, names = [], set()
    for axis in axes:
        if type(axis) is not dict or set(axis) != {'name','lower','upper'}: raise ValueError('invalid parameter')
        name = _name(axis['name'])
        if name in names: raise ValueError('parameter names must be unique')
        names.add(name)
        low, high = _number(axis['lower'],'lower',-1e6,1e6), _number(axis['upper'],'upper',-1e6,1e6)
        if high-low < 1e-12: raise ValueError('parameter bounds must be increasing and at least 1e-12 apart')
        params.append({'name':name,'lower':low,'upper':high})
    observed = raw['observed']
    if type(observed) is not dict or not 1 <= len(observed) <= 16: raise ValueError('provide 1 to 16 observed summaries')
    if any(type(name) is not str for name in observed): raise ValueError('invalid summary name')
    metrics = {}
    for name in sorted(observed):
        _name(name)
        spec = observed[name]
        if type(spec) is not dict or set(spec) != {'target','scale'}: raise ValueError('invalid observed summary')
        metrics[name] = {'target':_number(spec['target'],'target'), 'scale':_number(spec['scale'],'scale',1e-9,1e9)}
    particles = _integer(raw['particles'],'particles',2,MAX_PARTICLES)
    replicates = _integer(raw['replicates'],'replicates',1,20)
    tolerances = raw['tolerances']
    if type(tolerances) is not list or not 1 <= len(tolerances) <= 50: raise ValueError('provide 1 to 50 tolerances')
    tolerances = [_number(x,'tolerance',0,1e18) for x in tolerances]
    if any(a < b for a,b in zip(tolerances,tolerances[1:])): raise ValueError('tolerances must be nonincreasing')
    if particles*particles*len(params)*len(tolerances) > 10_000_000: raise ValueError('population work budget exceeded')
    return {'parameters':params,'observed':metrics,'particles':particles,'tolerances':tolerances,'seed':_seed(raw['seed']),'replicates':replicates}


def _distance(summary, observed):
    return math.hypot(*((summary[name]-details['target'])/details['scale'] for name, details in observed.items()))


def _rng_state(rng):
    version, words, cached = rng.getstate()
    return [version, list(words), cached]


def _restore(raw):
    if type(raw) is not list or len(raw) != 3 or type(raw[0]) is not int or raw[0] != 3 or type(raw[1]) is not list or len(raw[1]) != 625:
        raise ValueError('invalid random state')
    if any(type(w) is not int or not 0 <= w < 2**32 for w in raw[1][:-1]) or type(raw[1][-1]) is not int or not 0 <= raw[1][-1] <= 624:
        raise ValueError('invalid random state')
    if raw[2] is not None: _number(raw[2], 'cached Gaussian', -1e9, 1e9)
    rng = random.Random()
    try: rng.setstate((raw[0], tuple(raw[1]), raw[2]))
    except (ValueError, TypeError, OverflowError): raise ValueError('invalid random state') from None
    return rng


def initialize(spec):
    """Create an empty, serializable checkpoint."""
    spec = _spec(spec)
    return wrap({'kind':'abc-smc', 'version':1, 'spec':spec,
                 'runtime':{'python':platform.python_version(), 'implementation':platform.python_implementation()},
                 'rng_state':_rng_state(random.Random(int(spec['seed']))), 'populations':[], 'pending':[],
                 'pending_attempts':0, 'attempts':0, 'simulations':0})


def _kernel(previous, axes):
    result = []
    for index, axis in enumerate(axes):
        mean = math.fsum(row['weight']*row['parameters'][index] for row in previous)
        variance = math.fsum(row['weight']*(row['parameters'][index]-mean)**2 for row in previous)
        result.append(max(math.sqrt(2*variance), (axis['upper']-axis['lower'])*1e-6))
    return result


def _log_weight(point, previous, sigmas):
    terms = []
    for row in previous:
        if row['weight'] == 0: continue
        term = math.log(row['weight'])
        for value, center, sigma in zip(point, row['parameters'], sigmas):
            term -= math.log(sigma) + .5*math.log(2*math.pi) + .5*((value-center)/sigma)**2
        terms.append(term)
    if not terms: raise ValueError('previous population has no positive weight')
    pivot = max(terms)
    return -(pivot + math.log(math.fsum(math.exp(term-pivot) for term in terms)))


def _normalize(pending):
    peak = max(row['log_weight'] for row in pending)
    weights = [math.exp(row['log_weight']-peak) for row in pending]
    total = math.fsum(weights)
    return [dict(parameters=row['parameters'][:], summaries=dict(row['summaries']), distance=row['distance'],
                 seeds=row['seeds'][:], weight=weight/total) for row, weight in zip(pending, weights)]


def _particle(row, spec, tolerance, *, pending):
    expected = {'parameters','summaries','distance','seeds','log_weight' if pending else 'weight'}
    if type(row) is not dict or set(row) != expected: raise ValueError('invalid particle')
    params = row['parameters']
    if type(params) is not list or len(params) != len(spec['parameters']): raise ValueError('invalid particle parameters')
    for value, axis in zip(params, spec['parameters']):
        _number(value, 'parameter', axis['lower'], axis['upper'])
    summaries = row['summaries']
    if type(summaries) is not dict or set(summaries) != set(spec['observed']): raise ValueError('invalid particle summaries')
    for value in summaries.values(): _number(value,'summary')
    distance = _number(row['distance'],'distance',0,1e19)
    if not math.isclose(distance, _distance(summaries,spec['observed']), rel_tol=1e-12, abs_tol=1e-12) or distance > tolerance:
        raise ValueError('particle distance mismatch')
    if type(row['seeds']) is not list or len(row['seeds']) != spec['replicates'] or any(type(s) is not str or _seed(s) != s for s in row['seeds']):
        raise ValueError('invalid simulation seeds')
    if pending: _number(row['log_weight'],'log weight',-1e27,1e27)
    else: _number(row['weight'],'weight',0,1)


def inspect(record):
    """Validate and detach a checkpoint, including particle and RNG invariants."""
    data = verify(record)
    if type(data) is not dict or set(data) != FIELDS or data['kind'] != 'abc-smc' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid checkpoint')
    spec = _spec(data['spec'])
    if canonical(spec) != canonical(data['spec']): raise ValueError('noncanonical specification')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    _restore(data['rng_state'])
    populations = data['populations']
    if type(populations) is not list or len(populations) > len(spec['tolerances']): raise ValueError('invalid populations')
    attempts = 0
    for index, population in enumerate(populations):
        if type(population) is not dict or set(population) != {'tolerance','attempts','particles'} or type(population['tolerance']) is not float or population['tolerance'] != spec['tolerances'][index]: raise ValueError('invalid population')
        rows = population['particles']
        if type(rows) is not list or len(rows) != spec['particles']: raise ValueError('incomplete population')
        attempts += _integer(population['attempts'], 'population attempts', len(rows), 2**53)
        for row in rows: _particle(row, spec, population['tolerance'], pending=False)
        if not math.isclose(math.fsum(row['weight'] for row in rows), 1.0, rel_tol=1e-12, abs_tol=1e-12): raise ValueError('weights must sum to one')
        previous = populations[index-1]['particles'] if index else None
        sigmas = _kernel(previous, spec['parameters']) if previous else None
        raw = [dict(row, log_weight=_log_weight(row['parameters'], previous, sigmas) if previous else 0.0) for row in rows]
        expected = _normalize(raw)
        if any(not math.isclose(a['weight'], b['weight'], rel_tol=1e-10, abs_tol=1e-12) for a, b in zip(rows, expected)):
            raise ValueError('particle weights are inconsistent with proposal density')
    pending = data['pending']
    if type(pending) is not list or len(pending) >= spec['particles'] or (len(populations) == len(spec['tolerances']) and pending): raise ValueError('invalid pending particles')
    pa = _integer(data['pending_attempts'], 'pending attempts', len(pending), 2**53)
    if len(populations) == len(spec['tolerances']) and pa: raise ValueError('finished checkpoint has pending attempts')
    attempts += pa
    for row in pending: _particle(row, spec, spec['tolerances'][len(populations)], pending=True)
    if pending:
        previous = populations[-1]['particles'] if populations else None
        sigmas = _kernel(previous, spec['parameters']) if previous else None
        for row in pending:
            expected = _log_weight(row['parameters'], previous, sigmas) if previous else 0.0
            if not math.isclose(row['log_weight'], expected, rel_tol=1e-10, abs_tol=1e-12):
                raise ValueError('pending weight is inconsistent with proposal density')
    if type(data['attempts']) is not int or data['attempts'] != attempts: raise ValueError('attempt count mismatch')
    sims = _integer(data['simulations'], 'simulations', 0, attempts*spec['replicates'])
    accepted = len(pending) + sum(len(p['particles']) for p in populations)
    if sims % spec['replicates'] or sims < accepted*spec['replicates']: raise ValueError('invalid simulation count')
    return copy.deepcopy(data)


def advance(record, simulator, max_proposals):
    """Advance a checkpoint by at most max_proposals, possibly mid-population.

    simulator(parameter_dict, u64_seed) must return the specified summaries.
    A proposal outside the prior is counted but does not invoke the simulator.
    """
    if not callable(simulator): raise ValueError('simulator must be callable')
    _integer(max_proposals, 'max_proposals', 0, MAX_PROPOSALS)
    data = inspect(record)
    runtime = {'python':platform.python_version(), 'implementation':platform.python_implementation()}
    if data['runtime'] != runtime: raise ValueError('Python runtime differs from checkpoint')
    if data['attempts'] + max_proposals > 2**53: raise ValueError('attempt limit exceeded')
    rng = _restore(data['rng_state'])
    spec = data['spec']
    cached_generation, cached_sigmas = -1, None
    for _ in range(max_proposals):
        generation = len(data['populations'])
        if generation == len(spec['tolerances']): break
        previous = data['populations'][-1]['particles'] if generation else None
        axes = spec['parameters']
        if previous and cached_generation != generation:
            cached_sigmas = _kernel(previous, axes)
            cached_generation = generation
        sigmas = cached_sigmas if previous else None
        if previous:
            parent = rng.choices(previous, weights=[p['weight'] for p in previous], k=1)[0]
            point = [rng.gauss(value, sigma) for value, sigma in zip(parent['parameters'], sigmas)]
        else:
            point = [rng.uniform(axis['lower'],axis['upper']) for axis in axes]
        data['attempts'] += 1
        data['pending_attempts'] += 1
        if any(not axis['lower'] <= value <= axis['upper'] for value, axis in zip(point,axes)):
            continue
        seeds, samples = [], []
        for _ in range(spec['replicates']):
            seed = rng.getrandbits(64)
            params = {axis['name']:value for axis,value in zip(axes,point)}
            output = simulator(params, seed)
            if type(output) is not dict or set(output) != set(spec['observed']): raise ValueError('simulator returned unexpected summaries')
            samples.append({name:_number(output[name], 'simulator summary') for name in spec['observed']})
            seeds.append(str(seed))
            data['simulations'] += 1
        averages = {name:math.fsum(sample[name] for sample in samples)/len(samples) for name in spec['observed']}
        distance = _distance(averages, spec['observed'])
        if distance <= spec['tolerances'][generation]:
            log_weight = _log_weight(point, previous, sigmas) if previous else 0.0
            data['pending'].append({'parameters':point,'summaries':averages,'distance':distance,'seeds':seeds,'log_weight':log_weight})
        if len(data['pending']) == spec['particles']:
            data['populations'].append({'tolerance':spec['tolerances'][generation], 'attempts':data['pending_attempts'],
                                        'particles':_normalize(data['pending'])})
            data['pending'] = []
            data['pending_attempts'] = 0
    data['rng_state'] = _rng_state(rng)
    return wrap(data)


def progress(record):
    """Summarize completed populations and in-progress work."""
    data = inspect(record)
    return {'completed':len(data['populations']), 'total_populations':len(data['spec']['tolerances']),
            'complete':len(data['populations']) == len(data['spec']['tolerances']),
            'pending_particles':len(data['pending']), 'pending_attempts':data['pending_attempts'],
            'attempts':data['attempts'], 'simulations':data['simulations'],
            'acceptance_rates':[len(p['particles'])/p['attempts'] for p in data['populations']]}


def _population(data, generation):
    generation = _integer(generation, 'generation', 0, len(data['populations'])-1)
    return data['populations'][generation]['particles']


def _parameter_index(data, name):
    names = [a['name'] for a in data['spec']['parameters']]
    if type(name) is not str or name not in names: raise ValueError('unknown parameter')
    return names.index(name)


def effective_sample_size(record, generation):
    """Inverse sum of squared normalized particle weights."""
    population = _population(inspect(record), generation)
    total = math.fsum(p['weight'] for p in population)
    return total*total/math.fsum(p['weight']**2 for p in population)


def posterior_quantile(record, generation, parameter, probability):
    """Weighted inverse-ECDF quantile over a completed population."""
    data = inspect(record)
    population = _population(data, generation)
    index = _parameter_index(data, parameter)
    p = _number(probability, 'probability', 0, 1)
    points = sorted((row['parameters'][index], row['weight']) for row in population if row['weight'] > 0)
    threshold = p*math.fsum(weight for _,weight in points)
    cumulative = 0.0
    for value, weight in points:
        cumulative += weight
        if cumulative >= threshold: return value
    return points[-1][0]


def posterior_summary(record, generation, parameter, confidence=.95):
    """Return weighted mean, standard deviation, equal-tail interval and ESS."""
    data = inspect(record)
    population = _population(data, generation)
    index = _parameter_index(data, parameter)
    confidence = _number(confidence, 'confidence', 0, 1)
    if confidence == 0: raise ValueError('confidence must be positive')
    total = math.fsum(row['weight'] for row in population)
    anchor = population[0]['parameters'][index]
    center = math.fsum(row['weight']*(row['parameters'][index]-anchor) for row in population)/total
    mean = anchor+center
    variance = math.fsum(row['weight']*(row['parameters'][index]-anchor-center)**2 for row in population)/total
    tail = (1-confidence)/2
    return {'mean':mean, 'stddev':math.sqrt(variance), 'lower':posterior_quantile(record,generation,parameter,tail),
            'upper':posterior_quantile(record,generation,parameter,1-tail), 'confidence':confidence,
            'effective_sample_size':effective_sample_size(record,generation)}


def particles_csv(record, generation):
    """Export accepted particles with decimal seed strings and labeled columns."""
    import json
    data = inspect(record)
    population = _population(data,generation)
    params = [a['name'] for a in data['spec']['parameters']]
    metrics = list(data['spec']['observed'])
    columns = ['generation','tolerance','weight','distance','seeds'] + ['parameter:'+n for n in params] + ['summary:'+n for n in metrics]
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    for row in population:
        line = {'generation':generation, 'tolerance':data['populations'][generation]['tolerance'],
                'weight':row['weight'], 'distance':row['distance'], 'seeds':json.dumps(row['seeds'],separators=(',',':'))}
        line.update({'parameter:'+name:value for name,value in zip(params,row['parameters'])})
        line.update({'summary:'+name:row['summaries'][name] for name in metrics})
        writer.writerow(line)
    return output.getvalue()


def posterior_resample(record, generation, count, seed):
    """Sample detached completed particles with replacement using their weights."""
    data = inspect(record)
    population = _population(data, generation)
    _integer(count, 'count', 0, 10000)
    rng = random.Random(int(_seed(seed)))
    selected = rng.choices(population, weights=[row['weight'] for row in population], k=count)
    return copy.deepcopy(selected)


def posterior_predictive(record, generation, simulator, draws, seed):
    """Draw weighted particles and simulate one new seeded replicate per draw."""
    if not callable(simulator): raise ValueError('simulator must be callable')
    _integer(draws, 'draws', 1, 10000)
    seed = _seed(seed)
    data = inspect(record)
    population = _population(data, generation)
    rng = random.Random(int(seed))
    indices = rng.choices(range(len(population)), weights=[row['weight'] for row in population], k=draws)
    axes, rows = data['spec']['parameters'], []
    for index in indices:
        params = {axis['name']:value for axis, value in zip(axes,population[index]['parameters'])}
        sim_seed = rng.getrandbits(64)
        summary = simulator(dict(params), sim_seed)
        if type(summary) is not dict or set(summary) != set(data['spec']['observed']):
            raise ValueError('simulator returned unexpected summaries')
        rows.append({'particle':index, 'parameters':params, 'seed':str(sim_seed),
                     'summaries':{name:_number(summary[name], 'simulator summary') for name in data['spec']['observed']}})
    return wrap({'kind':'abc-smc-predictive','version':1,'source_digest':record['digest'],
                 'generation':generation,'seed':seed,
                 'runtime':{'python':platform.python_version(),'implementation':platform.python_implementation()},
                 'draws':rows})


def inspect_predictive(record, source):
    """Validate predictive rows against their source population; return a copy."""
    data = verify(record)
    fields = {'kind','version','source_digest','generation','seed','runtime','draws'}
    if type(data) is not dict or set(data) != fields or data['kind'] != 'abc-smc-predictive' or type(data['version']) is not int or data['version'] != 1:
        raise ValueError('invalid predictive record')
    parent = inspect(source)
    if data['source_digest'] != source['digest']: raise ValueError('source digest mismatch')
    population = _population(parent, data['generation'])
    if type(data['seed']) is not str or _seed(data['seed']) != data['seed']: raise ValueError('invalid predictive seed')
    runtime = data['runtime']
    if type(runtime) is not dict or set(runtime) != {'python','implementation'} or any(type(v) is not str or not v for v in runtime.values()):
        raise ValueError('invalid runtime metadata')
    if type(data['draws']) is not list or not 1 <= len(data['draws']) <= 10000: raise ValueError('invalid predictive draws')
    names = [axis['name'] for axis in parent['spec']['parameters']]
    for row in data['draws']:
        if type(row) is not dict or set(row) != {'particle','parameters','seed','summaries'}: raise ValueError('invalid predictive row')
        index = _integer(row['particle'], 'particle', 0, len(population)-1)
        if type(row['parameters']) is not dict or row['parameters'] != dict(zip(names,population[index]['parameters'])):
            raise ValueError('predictive parameters differ from source')
        for axis in parent['spec']['parameters']:
            _number(row['parameters'][axis['name']], 'predictive parameter', axis['lower'], axis['upper'])
        if type(row['seed']) is not str or _seed(row['seed']) != row['seed']: raise ValueError('invalid simulation seed')
        if type(row['summaries']) is not dict or set(row['summaries']) != set(parent['spec']['observed']): raise ValueError('invalid predictive summaries')
        for value in row['summaries'].values(): _number(value,'predictive summary')
    return copy.deepcopy(data)


def population_diagnostics(record, generation):
    """Report acceptance and weight concentration for a completed population."""
    data = inspect(record)
    rows = _population(data, generation)
    weights = [row['weight'] for row in rows]
    attempts = data['populations'][generation]['attempts']
    return {'particles':len(rows), 'attempts':attempts, 'acceptance_rate':len(rows)/attempts,
            'tolerance':data['populations'][generation]['tolerance'],
            'effective_sample_size':math.fsum(weights)**2/math.fsum(w*w for w in weights),
            'min_weight':min(weights), 'max_weight':max(weights)}


def posterior_covariance(record, generation):
    """Population-weighted covariance matrix, with parameter names in axis order."""
    data = inspect(record)
    population = _population(data, generation)
    names = [axis['name'] for axis in data['spec']['parameters']]
    total = math.fsum(row['weight'] for row in population)
    # Center on a recorded value before taking means, retaining small offsets.
    offsets = [[row['parameters'][j]-population[0]['parameters'][j] for row in population] for j in range(len(names))]
    centers = [math.fsum(row['weight']*value for row,value in zip(population, column))/total for column in offsets]
    matrix = [[0.0]*len(names) for _ in names]
    for i in range(len(names)):
        for j in range(i,len(names)):
            value = math.fsum(row['weight']*(x-centers[i])*(y-centers[j]) for row,x,y in zip(population,offsets[i],offsets[j]))/total
            matrix[i][j] = matrix[j][i] = value
    return {'parameters':names,'matrix':matrix}


def posterior_correlation(record, generation):
    """Weighted correlation matrix; zero-variance entries are None."""
    covariance = posterior_covariance(record,generation)
    matrix = covariance['matrix']
    result = []
    for i in range(len(matrix)):
        row = []
        for j in range(len(matrix)):
            denominator = math.sqrt(matrix[i][i])*math.sqrt(matrix[j][j])
            row.append(max(-1.0,min(1.0,matrix[i][j]/denominator)) if denominator else None)
        result.append(row)
    return {'parameters':covariance['parameters'],'matrix':result}


def posterior_histogram(record, generation, parameter, bins):
    """Weighted fixed-width histogram over the specified prior bounds."""
    data = inspect(record)
    population = _population(data,generation)
    index = _parameter_index(data,parameter)
    bins = _integer(bins,'bins',1,1000)
    low, high = data['spec']['parameters'][index]['lower'],data['spec']['parameters'][index]['upper']
    counts = [0]*bins
    weights = [[] for _ in range(bins)]
    for row in population:
        index_bin = min(bins-1, int((row['parameters'][index]-low)/(high-low)*bins))
        counts[index_bin] += 1
        weights[index_bin].append(row['weight'])
    edges = [low+(high-low)*i/bins for i in range(bins)] + [high]
    if any(a >= b for a,b in zip(edges,edges[1:])): raise ValueError('bin edges exceed floating-point resolution')
    total = math.fsum(row['weight'] for row in population)
    return {'edges':edges,'counts':counts,'weights':[math.fsum(w)/total for w in weights]}


def posterior_kde(record, generation, parameter, points, bandwidth):
    """Evaluate a weighted Gaussian KDE with explicit bandwidth and no boundary correction."""
    data = inspect(record)
    population = _population(data,generation)
    index = _parameter_index(data,parameter)
    if type(points) is not list or not 1 <= len(points) <= 5000 or len(points)*len(population) > 1_000_000:
        raise ValueError('invalid KDE evaluation points or work budget')
    bandwidth = _number(bandwidth,'bandwidth',1e-12,1e9)
    points = [_number(x,'point') for x in points]
    normalizer = bandwidth*math.sqrt(2*math.pi)*math.fsum(row['weight'] for row in population)
    densities = [math.fsum(row['weight']*math.exp(-.5*((x-row['parameters'][index])/bandwidth)**2) for row in population)/normalizer for x in points]
    return {'points':points,'density':densities,'bandwidth':bandwidth}


def posterior_probability(record, generation, parameter, lower, upper):
    """Return weighted probability of an inclusive parameter interval."""
    data = inspect(record)
    population = _population(data,generation)
    index = _parameter_index(data,parameter)
    lower, upper = _number(lower,'lower'), _number(upper,'upper')
    if lower > upper: raise ValueError('lower must not exceed upper')
    total = math.fsum(row['weight'] for row in population)
    return min(1.0, math.fsum(row['weight'] for row in population if lower <= row['parameters'][index] <= upper)/total)


def posterior_expectation(record, generation, function):
    """Weighted expectation of a trusted scalar function of parameter dictionaries."""
    if not callable(function): raise ValueError('function must be callable')
    data = inspect(record)
    population = _population(data,generation)
    names = [axis['name'] for axis in data['spec']['parameters']]
    total = math.fsum(row['weight'] for row in population)
    return math.fsum(row['weight']*_number(function(dict(zip(names,row['parameters']))),'function result') for row in population)/total


def posterior_predictive_summary(record, source, metric, confidence=.95):
    """Summarize generated draws with unweighted empirical equal-tail quantiles."""
    data = inspect_predictive(record, source)
    parent = inspect(source)
    if type(metric) is not str or metric not in parent['spec']['observed']: raise ValueError('unknown summary metric')
    confidence = _number(confidence,'confidence',0,1)
    if confidence == 0: raise ValueError('confidence must be positive')
    values = sorted(row['summaries'][metric] for row in data['draws'])
    anchor = values[0]
    offset = math.fsum(value-anchor for value in values)/len(values)
    mean = anchor+offset
    variance = math.fsum((value-anchor-offset)**2 for value in values)/len(values)
    def quantile(p): return values[max(0, min(len(values)-1, math.ceil(p*len(values))-1))]
    tail = (1-confidence)/2
    return {'count':len(values), 'mean':mean, 'stddev':math.sqrt(variance),
            'lower':quantile(tail), 'upper':quantile(1-tail), 'confidence':confidence,
            'observed':parent['spec']['observed'][metric]['target']}


def posterior_predictive_csv(record, source):
    """Export verified posterior predictive draws as CSV text."""
    data = inspect_predictive(record,source)
    parent = inspect(source)
    names = [axis['name'] for axis in parent['spec']['parameters']]
    metrics = list(parent['spec']['observed'])
    columns = ['particle','seed'] + ['parameter:'+n for n in names] + ['summary:'+n for n in metrics]
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output,fieldnames=columns,lineterminator='\n')
    writer.writeheader()
    for row in data['draws']:
        line = {'particle':row['particle'],'seed':row['seed']}
        line.update({'parameter:'+name:row['parameters'][name] for name in names})
        line.update({'summary:'+name:row['summaries'][name] for name in metrics})
        writer.writerow(line)
    return output.getvalue()
