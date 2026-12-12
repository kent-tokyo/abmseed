"""A synchronous binary opinion model on a periodic grid."""
from abmseed import PeriodicGrid

class MajorityGrid:
    def __init__(self, width, height, opinions):
        self.grid = PeriodicGrid(width, height)
        if len(opinions) != self.grid.area or any(value not in (0, 1) for value in opinions):
            raise ValueError("opinions must contain one binary value per cell")
        self.opinions = list(opinions)

    def step(self):
        previous = self.opinions
        updated = previous.copy()
        for cell in range(self.grid.area):
            ones = sum(previous[neighbor] for neighbor in self.grid.neighbors(cell))
            if ones > 4:
                updated[cell] = 1
            elif ones < 4:
                updated[cell] = 0
        self.opinions = updated
        return sum(updated)

if __name__ == "__main__":
    model = MajorityGrid(4, 3, [1] + [0] * 11)
    print(model.step())
