"""Reevaluate a calibration bundle on independent seeds and retain results.

The result embeds the checked training bundle, holdout outcomes and holdout
scores. Verification checks both digests and replays the holdout simulations.
A holdout over simulation seeds is not independent empirical validation.
"""
import json
import sys
from .record_version import is_version_one
from .bundle import inspect
from .calibration_score import score
from .digest import canonical, load_json, wrap, verify
from .holdout import evaluate_holdout


def create(training_bundle, seeds):
    training = inspect(training_bundle)
    result = evaluate_holdout(training['ranking'], training['evaluation'], seeds)
    scored = score(result, training['observed_share'])
    return wrap({'format_version':1, 'kind':'holdout-bundle', 'training_bundle':training_bundle,
                 'holdout':result, 'scores':scored['scores']})


def check(envelope):
    payload = verify(envelope)
    if not isinstance(payload, dict) or not is_version_one(payload.get('format_version')) or payload.get('kind') != 'holdout-bundle':
        raise ValueError('unsupported holdout bundle')
    expected = create(payload['training_bundle'], payload['holdout']['seeds'])['payload']
    if canonical(payload) != canonical(expected):
        raise ValueError('holdout replay or score mismatch')
    return payload


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('create','check'):
        raise SystemExit('usage: python -m tools.experiment.holdout_bundle create|check')
    data = load_json(sys.stdin)
    result = create(data['training_bundle'],data['seeds']) if sys.argv[1] == 'create' else check(data)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
