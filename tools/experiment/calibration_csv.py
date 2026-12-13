"""Export scored Latin hypercube candidates to CSV.

Rows retain design order, raw samples and integer model parameters. A null
score becomes an empty field. Repeated integer parameter pairs remain separate
because rounding continuous samples may map several points to the same model.
"""
import csv
import json
import math
import sys
from .digest import load_json
from .validation import finite_number


FIELDS = ('index','density_sample','threshold_sample','density','threshold','mean_absolute_error','valid','total')


def write(scored, output):
    evaluation = scored['evaluation']
    if any(type(item['index']) is not int or item['index'] < 0 for item in evaluation['candidates']):
        raise ValueError('candidate indices must be nonnegative integers')
    points = {item['index']:item for item in evaluation['candidates']}
    if len(points) != len(evaluation['candidates']):
        raise ValueError('duplicate candidate indices')
    scores = scored['scores']
    if any(type(item['index']) is not int or item['index'] < 0 for item in scores):
        raise ValueError('score indices must be nonnegative integers')
    if len(scores) != len(points) or {r['index'] for r in scores} != set(points):
        raise ValueError('scores do not match candidate indices')
    rows = []
    for item in scores:
        candidate = points[item['index']]
        if item['parameters'] != candidate['parameters']:
            raise ValueError('score parameters differ from evaluation')
        for name in ('density', 'threshold'):
            raw = candidate['point'][name]
            parameter = item['parameters'][name]
            if not finite_number(raw) or not 0 <= raw < 101:
                raise ValueError('invalid sampled parameter')
            if type(parameter) is not int or not 0 <= parameter <= 100 or math.floor(raw) != parameter:
                raise ValueError('model parameter does not match sample')
        valid, total = item['valid'], item['total']
        if type(valid) is not int or type(total) is not int or total <= 0 or not 0 <= valid <= total:
            raise ValueError('invalid outcome counts')
        error = item['mean_absolute_error']
        if valid == total:
            if not finite_number(error) or not 0 <= error <= 1:
                raise ValueError('invalid complete score')
        elif error is not None:
            raise ValueError('incomplete score must be null')
        rows.append({'index':item['index'], 'density_sample':candidate['point']['density'],
                         'threshold_sample':candidate['point']['threshold'], 'density':item['parameters']['density'],
                         'threshold':item['parameters']['threshold'], 'mean_absolute_error':item['mean_absolute_error'],
                         'valid':item['valid'], 'total':item['total']})
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


def main(): write(load_json(sys.stdin), sys.stdout)


if __name__ == '__main__': main()
