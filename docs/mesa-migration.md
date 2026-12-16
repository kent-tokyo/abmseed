# Migrating from Mesa to abmseed

This guide is for people who already have a model in [Mesa](https://mesa.readthedocs.io/) 3.x and want to run it with abmseed. It covers:

1. [How Mesa concepts map to abmseed](#api-mapping)
2. [The same model written in both libraries](#the-same-model-in-both-libraries), checked step by step
3. [Writing your own agents](#writing-your-own-agents)
4. [Moving results into pandas and Polars](#pandas-and-polars)
5. [Replacing `batch_run`](#replacing-batch_run) and [behavior differences to check](#behavior-differences-to-check)

Every Python block in this file runs in CI against the current wheel, Mesa 3.5.4, pandas and Polars (`scripts/check-doc-snippets.py`). The blocks share one namespace, top to bottom. For a hands-on version, open the [Jupyter tutorials](../examples/tutorials/README.md).

## When to migrate

abmseed is a Rust engine with Python and WebAssembly bindings. It is a good fit when you need:

- **Paired experiments.** Two conditions run on the same seeds, and the difference is summarized with a bootstrap interval (`compare`, `paired_bootstrap`).
- **Reproducibility that survives refactoring.** The native random draws are keyed by `(seed, tick, agent, stream)`, so changing the order in which agents are visited does not change what each agent draws.
- **Speed for the built-in models.** `Schelling`, `Exchange`, `Market`, `Flock` and `Crowd` run natively and can be parallelized.
- **Replay and checkpoints.** Built-in models can save and resume state, and Schelling experiments can be recorded and replayed.

Mesa is still the better choice for interactive visualization (SolaraViz), its large example catalog, and fully flexible spaces. A common path is to keep the Mesa prototype as the reference, port the model, and check that both produce the same trajectories before relying on the port. The [next section](#the-same-model-in-both-libraries) shows how.

## API mapping

| Mesa 3.x | abmseed (Python) | Notes |
| --- | --- | --- |
| `mesa.Model(rng=seed)` | A class with `__init__(self, parameters, seed)` | `abmseed.experiment.run` calls `factory(parameters, seed)` for every candidate and seed. |
| `model.step()` | `step(self)` | Same role. `run` calls it once per tick. |
| `mesa.Agent` subclass | Any Python object, or rows in a list | No base class is required. Use stable integer IDs. |
| `model.agents.do("step")` | `for agent in self.agents: ...` | Iterate in a fixed order. |
| `model.agents.shuffle_do("step")` | `self.random.shuffle(order)` or `AgentRegistry.random_order(stream)` | `random_order` draws a keyed permutation from the native engine. |
| `model.random` / `model.rng` | `random.Random(seed)`, or `abmseed.random_sample(seed, tick, agent, stream, bound)` | The keyed draw does not depend on call order. |
| `DataCollector(model_reporters=...)` | `metrics(self) -> dict` | Called at every tick you ask for. |
| `DataCollector(agent_reporters=...)` | `agent_metrics=lambda model: {id: {...}}` | Passed to `experiment.run`. |
| `get_model_vars_dataframe()` | `result.to_pandas("models")` / `result.to_polars("models")` | One row per candidate, seed and tick. |
| `get_agent_vars_dataframe()` | `result.to_pandas("agents")` / `result.to_polars("agents")` | Adds an `agent_id` column. |
| `mesa.batch_run(Model, parameters, iterations=...)` | `experiment.run(factory, candidates, seeds, ticks)` | Name each candidate explicitly. Seeds are shared across candidates. |
| `OrthogonalMooreGrid((w, h), torus=True)` | `abmseed.PeriodicGrid(w, h)` | `neighbors(cell)` returns the eight Moore neighbors in a fixed order. |
| `mesa.discrete_space.Network` | `abmseed.Graph` / `abmseed.DirectedGraph` | Integer nodes, shortest paths and components. |
| `ContinuousSpace(torus=True)` | `abmseed.PeriodicSpace2D` | `wrap`, `distance`, `within_radius`. |
| Mesa examples `schelling`, `boltzmann_wealth_model` | `abmseed.Schelling`, `abmseed.Exchange` | The built-in versions use synchronous updates. See [differences](#behavior-differences-to-check). |
| `mesa.experimental.devs` event scheduling | `abmseed.EventQueue`, `abmseed.Market` | Events ordered by time, priority and insertion order. |
| — | `abmseed.compare`, `paired_bootstrap`, `paired_effect_size` | Paired comparisons on matching seeds. |
| — | `abmseed.agents.AgentRegistry` | Heterogeneous agents with lifecycle and decision records, snapshots and forks. |

## The same model in both libraries

The Boltzmann wealth model from the Mesa tutorial gives every agent one coin. On each step the agents act in random order, and each agent with a coin gives it to a randomly chosen agent (possibly itself).

### Mesa

```python
import mesa


def gini(wealth):
    values = sorted(wealth)
    n, total = len(values), sum(values)
    weighted = sum((n - i) * x for i, x in enumerate(values))
    return 1 + 1 / n - 2 * weighted / (n * total)


class MoneyAgent(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)
        self.wealth = 1

    def exchange(self):
        if self.wealth > 0:
            other = self.random.choice(self.model.agents)
            other.wealth += 1
            self.wealth -= 1


class MoneyModel(mesa.Model):
    def __init__(self, n=50, rng=None):
        super().__init__(rng=rng)
        MoneyAgent.create_agents(self, n)
        self.datacollector = mesa.DataCollector(
            model_reporters={"gini": lambda m: gini([a.wealth for a in m.agents])},
            agent_reporters={"wealth": "wealth"},
        )
        self.datacollector.collect(self)

    def step(self):
        self.agents.shuffle_do("exchange")
        self.datacollector.collect(self)


mesa_model = MoneyModel(50, rng=42)
for _ in range(30):
    mesa_model.step()
mesa_frame = mesa_model.datacollector.get_model_vars_dataframe()
```

### abmseed

The port keeps the state in a list indexed by agent ID and replaces the reporters with `metrics()` and an `agent_metrics` function. It uses the same Python `Random` calls in the same order as Mesa, so the two produce identical trajectories for the same seed.

```python
from random import Random

from abmseed import experiment


class Money:
    def __init__(self, parameters, seed):
        self.random = Random(seed)
        self.wealth = [1] * parameters["n"]

    def step(self):
        order = list(range(len(self.wealth)))
        self.random.shuffle(order)                         # agents.shuffle_do
        for i in order:
            if self.wealth[i] > 0:
                j = self.random.randrange(len(self.wealth))  # random.choice(agents)
                self.wealth[j] += 1
                self.wealth[i] -= 1

    def metrics(self):                                     # model_reporters
        return {"gini": gini(self.wealth)}


def wealth_by_agent(model):                                # agent_reporters
    return {i: {"wealth": w} for i, w in enumerate(model.wealth)}


result = experiment.run(Money, {"base": {"n": 50}}, seeds=[42], ticks=range(31),
                        agent_metrics=wealth_by_agent)
```

Check the port before you use it. Compare every tick, not only the last one:

```python
port_frame = result.to_pandas("models")
assert list(port_frame["gini"]) == list(mesa_frame["gini"])

mesa_wealth = mesa_model.datacollector.get_agent_vars_dataframe()["wealth"]
port_wealth = result.to_pandas("agents")["wealth"]
assert list(port_wealth) == list(mesa_wealth)
```

[`examples/research/mesa_transfer.py`](../examples/research/mesa_transfer.py) runs a similar check over ten seeds, and [tutorial 3](../examples/tutorials/03_from_mesa.ipynb) walks through it in a notebook.

### The built-in version

`abmseed.Exchange` is a native version of the same idea, designed for large populations. Its rules differ from the Mesa tutorial, so its numbers are not comparable one to one: every agent starts with 10 coins, all transfers in a step happen at once based on the balances at the start of the step, an agent never gives to itself, and only agents holding at least `minimum` coins give. The [model specification](model-specifications.md) states the update and its proven properties.

```python
import abmseed as ab

economy = ab.Exchange(population=10_000, minimum=1, seed=42)
print(economy.step(100))  # {'tick': 100, 'total': 100000, 'empty': ..., 'gini': ...}
assert economy.step(0)["total"] == 100_000
```

Use `ab.exchange_batch(population, minimum, seeds, steps)` to run many seeds in parallel.

### Schelling

Mesa's Schelling example moves unhappy agents one at a time, in random order, to a random empty cell. `abmseed.Schelling` updates synchronously: every unhappy resident picks a cell that was empty at the start of the step, and conflicts are resolved by a keyed random draw. Both models segregate, but the step-by-step numbers differ. If you need Mesa's sequential rule exactly, port it as a custom model as shown above.

```python
town = ab.Schelling(width=50, height=50, density=80, threshold=30, seed=17)
history = town.step_series(20)          # one dict per step
grid = town.snapshot_numpy()            # (height, width) array: 0 empty, 1 and 2 groups
assert grid.shape == (50, 50)
```

## Writing your own agents

There are three ways to write agents, from most flexible to fastest.

### 1. Plain Python objects

Any object with `step()` and `metrics()` works with `experiment.run`. Agents can be dataclasses held in a list. Use their list index as a stable ID.

The example below uses abmseed's keyed random draws. `ab.random_sample(seed, tick, agent, stream, bound)` returns the same value no matter how many other draws happened before it, so reordering the loop or adding an agent type later does not change existing agents' choices. Use a different `stream` number for each kind of decision.

```python
from dataclasses import dataclass

import abmseed as ab

MOVE, GIVE = 0, 1  # one random stream per decision


@dataclass
class Trader:
    uid: int
    cell: int
    wealth: int = 3


class GridMarket:
    """Traders on a torus move to a neighboring cell and pay a neighbor."""

    def __init__(self, parameters, seed):
        self.seed, self.tick = seed, 0
        self.grid = ab.PeriodicGrid(parameters["width"], parameters["height"])
        cells = [ab.random_sample(seed, 0, uid, MOVE, self.grid.area)
                 for uid in range(parameters["traders"])]
        self.traders = [Trader(uid, cell) for uid, cell in enumerate(cells)]

    def step(self):
        self.tick += 1
        # Decide from the state at the start of the step (synchronous update).
        moves = []
        for t in self.traders:
            options = self.grid.neighbors(t.cell)
            moves.append(options[ab.random_sample(self.seed, self.tick, t.uid, MOVE, len(options))])
        occupants = {}
        for t, cell in zip(self.traders, moves):
            occupants.setdefault(cell, []).append(t)
        for t, cell in zip(self.traders, moves):
            t.cell = cell
        for group in occupants.values():
            for t in group:
                if t.wealth > 0 and len(group) > 1:
                    other = group[ab.random_sample(self.seed, self.tick, t.uid, GIVE, len(group))]
                    t.wealth -= 1
                    other.wealth += 1

    def metrics(self):
        return {"gini": gini([t.wealth for t in self.traders]),
                "broke": sum(t.wealth == 0 for t in self.traders)}


runs = experiment.run(GridMarket, {"small": {"width": 10, "height": 10, "traders": 60},
                                   "large": {"width": 20, "height": 20, "traders": 60}},
                      seeds=range(5), ticks=[0, 25, 50],
                      agent_metrics=lambda m: {t.uid: {"wealth": t.wealth, "cell": t.cell}
                                               for t in m.traders})
assert len(runs.models) == 2 * 5 * 3
```

A model written this way runs at Python speed. The speed advantage of abmseed comes from the native models and from moving hot loops into Rust (option 3).

### 2. `AgentRegistry` for heterogeneous agents

`abmseed.agents.AgentRegistry` keeps agents of several kinds with stable IDs, records births, removals and decisions, and draws keyed random numbers per agent. It can fork a run with a different seed and report the first event where two runs diverge. It holds at most 1,000 agents and is meant for small models and audit trails. See the [registry reference](python-agent-registry.md).

```python
from abmseed.agents import AgentRegistry, first_divergence

registry = AgentRegistry(seed=7)
buyer, seller = registry.add_many([
    {"kind": "Buyer", "attributes": {"budget": 10}},
    {"kind": "Seller", "attributes": {"stock": 3}},
])
for uid in registry.random_order(stream=0):         # like agents.shuffle_do
    registry.record_decision(uid, "act", {"tick": registry.tick()})
registry.advance_tick()
assert registry.count_by_kind() == {"Buyer": 1, "Seller": 1}

branch = registry.fork(seed=8)
branch.record_decision(buyer, "buy", {"price": 4})
print(first_divergence(registry, branch))
```

### 3. A Rust model

For large populations, implement the `abmseed::Model` trait in Rust: `step` advances the state and `observe` returns statistics. You then get `sweep`, `compare_models` and the parallel runners for free. [`examples/external_model`](../examples/external_model/) is a standalone Cargo project that does this, and its `verify-bindings.sh` shows how to expose it to Python.

## pandas and Polars

`experiment.run` returns long-form records: one row per candidate, seed and tick, plus one row per agent if you pass `agent_metrics`. The metric names become columns.

```python
import pandas as pd
import polars as pl

models = runs.to_pandas("models")      # candidate, seed, tick, gini, broke
agents = runs.to_polars("agents")      # candidate, seed, tick, agent_id, wealth, cell

summary = models.groupby(["candidate", "tick"])["gini"].mean().unstack("candidate")
print(summary)

richest = (agents.filter(pl.col("tick") == 50)
                 .group_by("candidate")
                 .agg(pl.col("wealth").max().alias("max_wealth")))
print(richest.sort("candidate"))
```

`result.model_rows()` and `result.agent_rows()` return the same rows as plain dictionaries if you use neither library. Seeds must fit in a signed 64-bit integer for Polars to infer an integer column.

The native models return dictionaries and NumPy arrays that convert directly:

```python
steps = pd.DataFrame(ab.Schelling(64, 64, 80, 30, 1).step_series(30))
assert list(steps.columns[:3]) == ["tick", "moves", "unhappy_count"]

sweep = ab.schelling_sweep(64, 64, 80, [30, 40], [1, 2, 3], 30)
rows = [{"threshold": threshold, "seed": int(seed), **stats}
        for threshold, runs_for_threshold in sweep
        for seed, stats in runs_for_threshold]
sweep_frame = pl.DataFrame(rows)
assert sweep_frame.height == 6
```

For typed, validated result tables with CSV and JSON export, use [`abmseed.table.Table`](python-result-tables.md). It converts to and from pandas, Polars and PyArrow:

```python
from abmseed.table import Table

table = Table.from_records(runs.model_rows())
assert table.group_mean(["candidate"], "gini").row_count() == 2
assert Table.from_polars(table.to_polars()).records() == table.records()
```

## Replacing `batch_run`

`mesa.batch_run` takes the Cartesian product of parameter values and runs each combination for a number of iterations. In abmseed you name each candidate and pass the seeds explicitly, and every candidate runs on the same seeds. That pairing lets you compare candidates seed by seed instead of comparing two independent averages:

```python
final = runs.to_pandas("models").query("tick == 50").pivot(index="seed", columns="candidate", values="gini")
paired = ab.paired_bootstrap(list(final["small"]), list(final["large"]),
                             seed=1, confidence=0.95, resamples=1000)
print(paired)
```

To build candidates from a grid, use `ab.ParameterGrid` (Cartesian product) or `ab.OneAtATime` (vary one axis from a baseline). `experiment.run` runs serially in Python. For the built-in models, `schelling_sweep` and `exchange_batch` run natively in parallel.

## Behavior differences to check

Before trusting a port, check these points. Each one changes results.

- **Activation order.** `shuffle_do` reshuffles every step; `do` keeps creation order. Match whichever the Mesa model uses.
- **Synchronous or sequential updates.** In Mesa, an agent sees the changes made by agents that acted before it in the same step. The built-in abmseed models decide from the state at the start of the step. A port of a sequential model must stay sequential to reproduce it.
- **Random number streams.** Mesa uses `model.random` (Python `Random`) and `model.rng` (NumPy). To reproduce a Mesa run exactly, make the same calls in the same order on a `Random(seed)`. Switching to keyed draws gives order independence but different numbers.
- **What tick 0 means.** Mesa models often call `collect` in `__init__`, so row 0 is the initial state. `experiment.run` also records tick 0 before any step when you include 0 in `ticks`.
- **Agent IDs.** Mesa's `unique_id` starts at 1. abmseed indices and registry IDs start at 0.
- **Copies.** `experiment.run` stores deep copies of every metric, so sample sparsely (`ticks=[0, 50, 100]`) for large agent tables.
