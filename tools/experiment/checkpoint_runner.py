"""Advance an existing checkpoint file in atomic chunks to an absolute tick."""
from .checkpoint_storage import load, save
from .schelling_checkpoint import advance, restore


def run(path, target_tick, interval):
    if any(isinstance(v,bool) or not isinstance(v,int) for v in (target_tick,interval)):
        raise ValueError('target and interval must be integers')
    if not 0 <= target_tick <= 2**64-1 or not 1 <= interval <= 2**32-1:
        raise ValueError('target or interval is out of range')
    state=load(path)
    tick=int(state['payload']['checkpoint']['tick'])
    if target_tick < tick:
        raise ValueError('target is before the checkpoint')
    stats=restore(state).step(0)
    while tick < target_tick:
        result=advance(state,min(interval,target_tick-tick))
        save(path,result['checkpoint'],overwrite=True)
        state=result['checkpoint']
        tick=int(state['payload']['checkpoint']['tick'])
        stats=result['statistics']
    return stats
