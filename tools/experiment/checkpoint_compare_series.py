"""Sample two checkpoint trajectories at the same relative intervals.

States must start at the same tick with compatible dimensions, seed and agent
attributes. The last partial interval is included. Outputs contain both
statistics, position differences and resumable checkpoints.
"""
import json
import sys
from .checkpoint_compare import compare
from .digest import load_json
from .schelling_checkpoint import advance


def sample(left,right,steps,interval):
    if any(isinstance(v,bool) or not isinstance(v,int) for v in (steps,interval)):
        raise ValueError('steps and interval must be integers')
    if not 0 <= steps <= 2**32-1 or not 1 <= interval <= 2**32-1:
        raise ValueError('steps or interval out of range')
    initial=compare(left,right)
    if int(initial['tick']) + steps > 2**64-1:
        raise ValueError('tick would overflow')
    remaining=steps
    while remaining:
        part=min(interval,remaining)
        a,b=advance(left,part),advance(right,part)
        left,right=a['checkpoint'],b['checkpoint']
        yield {'baseline':a,'treatment':b,'comparison':compare(left,right)}
        remaining-=part


def main():
    data=load_json(sys.stdin)
    for row in sample(data['baseline'],data['treatment'],data['steps'],data['interval']):
        print(json.dumps(row,allow_nan=False))


if __name__ == '__main__': main()
