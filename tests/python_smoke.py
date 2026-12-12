"""Exercise the installed wheel against the native Rust reference."""
import json
import runpy
from pathlib import Path
import abmseed as a

expected = json.loads(Path('target/reference.json').read_text())
queue = a.EventQueue()
assert len(queue) == 0 and queue.peek() is None and queue.now == 0
first = queue.schedule(5, 1, "first")
cancelled = queue.schedule(4, 0, "cancel")
priority = queue.schedule(5, 0, "priority")
assert queue.peek() == (4, 0, cancelled, "cancel") and queue.now == 0
assert queue.cancel(cancelled) == "cancel" and queue.cancel(cancelled) is None
assert queue.pop() == (5, 0, priority, "priority")
assert queue.pop() == (5, 1, first, "first") and queue.now == 5
assert queue.pop() is None and len(queue) == 0
try:
    queue.schedule(4, 0, "past")
except ValueError:
    pass
else:
    raise AssertionError("event in the past accepted")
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
event_example = runpy.run_path("examples/python/event_market.py")
assert event_example["run"]() == {"stock": 0, "sales": [{"time": 1, "buyer": 0}, {"time": 3, "buyer": 1}], "final_time": 3}
print("Python matches Rust")
