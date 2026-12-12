"""Yield sampled observations from a checked checkpoint without changing it.

Every interval is sampled, with an additional partial final interval. A zero
step request yields no rows. Each row includes a checkpoint for later resumption.
"""
import json
import sys
from .digest import load_json
from .schelling_checkpoint import advance, restore


def sample(state, steps, interval):
    if any(isinstance(v,bool) or not isinstance(v,int) for v in (steps,interval)):
        raise ValueError('steps and interval must be integers')
    if not 0 <= steps <= 2**32-1 or not 1 <= interval <= 2**32-1:
        raise ValueError('steps or interval out of range')
    model=restore(state)
    if int(model.checkpoint()['tick'])+steps > 2**64-1:
        raise ValueError('tick would overflow')
    remaining=steps
    while remaining:
        part=min(interval,remaining)
        result=advance(state,part)
        state=result['checkpoint']
        yield result
        remaining-=part


def main():
    data=load_json(sys.stdin)
    for item in sample(data['checkpoint'],data['steps'],data['interval']):
        print(json.dumps(item,allow_nan=False))


if __name__ == '__main__': main()
