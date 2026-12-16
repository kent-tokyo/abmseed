"""Compare a fixed-order wealth transfer on Mesa 3.5.3 and abmseed."""
from random import Random
import mesa
from abmseed import experiment


class Holder(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)
        self.wealth = 1

    def step(self):
        if self.wealth:
            recipient = self.model.random.choice(self.model.people)
            self.wealth -= 1
            recipient.wealth += 1


class Town(mesa.Model):
    def __init__(self, size, seed):
        super().__init__(rng=seed)
        self.people = [Holder(self) for _ in range(size)]

    def step(self):
        self.agents.do("step")


class Transfer:
    def __init__(self, parameters, seed):
        self.random = Random(seed)
        self.wealth = [1] * parameters["size"]

    def step(self):
        for i in range(len(self.wealth)):
            if self.wealth[i]:
                recipient = self.random.randrange(len(self.wealth))
                self.wealth[i] -= 1
                self.wealth[recipient] += 1

    def metrics(self):
        return {"total": sum(self.wealth)}


def balances(model):
    return {i: {"wealth": amount} for i, amount in enumerate(model.wealth)}


if __name__ == "__main__":
    for seed in range(10):
        source = Town(8, seed)
        result = experiment.run(Transfer, {"base": {"size": 8}}, [seed], range(101),
                                agent_metrics=balances)
        for tick in range(101):
            if tick:
                source.step()
            assert result.models[tick]["metrics"]["total"] == 8
            rows = result.agents[tick * 8:(tick + 1) * 8]
            assert [r["metrics"]["wealth"] for r in rows] == [a.wealth for a in source.people]
    print("All 1010 balance vectors agree")
