# Spatial evolutionary games on a lattice

`tools.experiment.spatial_fermi` provides a finite, two-strategy evolutionary game on a fixed rectangular lattice. It is a repository experiment tool, not part of the published Python wheel. Sites are row-major: `index = y * width + x`. A is `0`, B is `1`, and an empty site is `-1`; vacancies never move or become occupied in this model.

```python
from tools.experiment import spatial_fermi as game

cfg = game.model(3, 2, [[3, 0], [5, 1]],
                 neighborhood='von_neumann', periodic=True,
                 payoff_mode='mean', update='synchronous',
                 temperature=1, mutation=0.01)
checkpoint = game.create_checkpoint(cfg, [0, 1, -1, 1, 0, 1], seed=42)
first = game.advance(checkpoint, 20, events=True)
second = game.advance(first['checkpoint'], 20)
print(second['series'][-1])
print(game.board_csv(second['checkpoint']))
```

The configuration supports rectangular grids, two strategy types, vacancies, 2×2 payoff matrices, von Neumann and Moore neighborhoods, fixed and periodic boundaries, sum and mean payoff aggregation, synchronous and asynchronous updates, adjustable selection temperature, and symmetric mutation. Analysis includes explicit neighbors and payoffs, Fermi probabilities, strategy counts and fractions, per-strategy mean payoff, occupied and same-strategy edge counts, and optional per-site decision events. Checkpoints support deterministic resume and forks with a different model or seed; board and summary CSV exports are available. These are related capabilities of one model, not independent experiments.

Rows of the matrix are focal strategies and columns are their neighbors. Payoff is calculated against occupied neighbors only; an isolated occupied site has payoff zero. Periodic grids deduplicate wrapped neighbors and exclude the focal site itself, including when a dimension is one or two. For each occupied site, choose a uniformly sampled occupied neighbor and imitate it with probability `1 / (1 + exp(-(neighbor payoff - own payoff) / temperature))`; an isolate does not imitate. Then flip the resulting strategy with the mutation probability. Mutation applies even to isolates, but never to vacant sites.

Synchronous updates calculate all payoffs and actions from the board at the beginning of the tick and apply them together. Asynchronous updates visit each occupied site once in a seed-keyed shuffled order, recomputing payoffs after earlier updates. An event's `adopted` flag means the imitation draw succeeded, even if both strategies were equal; `mutated` records the subsequent flip. Event ticks identify the update from that tick to the next. Per-step summaries include the initial state. For a resumed series, omit its first entry when concatenating it with the preceding series.

Random draws use the first 53 SHA-256 bits of a domain-separated `(seed, tick, site, channel)` key. The asynchronous order uses another channel and breaks equal keys by site ID. These draws are reproducible independently of Python's RNG state, but probabilities below the 53-bit draw resolution are not faithfully sampled. Reusing a seed in a fork couples the streams; it does not provide independent trials. A checkpoint's SHA-256 digest detects accidental changes but is not a signature or proof of its history. Preserve experiment and model provenance separately.

Width and height are 1–100; payoffs have magnitude at most 1e6, temperature is 1e-6–1e6, and mutation is 0–1. A call is limited to 1,000 steps and 100,000 site updates; event logs are also bounded. The implementation is intended for inspectable experiments, not a benchmark of the native Rust engine. It does not model movement, birth, death, more than two strategies, or arbitrary network topology. Model conclusions depend on the stated update and interaction rules.
