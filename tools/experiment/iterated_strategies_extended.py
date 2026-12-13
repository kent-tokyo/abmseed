"""Additional deterministic policies over realized binary action histories.

False is cooperation and True is defection. These reference policies replay
state from history and are intended for short experiments.
"""
POLICIES = ('cooperator_hunter', 'defector_hunter', 'double_resurrection', 'easy_go',
            'handshake', 'hard_prober', 'level_punisher', 'prober', 'prober2',
            'prober3', 'resurrection', 'short_memory', 'slow_tit_for_two_tats',
            'thue_morse', 'tricky_cooperator', 'tricky_defector', 'fortress3',
            'fortress4', 'grumpy', 'soft_grudger')


def decide(policy, own, opponent):
    if policy not in POLICIES:
        raise ValueError('unknown policy')
    if not isinstance(own, (list, tuple)) or not isinstance(opponent, (list, tuple)) or len(own) != len(opponent):
        raise ValueError('histories must be equally long sequences')
    if any(type(a) is not bool for h in (own, opponent) for a in h):
        raise ValueError('actions must be booleans')
    n = len(own)
    if policy == 'cooperator_hunter':
        return n >= 4 and not any(opponent)
    if policy == 'defector_hunter':
        return n >= 4 and all(opponent)
    if policy == 'double_resurrection':
        if n >= 5 and not any(own[-5:]): return True
        if n >= 5 and all(own[-5:]): return False
        return opponent[-1] if n else False
    if policy == 'easy_go':
        return not any(opponent)
    if policy == 'handshake':
        return (False, True)[n] if n < 2 else tuple(opponent[:2]) != (False, True)
    if policy in ('hard_prober', 'prober', 'prober2', 'prober3'):
        prefix = (True, True, False, False) if policy == 'hard_prober' else ((True, False) if policy == 'prober3' else (True, False, False))
        if n < len(prefix): return prefix[n]
        if policy == 'prober2' and tuple(opponent[1:3]) == (True, False): return False
        if policy == 'prober3' and not opponent[1]: return True
        if policy in ('hard_prober', 'prober') and not any(opponent[1:3]): return True
        return opponent[-1]
    if policy == 'level_punisher':
        return n >= 10 and 5 * sum(opponent) > n
    if policy == 'resurrection':
        return bool(n and ((n >= 5 and all(own[-5:])) or opponent[-1]))
    if policy == 'short_memory':
        if n <= 10: return False
        count = sum(opponent[-10:])
        return False if count <= 3 else True if count >= 7 else opponent[-1]
    if policy == 'slow_tit_for_two_tats':
        return False if n < 2 else opponent[-1] if opponent[-1] == opponent[-2] else own[-1]
    if policy == 'thue_morse':
        return not bool(n.bit_count() % 2)
    if policy == 'tricky_cooperator':
        return n >= 3 and not any(opponent[-10:])
    if policy == 'tricky_defector':
        return not (False in opponent and tuple(opponent[-3:]) == (True, True, True))
    if policy in ('fortress3', 'fortress4'):
        limit = 2 if policy == 'fortress3' else 3
        state, result = 0, True
        for move in opponent:
            if state < limit:
                state = state + 1 if move else 0
                result = state < limit
            else:
                state = 0 if move else limit
                result = move
        return result
    if policy == 'grumpy':
        grumpy = False
        score = 0
        for action in opponent:
            score += 1 if action else -1
            if not grumpy and score > 10: grumpy = True
            elif grumpy and score < -10: grumpy = False
        return grumpy
    # Soft Grudger punishes for four rounds, then cooperates for two rounds.
    phase = 0
    result = False
    for action in opponent:
        if phase:
            result = phase < 4
            phase = (phase + 1) % 6
        elif action:
            result = True
            phase = 1
        else:
            result = False
    return result
