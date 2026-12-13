"""Continuous-time, two-strategy replicator dynamics for symmetric games.

Frequencies describe a well-mixed infinite-population approximation, not the
finite stochastic Moran process. Mutation, when supplied, is independent
bidirectional flow added to selection, not fitness-weighted reproduction.
"""
import csv
import io
import math

_MAX_PAYOFF = 1e6
_MAX_STEPS = 10_000


def _number(value, low, high, label):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {label}')
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f'invalid {label}') from None
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f'invalid {label}')
    return result


def _matrix(matrix):
    if not isinstance(matrix, (list, tuple)) or len(matrix) != 2 or any(not isinstance(row, (list, tuple)) or len(row) != 2 for row in matrix):
        raise ValueError('matrix must be 2x2')
    return [[_number(v, -_MAX_PAYOFF, _MAX_PAYOFF, 'payoff') for v in row] for row in matrix]


def _frequency(value):
    return _number(value, 0, 1, 'frequency')


def _coefficients(matrix):
    (a, b), (c, d) = _matrix(matrix)
    return b - d, (a - b) - (c - d)


def payoff_a(matrix, frequency):
    (a, b), _ = _matrix(matrix)
    x = _frequency(frequency)
    return math.fsum((a * x, b * (1 - x)))


def payoff_b(matrix, frequency):
    _, (c, d) = _matrix(matrix)
    x = _frequency(frequency)
    return math.fsum((c * x, d * (1 - x)))


def average_payoff(matrix, frequency):
    x = _frequency(frequency)
    return math.fsum((x * payoff_a(matrix, x), (1 - x) * payoff_b(matrix, x)))


def payoff_difference(matrix, frequency):
    x = _frequency(frequency)
    intercept, slope = _coefficients(matrix)
    return math.fsum((intercept, slope * x))


def gradient(matrix, frequency):
    x = _frequency(frequency)
    return x * (1 - x) * payoff_difference(matrix, x)


def gradient_derivative(matrix, frequency):
    x = _frequency(frequency)
    _, slope = _coefficients(matrix)
    return (1 - 2 * x) * payoff_difference(matrix, x) + x * (1 - x) * slope


def mutation_flow(frequency, a_to_b, b_to_a):
    x = _frequency(frequency)
    ab = _number(a_to_b, 0, 1e6, 'A to B rate')
    ba = _number(b_to_a, 0, 1e6, 'B to A rate')
    return ba * (1 - x) - ab * x


def selection_mutation_gradient(matrix, frequency, *, a_to_b=0, b_to_a=0):
    return math.fsum((gradient(matrix, frequency), mutation_flow(frequency, a_to_b, b_to_a)))


def interior_equilibrium(matrix):
    intercept, slope = _coefficients(matrix)
    if slope == 0:
        return None
    x = -intercept / slope
    return x if 0 < x < 1 else None


def equilibria(matrix):
    intercept, slope = _coefficients(matrix)
    interior = interior_equilibrium(matrix)
    return {'continuum': intercept == 0 and slope == 0,
            'points': [0.0] + ([interior] if interior is not None else []) + [1.0]}


def equilibrium_stability(matrix):
    """Classify mutation-free equilibria on the closed frequency interval."""
    intercept, slope = _coefficients(matrix)
    eq = equilibria(matrix)
    if eq['continuum']:
        return {'continuum': True, 'points': [{'frequency': 0.0, 'stability': 'neutral'}, {'frequency': 1.0, 'stability': 'neutral'}]}
    # When the linear derivative vanishes at an endpoint, use the first
    # nonzero term on the interior side, not just the zero derivative.
    low = 'stable' if intercept < 0 or (intercept == 0 and slope < 0) else 'unstable'
    high_value = intercept + slope
    high = 'stable' if high_value > 0 or (high_value == 0 and slope < 0) else 'unstable'
    rows = [{'frequency': 0.0, 'stability': low}]
    root = interior_equilibrium(matrix)
    if root is not None:
        rows.append({'frequency': root, 'stability': 'stable' if slope < 0 else 'unstable'})
    rows.append({'frequency': 1.0, 'stability': high})
    return {'continuum': False, 'points': rows}


def phase_line(matrix):
    eq = equilibria(matrix)
    intervals = []
    for a, b in zip(eq['points'], eq['points'][1:]):
        value = payoff_difference(matrix, (a + b) / 2)
        intervals.append({'lower': a, 'upper': b, 'direction': 'increase' if value > 0 else 'decrease' if value < 0 else 'stationary'})
    return intervals


def basin(matrix, frequency):
    """Limit equilibrium for mutation-free deterministic 1D dynamics."""
    x = _frequency(frequency)
    eq = equilibria(matrix)
    root = interior_equilibrium(matrix)
    if eq['continuum'] or x in eq['points']:
        return x
    difference = payoff_difference(matrix, x)
    if difference > 0:
        return root if root is not None and x < root else 1.0
    if difference < 0:
        return root if root is not None and x > root else 0.0
    return x


