# Two-strategy replicator dynamics

`tools.experiment.replicator_two_strategy` analyzes continuous-time dynamics for two strategies in a well-mixed, infinite-population approximation. It is a repository experiment tool, not part of the published wheel. Rows are focal strategies A and B; columns are opponent strategies A and B. The input is a 2×2 focal-payoff matrix, and `x` is the frequency of A in `[0, 1]`.

```python
from tools.experiment import replicator_two_strategy as replicator

game = [[0, 3], [1, 2]]
print(replicator.equilibrium_stability(game))
print(replicator.ess(game))
series = replicator.trajectory(game, initial=0.2, step=0.01, steps=300)
print(series[-1])
print(replicator.trajectory_csv(series))
```

The implementation provides 25 operations:

1. `payoff_a` — expected payoff of A.
2. `payoff_b` — expected payoff of B.
3. `average_payoff` — population mean payoff.
4. `payoff_difference` — A payoff minus B payoff.
5. `gradient` — mutation-free replicator derivative.
6. `gradient_derivative` — derivative of that gradient with respect to frequency.
7. `mutation_flow` — independent bidirectional strategy-switching flow.
8. `selection_mutation_gradient` — selection plus switching flow.
9. `interior_equilibrium` — the unique interior equilibrium, when one exists.
10. `equilibria` — boundary and interior equilibria, or a neutral continuum.
11. `equilibrium_stability` — stability on the closed interval.
12. `phase_line` — direction of motion between equilibria.
13. `basin` — limiting equilibrium from a supplied initial frequency.
14. `invasion_advantages` — rare A into all-B and rare B into all-A payoff advantages.
15. `invasion_directions` — advantage, disadvantage or neutral classifications.
16. `ess` — evolutionarily stable pure strategies and an interior stable mix.
17. `potential` — an antiderivative of payoff difference, normalized at zero.
18. `potential_rate` — rate of that potential along mutation-free dynamics.
19. `euler_step` — one explicit Euler update.
20. `rk4_step` — one classical fourth-order Runge–Kutta update.
21. `trajectory` — sampled Euler or RK4 trajectory.
22. `constant_difference_solution` — logistic closed form for constant payoff difference.
23. `constant_difference_hitting_time` — finite time to an interior target in that special case.
24. `trajectory_summary` — initial, final, range, net change and total variation.
25. `trajectory_csv` — validated numeric CSV export.

The mutation-free equation is `dx/dt = x * (1 - x) * (payoff_A - payoff_B)`. `mutation_flow` adds `b_to_a * (1 - x) - a_to_b * x`, with rates per unit time. This is independent switching added to selection; it is not a fitness-weighted replicator–mutator reproduction model. Equilibrium, stability, invasion, basin, ESS and potential analysis refer to the **mutation-free** equation. The potential is an antiderivative of payoff difference; its derivative along that equation is nonnegative, including for non-potential matrices, because this is a one-dimensional system.

Stability is classified relative to the closed interval. When a boundary derivative vanishes, the first nonzero interior-side term determines stability. Neutral payoff differences make every frequency stationary; `interior_equilibrium` returns `None` in that continuum case, and `equilibria` flags it explicitly. Equality and zero checks use exact floating-point comparisons, not a tolerance; near-degenerate matrices should be interpreted accordingly. `ess` uses the standard two-strategy symmetric-game conditions and does not infer finite-population fixation.

Euler and RK4 use fixed time steps and check that every evaluated intermediate frequency remains in `[0, 1]`. They raise an error rather than silently clipping an invalid step; reduce the step size when needed. No adaptive error control is provided. The logistic closed form applies only when payoff difference is constant and mutation is absent; finite-precision arithmetic can round an interior value to a boundary for extreme times. The hitting-time function returns `None` when an interior target is not reached forward in finite time.

Payoff magnitude is limited to 1e6, mutation rates to 1e6, step size to `1e-12`–`1000`, and a trajectory to 10,000 steps. CSV input is validated before export. Results are deterministic numerical calculations subject to floating-point and solver error; they are not stochastic ABM trajectories, empirical calibration, or a guarantee of agreement with a finite population.
