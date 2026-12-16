"""Exercise the installed wheel without optional research dependencies."""
from abmseed import experiment, games


class Counter:
    def __init__(self, parameters, seed):
        self.values = parameters["values"]
        self.values[0] += seed

    def step(self):
        self.values[0] += 1

    def metrics(self):
        return {"values": self.values}


params = {"values": [1]}
result = experiment.run(Counter, {"base": params}, [3, 4], [0, 2],
                        agent_metrics=lambda m: {0: m.metrics()})
assert params == {"values": [1]}
for rows in (result.models, result.agents):
    assert [r["metrics"]["values"] for r in rows] == [[4], [6], [5], [7]]
assert result.agents[0]["agent_id"] == 0
for ticks in ([2, 1], [], [-1]):
    try:
        experiment.run(Counter, {"base": params}, [0], ticks)
    except ValueError:
        continue
    raise AssertionError(ticks)

a = games.play("tit_for_tat", "defect", 3)
assert [r.scores for r in a] == [(0, 5), (1, 1), (1, 1)]
assert games.first_difference(a, games.play("cooperate", "defect", 3)) == (1, (0,))
assert games.tournament(["cooperate", "defect"], 3) == [(1, "defect", 30), (0, "cooperate", 0)]
for matrix, score in [(games.CHICKEN, (1, 5)), (games.STAG_HUNT, (0, 3)),
                      (games.MATCHING_PENNIES, (-1, 1))]:
    assert games.play("cooperate", "defect", 1, matrix=matrix)[0].scores == score
noisy = games.play("random", "grim", 100, seed=11, noise=0.25)
assert noisy == games.play("random", "grim", 100, seed=11, noise=0.25)
assert any(r.played != r.intended for r in noisy)
for options in (dict(noise=1.1), dict(matrix=[[1, 2]]), dict(noise=float("nan"))):
    try:
        games.play("cooperate", "defect", 1, **options)
    except ValueError:
        continue
    raise AssertionError(options)

rows = result.model_rows()
assert rows[0] == {"candidate": "base", "seed": 3, "tick": 0, "values": [4]}
assert result.agent_rows()[3] == {"candidate": "base", "seed": 4, "tick": 2, "agent_id": 0, "values": [7]}
rows[0]["values"].append(0)
assert result.models[0]["metrics"]["values"] == [4]
try:
    result.to_pandas("ticks")
except ValueError:
    pass
else:
    raise AssertionError("unknown row kind")


class Clash(Counter):
    def metrics(self):
        return {"tick": 0}


try:
    experiment.run(Clash, {"base": params}, [0], [0]).model_rows()
except ValueError:
    pass
else:
    raise AssertionError("metric names must not shadow key columns")
