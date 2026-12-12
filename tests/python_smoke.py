"""Exercise the installed wheel against the native Rust reference."""
import json
from pathlib import Path
import abmseed as a

expected = json.loads(Path('target/reference.json').read_text())
space = a.PeriodicSpace2D(10.0, 8.0)
assert space.wrap((-1, 9)) == (9.0, 1.0)
assert abs(space.distance((0.5, 0.5), (9.5, 7.5)) - 2.0**0.5) < 1e-15
assert space.within_radius((0.5, 0.5), [(9.5, 0.5), (5, 4), (0.5, 0.5)], 1.0) == [0, 2]
try:
    space.within_radius((float("nan"), 0), [], 1.0)
except ValueError:
    pass
else:
    raise AssertionError("invalid space center accepted")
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
