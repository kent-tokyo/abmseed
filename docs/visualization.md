# Plotting abmseed models

`abmseed.plot` draws the built-in models with matplotlib. It is an optional extra, so the engine itself does not depend on matplotlib.

```sh
pip install "abmseed[plot]"
```

![Grid models, a flock and a time series drawn with abmseed.plot](figures/plot-gallery.png)

`scripts/plot-gallery.py` regenerates this figure.

## Grid models

`lattice(model, width)` draws a Schelling, Voter, Ising or Percolation model. Cells are row-major, so pass the grid width you built the model with. Colours are fixed per model (the Okabe-Ito palette for categories), so figures from different runs are comparable. `palette=` overrides individual colours.

```python
import abmseed as a
from abmseed import plot

model = a.Schelling(64, 64, 90, 50, 1)
model.step(30)
plot.lattice(model, 64, title="Schelling after 30 steps")

percolation = a.Percolation(64, 64, 4)
percolation.step(2458)  # 60% of the sites open
plot.lattice(percolation, 64, clusters=True)  # one colour per cluster
```

`lattice_rgb(model, width)` returns the same picture as a `(height, width, 3)` `uint8` NumPy array, for saving with Pillow or for comparing frames in tests. Raw cell lists work too with `kind="schelling"`, `"voter"`, `"ising"` or `"percolation"`.

## Agents in continuous space

`agents(model, width, height)` draws a Flock as arrows along each boid's velocity, or a Crowd as discs. For a Crowd, pass the `config` you built it with to draw the obstacles and the true pedestrian radius. Pedestrians who have left are not drawn.

```python
import json
from pathlib import Path

data = json.loads(Path("tests/crowd.json").read_text())
crowd = a.Crowd.from_data(data["config"], data["people"])
crowd.step(5)
plot.agents(crowd, 10, 8, config=data["config"])
```

## Time series

`series(observations, keys)` plots one line per key against `tick`. It accepts the list returned by `step_series`, a `DataCollector` (its model rows), or a pandas or Polars DataFrame. `by="seed"` or `by="candidate"` draws one line per seed or candidate.

```python
plot.series(a.Voter(32, 32, 50, 2).step_series(200), ["density"])
```

## Animations

`animate(model, frames, draw)` returns a matplotlib `FuncAnimation`. Frame 0 shows the current state, and each later frame advances the model by `steps_per_frame` steps. The model is advanced while the animation is rendered or saved, once, so build a fresh model for each animation. `save(animation, path)` writes `.gif` files with Pillow and other formats (such as `.mp4`) with ffmpeg.

```python
model = a.Ising(64, 64, 2.2, 0.0, 7)
animation = plot.animate(
    model, 50, lambda m, ax: plot.lattice(m, 64, ax=ax),
    steps_per_frame=2,
    title=lambda stats: f"tick {stats['tick']}",
)
plot.save(animation, "ising.gif", fps=10)
```

In Jupyter, `IPython.display.HTML(animation.to_jshtml())` shows the animation inline.

## Browser

The WebAssembly demos (`target/abmseed-demo.html` and `target/abmseed-housing-demo.html`, built by `scripts/web.sh`) draw models in the browser without Python. See the [README](../README.md#browser-and-webassembly).
