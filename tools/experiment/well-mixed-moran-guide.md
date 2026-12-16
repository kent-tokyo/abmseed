# Well-mixed evolutionary games with a Moran process

`tools.experiment.well_mixed_moran` provides a two-strategy finite-population birth–death process for repository experiments. It uses the Python standard library and is not part of the published wheel. The population is well mixed: every pair can interact, and payoffs are averages over the other `N - 1` individuals, excluding self-interaction. The supplied 2×2 payoff matrix has the focal type in the row and the opponent in the column, with A before B. It may represent an asymmetric role matrix, but interactions use the same matrix for every focal individual.

```python
from tools.experiment import well_mixed_moran as moran

# Prisoner's dilemma: reward, sucker's payoff, temptation, punishment.
game = moran.model(50, [[3, 0], [5, 1]], intensity=0.2, mutation=0)
print(moran.payoffs(game, 10))
print(moran.transition(game, 10))
print(moran.fixation_probability(game, 10))
checkpoint = moran.create_checkpoint(game, count=10, seed=42)
first = moran.advance(checkpoint, 100)
second = moran.advance(first['checkpoint'], 100)
print(moran.trajectory_csv(second['trajectory']))
```

For each update, the model chooses a parent in proportion to `exp(intensity × mean payoff)`, flips the offspring type with the configured symmetric mutation probability, and replaces a uniformly selected individual. Parent and replaced individual can be the same. Selection intensity is nonnegative; zero yields neutral fitness. `transition` returns probabilities for A count to increase, decrease or remain unchanged. Extreme selection is evaluated with a stable logistic calculation. Mutation-free endpoints are absorbing; with positive mutation either endpoint can be left.

The workflow supports finite populations, parameterized 2×2 matrices, self-excluded mean payoffs, exponential fitness, adjustable selection, birth and replacement, symmetric offspring mutation, three transition probabilities, mutation-free analytic fixation probability, positive-mutation stationary distribution, seeded update trajectories, digest-protected checkpoints, deterministic resume, parameter forks, seed forks, independent-seed ensembles, final-count summaries, boundary counts, and CSV export. The stationary distribution is calculated by birth–death detailed balance. Fixation uses transition ratios in log space and is the probability of reaching all A before all B, not a time estimate. The stationary calculation rejects mutation so tiny that a required floating-point transition underflows to zero.

Random draws use the first 53 bits of SHA-256 over a domain label and big-endian u64 seed and tick. Thus the same checkpoint and seed resume exactly without saved interpreter RNG state. Probabilities smaller than the draw resolution are not faithfully sampled; analytic results use floating-point probabilities and need not match finite simulations in extreme regimes. A fork preserves count and tick, resets the branch origin, and can change the game, mutation and seed while keeping population size fixed. Reusing the seed gives coupled random draws, not independent experiments.

Checkpoints have a SHA-256 envelope to detect accidental corruption; a digest is not a signature and cannot prove provenance or the historical trajectory. Preserve the model source, data and environment separately. The trajectory includes both the initial and final state; when joining a resumed trajectory, discard the first row of the second part. `ensemble` requires distinct seeds, and its endpoint counts are **not fixation probabilities** when mutation is positive or the run has not reached an absorbing boundary.

Population is limited to 2–1,000, payoff magnitude to 1e6, intensity to 0–100 and mutation to 0–0.5. A single call advances at most 100,000 steps and an ensemble at most 500,000 total steps. CSV contains integer tick and count values. The model does not cover networks, time-varying population sizes, more than two strategies, or mixed interactions; its conclusions depend on the stated process and parameter choices.
