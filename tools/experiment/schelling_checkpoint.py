"""Create and restore digest-protected Schelling checkpoints.

These records retain the engine checkpoint, including stable agent IDs and tick.
The digest detects changes but is not a signature or proof of binary identity.
"""
import abmseed
from .checkpoint_steps import check_tick_advance
from .digest import wrap, verify


def capture(model):
    return wrap({'format_version':1, 'kind':'schelling-checkpoint', 'checkpoint':model.checkpoint()})


def restore(envelope):
    payload = verify(envelope)
    if not isinstance(payload, dict) or set(payload) != {'format_version','kind','checkpoint'}:
        raise ValueError('invalid checkpoint envelope')
    if type(payload['format_version']) is not int or payload['format_version'] != 1 or payload['kind'] != 'schelling-checkpoint':
        raise ValueError('unsupported checkpoint envelope')
    checkpoint = payload['checkpoint']
    fields = {'format_version','engine_version','width','height','cells','positions','seed','tick','threshold','moves'}
    if not isinstance(checkpoint, dict) or set(checkpoint) != fields:
        raise ValueError('invalid checkpoint fields')
    for field in ('seed', 'tick'):
        value = checkpoint[field]
        if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
            raise ValueError(f'{field} must be canonical u64 text')
        number = int(value)
        if not 0 <= number < 2**64 or str(number) != value:
            raise ValueError(f'{field} must be canonical u64 text')
    return abmseed.Schelling.from_checkpoint(checkpoint)


def create(width, height, density, threshold, seed):
    return capture(abmseed.Schelling(width, height, density, threshold, seed))


def advance(envelope, steps):
    """Restore, advance, and return a fresh envelope and final statistics."""
    if isinstance(steps, bool) or not isinstance(steps, int) or not 0 <= steps <= 2**32-1:
        raise ValueError('steps must fit in u32')
    model = restore(envelope)
    tick = int(model.checkpoint()['tick'])
    check_tick_advance(tick, steps)
    statistics = model.step(steps)
    return {'checkpoint':capture(model), 'statistics':statistics}
