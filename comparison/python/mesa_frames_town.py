"""Schelling with Mesa Frames agent storage, grid moves and Polars joins."""
import numpy as np
import polars as pl
from mesa_frames import AgentSet, Grid, Model

from random_streams import draw, sample


class FramesTown(AgentSet):
    def __init__(self, side, cells, threshold, seed):
        self.side = side
        self.threshold = threshold
        self.seed = seed
        self.tick = 0
        self.moves = 0
        self.offsets = pl.DataFrame(
            [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy],
            schema=["dx", "dy"], orient="row",
        )
        model = Model(seed)
        super().__init__(model)
        self.grid = Grid(model, [side, side], torus=True, capacity=1)
        model.space = self.grid
        occupied = np.flatnonzero(np.frombuffer(cells, dtype=np.uint8))
        groups = np.frombuffer(cells, dtype=np.uint8)[occupied]
        self.add({"group": groups, "order": np.arange(len(occupied))})
        model.sets += self
        self.residents = self.df.select(pl.col("unique_id").alias("agent_id"), "group", "order")
        coords = self.coordinates(occupied)
        self.grid.place_agents(self, coords)

    def coordinates(self, cells):
        return pl.DataFrame({"dim_0": cells % self.side, "dim_1": cells // self.side})

    def count_neighbors(self):
        centers = ["dim_0_center", "dim_1_center"]
        axes = ["dim_0", "dim_1"]
        agents = self.grid.agents.join(self.residents, on="agent_id")
        centers_with_groups = agents.rename(dict(zip(axes, centers, strict=True)))
        # This mesa-frames revision collapses repeated destination coordinates
        # across centers. Keep one row per center-neighbor pair.
        neighbors = centers_with_groups.select(centers).join(self.offsets, how="cross").with_columns(
            ((pl.col(centers[0]) + pl.col("dx") + self.side) % self.side).alias(axes[0]),
            ((pl.col(centers[1]) + pl.col("dy") + self.side) % self.side).alias(axes[1]),
        )
        occupied = neighbors.join(agents.select(*axes, pl.col("group").alias("neighbor")), on=axes)
        counts = (
            occupied.join(centers_with_groups.select(*centers, "group"), on=centers)
            .group_by(centers)
            .agg(pl.len().alias("occupied"), (pl.col("group") == pl.col("neighbor")).sum().alias("same"))
        )
        return centers_with_groups.join(counts, on=centers, how="left").fill_null(0).sort("order")

    def step(self):
        self.moves = 0
        counts = self.count_neighbors()
        unhappy = counts.filter(100 * pl.col("same") < self.threshold * pl.col("occupied"))
        empties = self.grid.empty_cells.select("dim_0", "dim_1").sort("dim_1", "dim_0")
        if not unhappy.is_empty() and not empties.is_empty():
            order = unhappy["order"].to_numpy().astype(np.uint64)
            targets = sample(self.seed, self.tick, order, len(empties))
            priorities = draw(self.seed, self.tick, order, 3)
            ranked = np.lexsort((order, ~priorities, targets))
            winning = ranked[np.concatenate(([True], targets[ranked][1:] != targets[ranked][:-1]))]
            destinations = empties[targets[winning], :]
            self.grid.move_agents(unhappy["agent_id"][winning], destinations)
            self.moves = len(winning)
        self.tick += 1

    def stats(self):
        counts = self.count_neighbors()
        colocated = counts.filter(pl.col("occupied") != 0)
        return {
            "tick": self.tick, "moves": self.moves, "population": len(counts),
            "unhappy_count": counts.filter(100 * pl.col("same") < self.threshold * pl.col("occupied")).height,
            "same_neighbor_share": colocated.select((pl.col("same") / pl.col("occupied")).mean()).item(),
        }

    def snapshot(self):
        agents = self.grid.agents.join(self.residents, on="agent_id")
        cells = np.zeros(self.side * self.side, dtype=np.uint8)
        positions = (agents["dim_1"] * self.side + agents["dim_0"]).to_numpy()
        cells[positions] = agents["group"].to_numpy()
        return cells.tobytes()
