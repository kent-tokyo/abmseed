"""Bundle an evaluation and its derived calibration scores and ranking.

The bundle contains the full JSON evaluation and a digest of its contents.
Creation and inspection recompute derived scores and ranks. The digest detects
accidental modification but does not authenticate a publisher.
"""
import json
import sys
from .record_version import is_version_one
from . import calibration_score, digest, rank_calibration


def create(evaluation, observed_share, limit):
    scored = calibration_score.score(evaluation, observed_share)
    ranking = rank_calibration.rank(scored, limit)
    payload = {'format_version':1, 'kind':'calibration-bundle', 'evaluation':evaluation,
               'observed_share':observed_share, 'limit':limit,
               'scores':scored['scores'], 'ranking':ranking}
    return digest.wrap(payload)


def inspect(envelope):
    payload = digest.verify(envelope)
    if not isinstance(payload, dict) or not is_version_one(payload.get('format_version')) or payload.get('kind') != 'calibration-bundle':
        raise ValueError('unsupported calibration bundle')
    expected = create(payload['evaluation'], payload['observed_share'], payload['limit'])['payload']
    if digest.canonical(payload) != digest.canonical(expected):
        raise ValueError('bundle derived data differs from evaluation')
    return payload


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('create','inspect'):
        raise SystemExit('usage: python -m tools.experiment.bundle create|inspect')
    data = digest.load_json(sys.stdin)
    result = create(data['evaluation'], data['observed_share'], data['limit']) if sys.argv[1] == 'create' else inspect(data)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
