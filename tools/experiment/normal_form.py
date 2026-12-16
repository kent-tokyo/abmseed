"""Analysis of finite two-player normal-form games.

Payoffs are matrices indexed by row and column action. All comparisons are
exact floating-point comparisons; results near ties depend on input rounding.
"""
import math


class Game:
    def __init__(self, row, column):
        if not isinstance(row, (list, tuple)) or not row or not isinstance(row[0], (list, tuple)) or not row[0]:
            raise ValueError('payoffs must be nonempty matrices')
        self.rows, self.columns = len(row), len(row[0])
        if self.rows * self.columns > 10000:
            raise ValueError('game exceeds 10000 outcomes')
        def clean(matrix):
            if not isinstance(matrix, (list, tuple)) or len(matrix) != self.rows:
                raise ValueError('matrix dimensions differ')
            if any(not isinstance(r, (list, tuple)) or len(r) != self.columns for r in matrix):
                raise ValueError('matrix dimensions differ')
            if any(type(v) not in (float, int) or not math.isfinite(v) or abs(v) > 1e100 for r in matrix for v in r):
                raise ValueError('payoffs must be finite and bounded')
            return tuple(tuple(float(v) for v in r) for r in matrix)
        self.row, self.column = clean(row), clean(column)

    def _action(self, player, action):
        if player not in (0, 1) or type(player) is not int:
            raise ValueError('player must be 0 or 1')
        if type(action) is not int or not 0 <= action < (self.rows if player == 0 else self.columns):
            raise ValueError('invalid action')

    def payoff(self, row, column):
        self._action(0, row); self._action(1, column)
        return self.row[row][column], self.column[row][column]

    def outcomes(self):
        return [(i, j) for i in range(self.rows) for j in range(self.columns)]

    def best_responses(self, player, opponent):
        self._action(1-player, opponent)
        actions = range(self.rows if player == 0 else self.columns)
        payoffs = [self.row[i][opponent] if player == 0 else self.column[opponent][i] for i in actions]
        best = max(payoffs)
        return [i for i, value in enumerate(payoffs) if value == best]

    def nash(self):
        return [(i, j) for i, j in self.outcomes() if i in self.best_responses(0, j) and j in self.best_responses(1, i)]

    def welfare(self, row, column):
        return sum(self.payoff(row, column))

    def welfare_maxima(self):
        outcomes = self.outcomes()
        value = max(self.welfare(*x) for x in outcomes)
        return [x for x in outcomes if self.welfare(*x) == value]

    def pareto_frontier(self):
        outcomes = self.outcomes()
        return [x for x in outcomes if not any(all(a >= b for a, b in zip(self.payoff(*y), self.payoff(*x))) and self.payoff(*y) != self.payoff(*x) for y in outcomes)]

    def regret(self, row, column):
        a, b = self.payoff(row, column)
        return (max(self.row[i][column] for i in range(self.rows)) - a,
                max(self.column[row][j] for j in range(self.columns)) - b)

    def max_regret(self, row, column):
        return max(self.regret(row, column))

    def epsilon_nash(self, epsilon):
        if type(epsilon) not in (int, float) or not math.isfinite(epsilon) or epsilon < 0:
            raise ValueError('epsilon must be finite and nonnegative')
        return [x for x in self.outcomes() if self.max_regret(*x) <= epsilon]

    def action_payoffs(self, player, action):
        self._action(player, action)
        return [self.row[action][j] for j in range(self.columns)] if player == 0 else [self.column[i][action] for i in range(self.rows)]

    def dominated(self, player, action, *, strict=True):
        values = self.action_payoffs(player, action)
        n = self.rows if player == 0 else self.columns
        result = []
        for other in range(n):
            if other == action:
                continue
            candidate = self.action_payoffs(player, other)
            if all(a > b for a, b in zip(candidate, values)) if strict else all(a >= b for a, b in zip(candidate, values)) and any(a > b for a, b in zip(candidate, values)):
                result.append(other)
        return result

    def dominated_actions(self, player, *, strict=True):
        self._action(player, 0)
        return [i for i in range(self.rows if player == 0 else self.columns) if self.dominated(player, i, strict=strict)]

    def maximin(self, player):
        self._action(player, 0)
        values = [min(self.action_payoffs(player, i)) for i in range(self.rows if player == 0 else self.columns)]
        value = max(values)
        return value, [i for i, v in enumerate(values) if v == value]

    def minimax(self, player):
        self._action(player, 0)
        n = self.columns if player == 0 else self.rows
        values = [max(self.row[i][j] for i in range(self.rows)) if player == 0 else max(self.column[j][i] for i in range(self.columns)) for j in range(n)]
        value = min(values)
        return value, [i for i, v in enumerate(values) if v == value]

    def zero_sum(self):
        return all(a + b == 0 for a, b in (self.payoff(*x) for x in self.outcomes()))

    def constant_sum(self):
        return len({self.welfare(*x) for x in self.outcomes()}) == 1

    def symmetric(self):
        return self.rows == self.columns and all(self.row[i][j] == self.column[j][i] for i, j in self.outcomes())

    def coordination_outcomes(self):
        if self.rows != self.columns:
            raise ValueError('coordination requires equal action counts')
        return [(i, i) for i in range(self.rows)]

    def expected_payoff(self, row_prob, column_prob):
        def prob(values, count):
            if len(values) != count or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values) or not math.isclose(sum(values), 1.0, rel_tol=0, abs_tol=1e-12):
                raise ValueError('invalid probability distribution')
        prob(row_prob, self.rows); prob(column_prob, self.columns)
        return tuple(math.fsum(row_prob[i]*column_prob[j]*self.payoff(i,j)[p] for i,j in self.outcomes()) for p in (0,1))

    def transpose(self):
        return Game([[self.column[i][j] for i in range(self.rows)] for j in range(self.columns)], [[self.row[i][j] for i in range(self.rows)] for j in range(self.columns)])
