"""Input checks with identical rules in several experiment tools."""
import math
import re

_U64 = 2**64 - 1


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'invalid {label}')
    return value


def bounded_number(value, low, high, label):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {label}')
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f'invalid {label}') from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f'invalid {label}')
    return number


def canonical_seed(value):
    if type(value) is int:
        return str(integer(value, 0, _U64, 'seed'))
    if not isinstance(value, str) or not re.fullmatch(r'0|[1-9][0-9]{0,19}', value):
        raise ValueError('invalid seed')
    return str(integer(int(value), 0, _U64, 'seed'))
