"""Limits, input checks and tables shared by the Morris and Sobol tools."""
import csv
import io
import math
import numbers
import re

MAX_ROWS = 32768
MAX_VALUES = 250000
NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')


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


def _problem(spec):
    return {'num_vars':len(spec['parameters']), 'names':[a['name'] for a in spec['parameters']],
            'bounds':[[a['lower'],a['upper']] for a in spec['parameters']]}


def point_dicts(design):
    return [dict(zip((a['name'] for a in design['spec']['parameters']), point)) for point in design['points']]


def design_table(design):
    names = [a['name'] for a in design['spec']['parameters']]
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['row'] + ['parameter:'+name for name in names])
    for i, point in enumerate(design['points']): writer.writerow([i]+point)
    return output.getvalue()


def evaluation_rows(data):
    design = data['design']['payload']
    names = [axis['name'] for axis in design['spec']['parameters']]
    result = []
    for index, (point, samples) in enumerate(zip(design['points'], data['outputs'])):
        for seed, metrics in zip(data['seeds'], samples):
            result.append({'row':index, 'seed':seed, 'parameters':dict(zip(names, point)), 'metrics':dict(metrics)})
    return result


def samples_table(data, rows):
    names = [a['name'] for a in data['design']['payload']['spec']['parameters']]
    columns = ['row','seed']+['parameter:'+n for n in names]+['metric:'+n for n in data['metrics']]
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator='\n')
    writer.writeheader()
    for row in rows:
        item = {'row':row['row'],'seed':row['seed']}
        item.update({'parameter:'+n:row['parameters'][n] for n in names})
        item.update({'metric:'+n:row['metrics'][n] for n in data['metrics']})
        writer.writerow(item)
    return output.getvalue()
