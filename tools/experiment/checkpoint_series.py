"""Yield sampled observations from a checked checkpoint without changing it.

Every interval is sampled, with an additional partial final interval. A zero
step request yields no rows. Each row includes a checkpoint for later resumption.
"""
import json
import sys
from .checkpoint_steps import check_tick_advance, intervals, validate_sampling
from .digest import load_json
from .schelling_checkpoint import advance, restore


def sample(state, steps, interval):
    validate_sampling(steps, interval)
    model=restore(state)
    check_tick_advance(int(model.checkpoint()['tick']), steps)
    for part in intervals(steps, interval):
        result=advance(state,part)
        state=result['checkpoint']
        yield result


def main():
    data=load_json(sys.stdin)
    for item in sample(data['checkpoint'],data['steps'],data['interval']):
        print(json.dumps(item,allow_nan=False))


if __name__ == '__main__': main()
