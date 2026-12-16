"""Twenty deterministic repeated-game strategies over realized action histories.

False represents cooperation, True defection. `decide` is a pure function;
callers own both histories and must apply execution noise before appending.
"""

STRATEGIES = (
    'anti_tit_for_tat', 'appeaser', 'bully', 'aggravater', 'doubler',
    'fool_me_once', 'forgiver', 'forgiving_tit_for_tat', 'grudger_alternator',
    'hard_tit_for_tat', 'hard_tit_for_two_tats', 'opposite_grudger',
    'sneaky_tit_for_tat', 'spiteful_tit_for_tat', 'majority', 'hard_majority',
    'alternator', 'cycler_ccd', 'cycler_ddc', 'cycler_cccd',
)


def decide(strategy, own, opponent):
    """Return the next action given equal-length boolean action histories."""
    if strategy not in STRATEGIES:
        raise ValueError('unknown strategy')
    if not isinstance(own, (list, tuple)) or not isinstance(opponent, (list, tuple)) or len(own) != len(opponent):
        raise ValueError('histories must be equally long sequences')
    if any(type(action) is not bool for history in (own, opponent) for action in history):
        raise ValueError('actions must be booleans')
    n = len(own)
    last = opponent[-1] if n else False
    defections = sum(opponent)
    if strategy == 'anti_tit_for_tat':
        return not last if n else False
    if strategy == 'appeaser':
        return (own[-1] != last) if n else False
    if strategy == 'bully':
        return not last if n else True
    if strategy == 'aggravater':
        return n < 3 or defections > 0
    if strategy == 'doubler':
        return bool(n and last and n - defections <= 2 * defections)
    if strategy == 'fool_me_once':
        return defections > 1
    if strategy == 'forgiver':
        return 10 * defections > n
    if strategy == 'forgiving_tit_for_tat':
        return bool(n and last and 10 * defections > n)
    if strategy == 'grudger_alternator':
        return bool(defections and not own[-1])
    if strategy == 'hard_tit_for_tat':
        return any(opponent[-3:])
    if strategy == 'hard_tit_for_two_tats':
        recent = opponent[-3:]
        return any(a and b for a, b in zip(recent, recent[1:]))
    if strategy == 'opposite_grudger':
        return all(opponent)
    if strategy == 'sneaky_tit_for_tat':
        if n < 2:
            return False
        if not defections:
            return True
        return False if last and own[-2] else last
    if strategy == 'spiteful_tit_for_tat':
        return any(a and b for a, b in zip(opponent, opponent[1:])) or last
    if strategy == 'majority':
        return 2 * defections > n
    if strategy == 'hard_majority':
        return 2 * defections >= n
    if strategy == 'alternator':
        return not own[-1] if n else False
    cycles = {'cycler_ccd': (False, False, True), 'cycler_ddc': (True, True, False),
              'cycler_cccd': (False, False, False, True)}
    return cycles[strategy][n % len(cycles[strategy])]
