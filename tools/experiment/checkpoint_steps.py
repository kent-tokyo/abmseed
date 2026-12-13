"""Shared bounds and interval handling for checkpoint operations."""


def check_tick_advance(tick, steps):
    """Reject advancement beyond the checkpoint format's u64 tick range."""
    if tick + steps > 2**64 - 1:
        raise ValueError('tick would overflow')


def validate_sampling(steps, interval):
    """Validate the common u32 sampling arguments."""
    if any(isinstance(value, bool) or not isinstance(value, int) for value in (steps, interval)):
        raise ValueError('steps and interval must be integers')
    if not 0 <= steps <= 2**32 - 1 or not 1 <= interval <= 2**32 - 1:
        raise ValueError('steps or interval out of range')


def intervals(steps, interval):
    """Yield intervals from arguments already checked by validate_sampling."""
    remaining = steps
    while remaining:
        part = min(interval, remaining)
        yield part
        remaining -= part
