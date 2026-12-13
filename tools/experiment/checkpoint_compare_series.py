"""Sample two checkpoint trajectories at the same relative intervals.

States must start at the same tick with compatible dimensions, seed and agent
attributes. The last partial interval is included. Outputs contain both
statistics, position differences and resumable checkpoints.
"""
import json
import sys
from .checkpoint_steps import check_tick_advance, intervals, validate_sampling
from .checkpoint_compare import compare
from .digest import load_json
from .schelling_checkpoint import advance


def sample(left,right,steps,interval):
    validate_sampling(steps, interval)
    initial=compare(left,right)
    check_tick_advance(int(initial['tick']), steps)
    for part in intervals(steps, interval):
        a,b=advance(left,part),advance(right,part)
        left,right=a['checkpoint'],b['checkpoint']
        yield {'baseline':a,'treatment':b,'comparison':compare(left,right)}


def main():
    data=load_json(sys.stdin)
    for row in sample(data['baseline'],data['treatment'],data['steps'],data['interval']):
        print(json.dumps(row,allow_nan=False))


if __name__ == '__main__': main()
