# Two-player normal-form analysis

`Game(row, column)` accepts finite numeric matrices with the same nonzero shape. Rows are player 0 actions and columns are player 1 actions. Payoffs are converted to floating point. Up to 10,000 outcomes are accepted. Comparisons use exact floating-point ordering, so near-ties are sensitive to rounding.

```python
from tools.experiment.normal_form import Game

game = Game([[3, 0], [5, 1]], [[3, 5], [0, 1]])
assert game.nash() == [(1, 1)]
assert game.regret(0, 0) == (2, 2)
assert game.expected_payoff([0.5, 0.5], [0.5, 0.5]) == (2.25, 2.25)
```

The 20 operations cover outcome enumeration, payoff lookup, best responses, pure Nash equilibria, social welfare, welfare maximizers, Pareto frontier, individual regret, maximum regret, epsilon Nash equilibria, action payoff vectors, dominators, dominated actions, maximin, minimax, zero-sum and constant-sum checks, symmetry, coordination outcomes, expected payoff and player transpose. Dominance is limited to pure alternatives. Equilibrium search covers pure profiles; mixed profiles can be evaluated, but mixed equilibria are not computed. Pareto comparisons are quadratic in outcome count.

Run `python -m unittest discover -s tests/experiment -p test_normal_form.py` from the repository root.
