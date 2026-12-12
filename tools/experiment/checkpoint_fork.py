"""Fork a Schelling checkpoint by changing the subsequent threshold.

The fork retains the tick, seed, grid and stable agent IDs. Last-step move
counts describe the step before the fork until another step is executed.
"""
import copy
from .digest import wrap
from .schelling_checkpoint import restore


def fork(envelope, threshold):
    if isinstance(threshold,bool) or not isinstance(threshold,int) or not 0 <= threshold <= 100:
        raise ValueError('threshold must be an integer between 0 and 100')
    restore(envelope)
    payload=copy.deepcopy(envelope['payload'])
    payload['checkpoint']['threshold']=threshold
    result=wrap(payload)
    restore(result)
    return result
