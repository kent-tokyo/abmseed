"""Summarize a checked calibration bundle without printing all observations."""
import json
import sys
from .bundle import inspect
from .digest import load_json


def summarize(envelope):
    p = inspect(envelope)
    e = p['evaluation']
    scores = p['scores']
    return {'format_version':1, 'digest':envelope['digest'], 'engine_version':e['engine_version'],
            'grid':[e['width'],e['height']], 'steps':e['steps'], 'seed_count':len(e['seeds']),
            'candidate_count':len(scores), 'valid_scores':sum(row['mean_absolute_error'] is not None for row in scores),
            'observed_share':p['observed_share'], 'ranked_indices':[item['index'] for item in p['ranking']['ranked']]}


def main():
    json.dump(summarize(load_json(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
