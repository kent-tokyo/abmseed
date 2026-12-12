"""Synchronous update using Mesa-owned residents and a SingleGrid."""
import math

from mesa import Agent, Model
from mesa.space import SingleGrid
import numpy as np

from random_streams import draw, sample


class Resident(Agent):
    def __init__(self, model, group, index):
        super().__init__(model)
        self.group = group
        self.index = index

    def count_neighbors(self):
        neighbors = self.model.grid.get_neighbors(self.pos, moore=True)
        return sum(other.group == self.group for other in neighbors), len(neighbors)

    def propose(self):
        same, occupied = self.count_neighbors()
        if 100 * same < self.model.threshold * occupied:
            self.model.unhappy.append(self.index)


class MesaTown(Model):
    def __init__(self, side, cells, threshold, seed):
        super().__init__(rng=seed)
        self.side = side
        self.grid = SingleGrid(side, side, torus=True)
        self.threshold = threshold
        self.seed_for_draws = seed
        self.unhappy = []
        self.residents = []
        self.moves = 0
        for cell, group in enumerate(cells):
            if group:
                resident = Resident(self, group, len(self.residents))
                self.residents.append(resident)
                self.grid.place_agent(resident, (cell % side, cell // side))

    def step(self):
        self.moves = 0
        if not self.grid.empties:
            return
        self.unhappy.clear()
        self.agents.do("propose")
        if not self.unhappy:
            return
        ids = np.array(self.unhappy, dtype=np.uint64)
        vacancies = sorted(self.grid.empties, key=lambda p: p[1] * self.side + p[0])
        tick = self.steps - 1
        choices = sample(self.seed_for_draws, tick, ids, len(vacancies))
        priorities = draw(self.seed_for_draws, tick, ids, 3)
        winners = {}
        for index, choice, priority in zip(self.unhappy, choices, priorities, strict=True):
            rank = (int(priority), -index)
            if choice not in winners or rank > winners[choice][0]:
                winners[choice] = (rank, index)
        for choice, (_, index) in winners.items():
            self.grid.move_agent(self.residents[index], vacancies[choice])
        self.moves = len(winners)

    def stats(self):
        counts = [resident.count_neighbors() for resident in self.residents]
        shares = [same / occupied for same, occupied in counts if occupied]
        return {
            "tick": self.steps, "moves": self.moves, "population": len(counts),
            "unhappy_count": sum(100 * same < self.threshold * occupied for same, occupied in counts),
            "same_neighbor_share": math.fsum(shares) / len(shares) if shares else None,
        }

    def snapshot(self):
        cells = bytearray(self.side * self.side)
        for resident in self.residents:
            x, y = resident.pos
            cells[y * self.side + x] = resident.group
        return bytes(cells)
