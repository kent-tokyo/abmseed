"""Check abmseed.plot against the installed wheel (needs matplotlib)."""
import json
from pathlib import Path
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import abmseed as a  # noqa: E402
from abmseed import plot  # noqa: E402
from abmseed.experiment import DataCollector  # noqa: E402


def rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


# Every cell gets the colour of its value, row-major.
s = a.Schelling(19, 13, 80, 45, 7)
pixels = plot.lattice_rgb(s, 19)
assert pixels.shape == (13, 19, 3) and pixels.dtype.name == "uint8"
for i, value in enumerate(s.snapshot()):
    assert tuple(pixels[i // 19, i % 19]) == rgb(plot.PALETTES["schelling"][value])

ising = a.Ising(8, 6, 2.0, 0.0, 3)
pixels = plot.lattice_rgb(ising, 8)
for i, spin in enumerate(ising.snapshot()):
    assert tuple(pixels[i // 8, i % 8]) == rgb(plot.PALETTES["ising"][spin])

voter = a.Voter(5, 4, 50, 1)
assert plot.lattice_rgb(voter, 5).shape == (4, 5, 3)

perc = a.Percolation(10, 10, 2)
perc.step(60)
labels = perc.labels()
clusters = plot.lattice_rgb(perc, 10, clusters=True)
for i, label in enumerate(labels):
    if label is None:
        assert tuple(clusters[i // 10, i % 10]) == rgb(plot.PALETTES["percolation"][0])
# Cells of one cluster share a colour.
by_label = {}
for i, label in enumerate(labels):
    if label is not None:
        by_label.setdefault(label, set()).add(tuple(clusters[i // 10, i % 10]))
assert all(len(c) == 1 for c in by_label.values())

# Raw cells need a kind; bad widths and values are rejected.
assert plot.lattice_rgb([0, 1, 2, 0], 2, kind="schelling").shape == (2, 2, 3)
for bad in (lambda: plot.lattice_rgb([0, 1, 2], 2, kind="schelling"),
            lambda: plot.lattice_rgb([0, 5], 2, kind="schelling"),
            lambda: plot.lattice_rgb([0, 1], 2),
            lambda: plot.lattice_rgb(s, 19, clusters=True)):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")

# Drawing functions return artists on the given axes.
fig, ax = plt.subplots()
image = plot.lattice(s, 19, ax=ax, title="Schelling")
assert image.get_array().shape == (13, 19, 3) and ax.get_title() == "Schelling"

boids = [(1.0, 1.0, 0.5, 0.0), (5.0, 5.0, 0.0, 0.5), (8.0, 2.0, -0.3, 0.3)]
flock = a.Flock(10.0, 10.0, 2.0, 1.0, 1.0, 0.1, boids)
quiver = plot.agents(flock, 10, 10, ax=ax)
assert quiver.N == 3

data = json.loads(Path("tests/crowd.json").read_text())
crowd = a.Crowd.from_data(data["config"], data["people"])
fig, ax = plt.subplots()
discs = plot.agents(crowd, 10, 8, ax=ax, config=data["config"])
assert len(discs.get_paths()) == 2 and len(ax.patches) == 1

# Time series from step_series and from a DataCollector, split by seed.
fig, ax = plt.subplots()
lines = plot.series(a.Voter(6, 6, 50, 4).step_series(20), ["density"], ax=ax)
assert len(lines) == 1 and list(lines[0].get_xdata()) == list(range(1, 21))


class Model:
    def __init__(self, seed):
        self.inner = a.Ising(8, 8, 2.0, 0.0, seed)

    def metrics(self):
        return {"m": self.inner.observe()["magnetization_per_spin"]}


collector = DataCollector()
for seed in (1, 2):
    model = Model(seed)
    for tick in range(5):
        collector.collect(model, "ising", seed, tick)
        model.inner.step(1)
fig, ax = plt.subplots()
lines = plot.series(collector, "m", by="seed", ax=ax)
assert len(lines) == 2 and lines[0].get_label() == "m (seed=1)"

# Animation: frame 0 is the current state, then one step per frame; GIF export.
model = a.Schelling(16, 16, 80, 50, 5)
seen = []
anim = plot.animate(
    model, 4, lambda m, ax: plot.lattice(m, 16, ax=ax),
    title=lambda stats: f"tick {stats['tick'] if stats else 0}",
)
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "schelling.gif"
    plot.save(anim, str(path), fps=4)
    assert path.read_bytes()[:6] in (b"GIF87a", b"GIF89a")
assert model.step(0)["tick"] == 3, "three steps after four frames"
print("plot ok")
