"""Exercise the installed wheel against the native Rust reference."""
import json
from importlib.metadata import version
from pathlib import Path
import abmseed as a

assert a.__version__ == version("abmseed")

expected = json.loads(Path('target/reference.json').read_text())
seed = 2**64 - 1
town = a.Schelling(19, 13, 80, 45, seed)
small = a.Schelling.from_cells(3, 3, [1, 1, 2, 2, 2, 2, 0, 0, 0], 30, 17)
positions_before = small.agent_positions()
assert small.first_divergence(20, 5) == expected["divergence"]
assert small.step_traced() == expected["actions"]
positions_after = small.agent_positions()
for action in expected["actions"]:
    assert positions_before[action["id"]] == action["from"]
    expected_position = action["target"] if action["moved"] else action["from"]
    assert positions_after[action["id"]] == expected_position
assert list(small.snapshot()) == expected["small"]
assert town.step(100) == expected["stats"]
assert list(town.snapshot()) == expected["cells"]
assert a.market(7, 5, 17, 100) == expected["market"]
assert a.exchange(64, 2, 17, 100) == expected["exchange"]
seeds = [17, seed, 17]
batch = a.exchange_batch(64, 2, seeds, 100)
assert batch == [[str(s), a.exchange(64, 2, s, 100)] for s in seeds]
assert a.exchange_batch(64, 2, [], 100) == []
try:
    a.exchange_batch(1, 2, [17], 100)
except ValueError:
    pass
else:
    raise AssertionError("invalid exchange population accepted")
assert a.compare(15, 18, 80, [30, 40], [17, seed], 10) == expected["comparison"]
interval = a.bootstrap_mean([4.0, 4.0], seed, 0.95, 100)
assert interval == {"mean": 4.0, "lower": 4.0, "upper": 4.0,
                    "observations": 2, "confidence": 0.95, "resamples": 100, "seed": str(seed)}
assert a.bootstrap_mean([1.0, 3.0, 5.0], 17, 0.9, 100) == a.bootstrap_mean([1.0, 3.0, 5.0], 17, 0.9, 100)
for values, confidence, resamples in [([], 0.95, 100), ([float("nan")], 0.95, 100), ([1.0], 1.0, 100), ([1.0], 0.95, 0)]:
    try:
        a.bootstrap_mean(values, 17, confidence, resamples)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid bootstrap input accepted")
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
crowd_from_data = a.Crowd.from_data(crowd_case["config"], crowd_case["people"])
assert crowd.step(20) == expected["crowd"]
assert crowd_from_data.step(20) == expected["crowd"]
assert crowd.snapshot() == expected["crowd_states"]
assert crowd_from_data.snapshot() == expected["crowd_states"]
try:
    a.Crowd.from_data({}, [])
except ValueError:
    pass
else:
    raise AssertionError("invalid crowd configuration accepted")
print("Python matches Rust")
