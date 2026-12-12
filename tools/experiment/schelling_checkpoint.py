"""Create and restore digest-protected Schelling checkpoints.

These records retain the engine checkpoint, including stable agent IDs and tick.
The digest detects changes but is not a signature or proof of binary identity.
"""
import abmseed
from .digest import wrap, verify


def capture(model):
    return wrap({'format_version':1, 'kind':'schelling-checkpoint', 'checkpoint':model.checkpoint()})


def restore(envelope):
    payload = verify(envelope)
    if not isinstance(payload, dict) or set(payload) != {'format_version','kind','checkpoint'}:
        raise ValueError('invalid checkpoint envelope')
    if type(payload['format_version']) is not int or payload['format_version'] != 1 or payload['kind'] != 'schelling-checkpoint':
        raise ValueError('unsupported checkpoint envelope')
    return abmseed.Schelling.from_checkpoint(payload['checkpoint'])


def create(width, height, density, threshold, seed):
    return capture(abmseed.Schelling(width, height, density, threshold, seed))
