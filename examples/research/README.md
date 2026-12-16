# Repeated games and custom models

Use a wheel built from this checkout. From the repository root run
`maturin build --release --locked --manifest-path crates/abmseed-py/Cargo.toml`
and install the resulting wheel in a clean environment. Open
[paired_games.ipynb](paired_games.ipynb) in that environment to compare two
strategies on the same 100 seeds.

## Moving a Mesa model

The [Mesa migration guide](../../docs/mesa-migration.md) and
[tutorial 3](../tutorials/03_from_mesa.ipynb) cover this in more depth.

Run `python -m pip install mesa==3.5.3` and
`python examples/research/mesa_transfer.py`. The example compares every
balance after each tick, including the initial state, across ten seeds.

| Mesa | abmseed.experiment |
| --- | --- |
| Model initialized with rng | Factory taking a parameter dictionary and integer seed |
| Agent objects | List of balances with stable indices |
| agents.do in creation order | Iterate over indices in step() |
| Model reporters | metrics() returns a dictionary |
| Agent reporters | agent_metrics(model) maps stable IDs to dictionaries |

The example uses Python Random on both sides. Recipients include the sender.
A recipient later in the order can spend its new balance immediately.
Shuffling activation or switching to simultaneous updates changes the model.
The Python runner calls step synchronously. It stores deep copies at requested
ticks in result.models and result.agents, so sample sparsely for large runs.
This is the factory protocol from tools.experiment.custom_model_batch.
Use the repository tool for digest-protected records and replay.
`result.to_pandas("models")` and `result.to_polars("agents")` flatten the
records into one column per metric.

## Match conventions

```python
from abmseed import games

players = ["cooperate", "tit_for_tat", "grim", "defect"]
print(games.tournament(players, 100, noise=0.01, seed=17))
```

Other strategies are random (fair independent draws), suspicious (Tit-for-Tat
starting with defection), two_tats (retaliate after two consecutive defections)
and pavlov (cooperate after matching actions, even with custom payoffs).
Grim remembers any opposing defection. Both seats act simultaneously and
observe realized moves. Noise flips each intended action independently.
Use 1 to 1,000,000 rounds for Python histories. first_difference compares
the overlapping rounds and reports zero-based seats. Pass intended=True to
inspect decisions before noise.

Use PRISONERS_DILEMMA (default), STAG_HUNT, CHICKEN, MATCHING_PENNIES or four
signed 32-bit payoff pairs in CC, CD, DC, DD order. False denotes C. A
tournament plays both orientations of each distinct pair of entries with
fresh memory and separate seeds. Ties preserve input order.

## Validation and measurement

Install Axelrod==4.14.0 separately and run
`python comparison/python/axelrod_matches.py` for deterministic action and
payoff comparisons. Run
`cargo run --release -p abmseed-games --example throughput` for seven timed
tournaments after warm-up. Each runs 56 ordered matches of 20,000 rounds
with one percent noise, excluding Python conversion and history storage.
