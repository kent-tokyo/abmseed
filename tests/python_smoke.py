"""Exercise the installed wheel against the native Rust reference."""
import json
import runpy
from pathlib import Path
import abmseed as a

expected = json.loads(Path('target/reference.json').read_text())
grid = a.PeriodicGrid(4, 3)
assert grid.area == 12 and grid.index(3, 2) == 11 and grid.coordinates(11) == (3, 2)
assert grid.neighbors(0) == [11, 8, 9, 3, 1, 7, 4, 5]
assert grid.index(4, 0) is None and grid.coordinates(12) is None and grid.neighbors(12) is None
example = runpy.run_path("examples/python/majority_grid.py")
model = example["MajorityGrid"](4, 3, [1] + [0] * 11)
assert model.step() == 0 and model.opinions == [0] * 12
try:
    a.PeriodicGrid(2, 3)
except ValueError:
    pass
else:
    raise AssertionError("invalid grid dimensions accepted")
seed = 2**64 - 1
town = a.Schelling(19, 13, 80, 45, seed)
small = a.Schelling.from_cells(3, 3, [1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17)
assert small.first_divergence(20, 5) == expected["divergence"]
assert small.step_traced() == expected["actions"]
assert list(small.snapshot()) == expected["small"]
assert town.step(100) == expected["stats"]
assert list(town.snapshot()) == expected["cells"]
assert a.market(7, 5, 17, 100) == expected["market"]
assert a.exchange(64, 2, 17, 100) == expected["exchange"]
assert a.compare(15, 18, 80, [30, 40], [17, seed], 10) == expected["comparison"]
try:
    a.Schelling(2, 3, 80, 40, seed)
except ValueError as exc:
    assert str(exc) == "invalid grid dimensions"
else:
    raise AssertionError("width < 3 accepted")


record = a.create_record(256, 256, 80, [30, 40], 75, 2)
assert record["seed"] == "75"
replay = a.replay_record(record)
assert replay["first_decision"]["baseline"]["id"] == 4
assert replay["first_decision"]["tick"] == 1
record["rng"] = "unsupported"
try:
    a.replay_record(record)
except ValueError as exc:
    assert "random algorithm mismatch" in str(exc)
else:
    raise AssertionError("incompatible record accepted")

crowd_case = json.loads(Path("tests/crowd.json").read_text())
crowd = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
assert crowd.step(20) == expected["crowd"]
assert crowd.snapshot() == expected["crowd_states"]
print("Python matches Rust")
