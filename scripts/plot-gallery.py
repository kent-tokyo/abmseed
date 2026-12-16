#!/usr/bin/env python3
"""Regenerate docs/figures/plot-gallery.png with abmseed.plot.

Run with the wheel and matplotlib installed: python3 scripts/plot-gallery.py
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import abmseed as a  # noqa: E402
from abmseed import plot  # noqa: E402

fig, axes = plt.subplots(2, 3, figsize=(10.5, 7), dpi=100)
schelling = a.Schelling(64, 64, 90, 50, 1)
schelling.step(30)
plot.lattice(schelling, 64, ax=axes[0, 0], title="Schelling (30 steps)")
voter = a.Voter(64, 64, 50, 2)
voter.step(200)
plot.lattice(voter, 64, ax=axes[0, 1], title="Voter (200 steps)")
ising = a.Ising(64, 64, 2.1, 0.0, 3)
ising.step(300)
plot.lattice(ising, 64, ax=axes[0, 2], title="Ising, T = 2.1")
percolation = a.Percolation(64, 64, 4)
percolation.step(round(0.6 * 64 * 64))
plot.lattice(percolation, 64, ax=axes[1, 0], clusters=True, title="Percolation clusters, p = 0.6")
boids = [((i * 7.3) % 40, (i * 3.1) % 40, ((i * 13) % 7 - 3) / 5, ((i * 5) % 7 - 3) / 5) for i in range(120)]
flock = a.Flock(40.0, 40.0, 4.0, 1.0, 1.0, 0.5, boids)
flock.step(60)
plot.agents(flock, 40, 40, ax=axes[1, 1])
axes[1, 1].set_title("Flock (60 steps)")
for seed in range(3):
    plot.series(a.Ising(32, 32, 2.1, 0.0, seed).step_series(150), "magnetization_per_spin",
                ax=axes[1, 2], labels={"magnetization_per_spin": f"seed {seed}"})
axes[1, 2].legend()
axes[1, 2].set_title("Ising magnetization")
axes[1, 2].set_ylabel("magnetization per spin")
fig.tight_layout()
fig.savefig("docs/figures/plot-gallery.png")
