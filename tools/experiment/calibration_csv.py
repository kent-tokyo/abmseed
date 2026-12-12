"""Export scored Latin hypercube candidates to CSV.

Rows retain design order, raw samples and integer model parameters. A null
score becomes an empty field. Repeated integer parameter pairs remain separate
because rounding continuous samples may map several points to the same model.
"""
import csv
import json
import sys
from .digest import load_json


FIELDS = ('index','density_sample','threshold_sample','density','threshold','mean_absolute_error','valid','total')


def write(scored, output):
    evaluation = scored['evaluation']
    points = {item['index']:item for item in evaluation['candidates']}
    if len(points) != len(evaluation['candidates']):
        raise ValueError('duplicate candidate indices')
    scores = scored['scores']
    if len(scores) != len(points) or {r['index'] for r in scores} != set(points):
        raise ValueError('scores do not match candidate indices')
    rows = []
    for item in scores:
        candidate = points[item['index']]
        if item['parameters'] != candidate['parameters']:
            raise ValueError('score parameters differ from evaluation')
        rows.append({'index':item['index'], 'density_sample':candidate['point']['density'],
                         'threshold_sample':candidate['point']['threshold'], 'density':item['parameters']['density'],
                         'threshold':item['parameters']['threshold'], 'mean_absolute_error':item['mean_absolute_error'],
                         'valid':item['valid'], 'total':item['total']})
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


def main(): write(load_json(sys.stdin), sys.stdout)


if __name__ == '__main__': main()
