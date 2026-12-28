# Built-in models

abmseed ships these agent-based models. Each runs the same Rust code from Rust (`abmseed::models`), Python (`pip install abmseed`) and WebAssembly (`npm install abmseed-wasm`), so the same seed gives the same result. Try most of them in the browser in the [Model Gallery](https://kent-tokyo.github.io/abmseed/gallery/).

Assumptions, update rules and the tests behind each model are in [model-specifications.md](model-specifications.md) (Japanese). The Python blocks below run in CI (`scripts/check-doc-snippets.py`).

```python
import abmseed as ab
```

## Social and spatial

### Schelling segregation (`Schelling`)

Residents move when too few neighbors share their group.

```python
model = ab.Schelling(64, 64, 80, 40, 17)
print(model.step(100))
```

### Axelrod culture (`CulturalDissemination`)

Similar neighbors interact and become more alike; distinct regions persist.

```python
model = ab.CulturalDissemination(30, 30, 3, 10, 1)
print(model.step(100))
```

### Deffuant bounded confidence (`BoundedConfidence`)

Pairs move their opinions closer only when they already are close.

```python
model = ab.BoundedConfidence(500, 20, 30, 1)
print(model.step(100))
```

### Granovetter threshold model (`ThresholdCascade`)

Each person joins once enough others have joined.

```python
model = ab.ThresholdCascade(100, 0, 50, 1)
print(model.step(20))
```

### Kirman herding (`Herding`)

Agents switch between two options spontaneously or by imitating others.

```python
model = ab.Herding(100, 50, 0.01, 0.3, 1)
print(model.step(100))
```

### SIR / SIRS epidemic (`Epidemic`)

Infection spreads on a grid; immunity can wane.

```python
model = ab.Epidemic(96, 96, 8, 0.18, 0.2, 0.02, 8)
print(model.step(50))
```

### Preferential attachment network (`PreferentialAttachment`)

New nodes link to well-connected nodes more often.

```python
model = ab.PreferentialAttachment(300, 2, 1)
print(model.step(100))
```

## Economics and game theory

### Wealth exchange (`Exchange`)

Agents with enough money give one unit to a random agent.

```python
model = ab.Exchange(1000, 1, 17)
print(model.step(100))
```

### Sugarscape with tax (`Sugarscape`)

Agents harvest sugar on a grid, with wealth tax and redistribution.

```python
model = ab.Sugarscape(50, 50, 400, 0, 100, 9)
print(model.step(50))
```

### Zero-intelligence double auction (Gode-Sunder) (`DoubleAuction`)

Random traders meet in a continuous double auction.

```python
model = ab.DoubleAuction(50, 50, 200, True, 1)
print(model.step(1000))
```

### Minority Game (`MinorityGame`)

Agents choose one of two sides, and the smaller side wins.

```python
model = ab.MinorityGame(101, 3, 2, 4)
print(model.step(100))
```

### Evolutionary two-strategy game (`EvolutionaryGame`)

Agents imitate better-paid strategies, with mutation.

```python
model = ab.EvolutionaryGame(2000, 1600, [-2, 2, 0, 1], 0.0, 6)
print(model.step(100))
```

### Spatial prisoner's dilemma (Nowak-May) (`SpatialDilemma`)

Cells copy the best-scoring neighbor.

```python
model = ab.SpatialDilemma(50, 50, 90, 180, 1)
print(model.step(50))
```

## Movement and space

### Boids flocking (`Flock`)

Agents follow cohesion, alignment and separation rules.

```python
model = ab.Flock(10.0, 10.0, 3.0, 1.0, 2.0, 0.1, [(1, 1, 1, 0), (2, 2, 0, 1)])
print(model.step(10))
```

### Ant foraging with pheromone (`AntForaging`)

Ants carry food home and leave trails that others follow.

```python
model = ab.AntForaging(80, 80, 200, 0.02, 0.1, 3)
print(model.step(100))
```

### Nagel-Schreckenberg traffic (`Traffic`)

Cars on a ring road form spontaneous jams.

```python
model = ab.Traffic(240, 48, 5, 25, 5)
print(model.step(100))
```

### Langton's ant (`LangtonsAnt`)

One or more ants with turn rules such as `RL` on a periodic grid.

```python
model = ab.LangtonsAnt(64, 64)
print(model.step(1000))
```

### Langton's ant on the unbounded plane (`UnboundedAnt`)

The same rules without grid edges.

```python
model = ab.UnboundedAnt()
print(model.step(1000))
```

## Physics, probability and automata

### Two-state cellular automata (`CellularAutomaton`)

Conway's Game of Life and other `B/S` rules.

```python
model = ab.CellularAutomaton.random(64, 64, 30, 9)
print(model.step(50))
```

### Voter model (`Voter`)

Each cell copies the opinion of a random neighbor.

```python
model = ab.Voter(32, 32, 50, 1)
print(model.step(50))
```

### Ising model (`Ising`)

Spins on a grid at a given temperature and external field.

```python
model = ab.Ising(32, 32, 2.27, 0.0, 1)
print(model.step(50))
```

### Simple random walk (`RandomWalk`)

Many independent walkers in one or more dimensions.

```python
model = ab.RandomWalk(1000, 2, 1)
print(model.step(100))
```

### Site percolation (`Percolation`)

Sites open one at a time until a cluster spans the grid.

```python
model = ab.Percolation(32, 32, 1)
print(model.step(600))
```

### Abelian sandpile (`Sandpile`)

Grains topple and cause avalanches of all sizes.

```python
model = ab.Sandpile(40, 40, 1)
print(model.step(500))
```

## Markets

### Posted-price market (`Market`)

Buyers arrive as discrete events and buy from limited stock.

```python
print(ab.market(100, 500, 17, 1000))  # buyers, stock, seed, events
```

### Flow of pedestrians (`Crowd`)

Circular pedestrians follow waypoints around obstacles. It is not validated for real evacuation estimates. See the [README](../README.md#crowd-model-with-obstacles).

### Housing market (`abmseed.housing`)

A sample model with regions, households, investors, credit and developers, built on a general market engine. Its defaults are illustrative and not fitted to real data. See [housing-model.md](housing-model.md) (Japanese).

## Your own model

Write a Python class with `step` and `metrics` and run it with `abmseed.experiment`, or implement the `Model` trait in Rust. See [python-bulk.md](python-bulk.md), the [tutorials](../examples/tutorials/README.md) and the [external Rust model example](../examples/external_model/Cargo.toml).