def invasion_advantages(matrix):
    (a, b), (c, d) = _matrix(matrix)
    return {'A_into_B': b - d, 'B_into_A': c - a}


def invasion_directions(matrix):
    def label(value): return 'advantage' if value > 0 else 'disadvantage' if value < 0 else 'neutral'
    return {key: label(value) for key, value in invasion_advantages(matrix).items()}


def ess(matrix):
    """Evolutionarily stable pure strategies and any stable interior mix."""
    (a, b), (c, d) = _matrix(matrix)
    root = interior_equilibrium(matrix)
    _, slope = _coefficients(matrix)
    return {'A': a > c or (a == c and b > d),
            'B': d > b or (d == b and c > a),
            'interior': root if root is not None and slope < 0 else None}


def potential(matrix, frequency):
    """Primitive of the payoff difference, normalized to zero at x=0."""
    x = _frequency(frequency)
    intercept, slope = _coefficients(matrix)
    return intercept * x + slope * x * x / 2


def potential_rate(matrix, frequency):
    x = _frequency(frequency)
    difference = payoff_difference(matrix, x)
    return x * (1 - x) * difference * difference


def euler_step(matrix, frequency, step, *, a_to_b=0, b_to_a=0):
    x = _frequency(frequency)
    dt = _number(step, 1e-12, 1000, 'step')
    result = x + dt * selection_mutation_gradient(matrix, x, a_to_b=a_to_b, b_to_a=b_to_a)
    return _frequency(result)


def rk4_step(matrix, frequency, step, *, a_to_b=0, b_to_a=0):
    x = _frequency(frequency)
    dt = _number(step, 1e-12, 1000, 'step')
    def rhs(value):
        return selection_mutation_gradient(matrix, value, a_to_b=a_to_b, b_to_a=b_to_a)
    k1 = rhs(x)
    k2 = rhs(x + dt * k1 / 2)
    k3 = rhs(x + dt * k2 / 2)
    k4 = rhs(x + dt * k3)
    return _frequency(x + dt * (k1 + 2 * k2 + 2 * k3 + k4) / 6)


def trajectory(matrix, initial, step, steps, *, method='rk4', a_to_b=0, b_to_a=0):
    clean = _matrix(matrix)
    x = _frequency(initial)
    dt = _number(step, 1e-12, 1000, 'step')
    if type(steps) is not int or not 0 <= steps <= _MAX_STEPS:
        raise ValueError('invalid steps')
    if method not in ('euler', 'rk4'):
        raise ValueError('method must be euler or rk4')
    mutation_flow(x, a_to_b, b_to_a)
    result = []
    for i in range(steps + 1):
        result.append({'time': i * dt, 'frequency': x,
                       'gradient': selection_mutation_gradient(clean, x, a_to_b=a_to_b, b_to_a=b_to_a),
                       'mean_payoff': average_payoff(clean, x)})
        if i < steps:
            solver = euler_step if method == 'euler' else rk4_step
            x = solver(clean, x, dt, a_to_b=a_to_b, b_to_a=b_to_a)
    return result


def constant_difference_solution(matrix, initial, time):
    """Closed-form logistic solution when payoff difference is constant."""
    x = _frequency(initial)
    t = _number(time, 0, 1e6, 'time')
    difference, slope = _coefficients(matrix)
    if slope != 0:
        raise ValueError('payoff difference is not constant')
    if x == 0 or x == 1:
        return x
    z = math.log(x) - math.log1p(-x) + difference * t
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def constant_difference_hitting_time(matrix, initial, target):
    """Finite time to reach an interior target; None if not reachable."""
    x, y = _frequency(initial), _frequency(target)
    difference, slope = _coefficients(matrix)
    if slope != 0:
        raise ValueError('payoff difference is not constant')
    if x == y:
        return 0.0
    if x in (0, 1) or y in (0, 1) or difference == 0:
        return None
    time = (math.log(y) - math.log1p(-y) - math.log(x) + math.log1p(-x)) / difference
    return time if time >= 0 else None


def trajectory_summary(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= _MAX_STEPS + 1:
        raise ValueError('invalid trajectory')
    previous = -1.0
    frequencies = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'time', 'frequency', 'gradient', 'mean_payoff'}:
            raise ValueError('invalid trajectory row')
        time = _number(row['time'], 0, 1e7, 'time')
        if time <= previous:
            raise ValueError('times must increase')
        _number(row['gradient'], -2e6, 2e6, 'gradient')
        _number(row['mean_payoff'], -_MAX_PAYOFF, _MAX_PAYOFF, 'mean payoff')
        frequencies.append(_frequency(row['frequency']))
        previous = time
    return {'initial': frequencies[0], 'final': frequencies[-1], 'minimum': min(frequencies),
            'maximum': max(frequencies), 'net_change': frequencies[-1] - frequencies[0],
            'total_variation': math.fsum(abs(b - a) for a, b in zip(frequencies, frequencies[1:]))}


def trajectory_csv(rows):
    trajectory_summary(rows)
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['time', 'frequency', 'gradient', 'mean_payoff'], lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()
