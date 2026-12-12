"""Exercise the installed wheel against the native Rust reference."""
import json
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
import abmseed as a

assert a.__version__ == version("abmseed")
assert files("abmseed").joinpath("__init__.pyi").is_file()
assert files("abmseed").joinpath("py.typed").is_file()

expected = json.loads(Path('target/reference.json').read_text())
graph = a.Graph()
assert [graph.add_node() for _ in range(3)] == [0, 1, 2]
assert graph.add_edge(0, 2) and graph.add_edge(0, 1)
assert not graph.add_edge(1, 0)
assert graph.neighbors(0) == [1, 2] and graph.neighbors(2) == [0]
assert graph.node_count == 3 and graph.edge_count == 2
assert graph.remove_edge(2, 0) and not graph.remove_edge(2, 0)
try:
    graph.add_edge(0, 3)
except ValueError:
    pass
else:
    raise AssertionError("invalid graph edge accepted")
assert graph.edge_count == 1
seed = 2**64 - 1
sampled_town = a.Schelling(19, 13, 80, 45, seed)
step_town = a.Schelling(19, 13, 80, 45, seed)
assert sampled_town.step_sampled(7, 3) == [[3, step_town.step(3)], [6, step_town.step(3)]]
step_town.step(1)
assert sampled_town.snapshot() == step_town.snapshot()
try:
    sampled_town.step_sampled(1, 0)
except ValueError:
    pass
else:
    raise AssertionError("zero observation interval accepted")
assert sampled_town.snapshot() == step_town.snapshot()
boids = [(1.0, 1.0, 0.5, 0.0), (2.0, 2.0, 0.0, 0.5)]
sampled_flock = a.Flock(10, 10, 2, 1, 1, 0.1, boids)
step_flock = a.Flock(10, 10, 2, 1, 1, 0.1, boids)
assert sampled_flock.step_sampled(4, 2) == [[2, step_flock.step(2)], [4, step_flock.step(2)]]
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
series_town = a.Schelling(19, 13, 80, 45, seed)
iter_town = a.Schelling(19, 13, 80, 45, seed)
assert series_town.step_series(0) == []
assert series_town.step_series(4) == [iter_town.step(1) for _ in range(4)]
assert series_town.snapshot() == iter_town.snapshot()
boids = [(1.0, 1.0, 0.5, 0.0), (2.0, 2.0, 0.0, 0.5)]
flock_series = a.Flock(10.0, 10.0, 2.0, 1.0, 1.0, 0.1, boids)
flock_steps = a.Flock(10.0, 10.0, 2.0, 1.0, 1.0, 0.1, boids)
assert flock_series.step_series(3) == [flock_steps.step(1) for _ in range(3)]
assert list(town.snapshot()) == expected["cells"]
checkpoint = json.loads(json.dumps(town.checkpoint()))
resumed = a.Schelling.from_checkpoint(checkpoint)
assert resumed.step(10) == town.step(10)
assert resumed.snapshot() == town.snapshot()
checkpoint["positions"][0] = 2**32 - 1
try:
    a.Schelling.from_checkpoint(checkpoint)
except ValueError:
    pass
else:
    raise AssertionError("invalid checkpoint accepted")
assert a.market(7, 5, 17, 100) == expected["market"]
market = a.Market(7, 5, 17)
assert market.run_events(100) == expected["market"]
market = a.Market(2, 0, 9)
assert market.leave(1) and not market.leave(1)
market.restock(0, 1)
assert market.next_event() == {"time": "0", "event": {"Restock": 1}}
assert market.leave(0)
assert market.next_event() is None
assert a.exchange(64, 2, 17, 100) == expected["exchange"]
exchange = a.Exchange(64, 2, 17)
assert exchange.step(100) == expected["exchange"]
assert sum(exchange.balances()) == 640
exchange_checkpoint = json.loads(json.dumps(exchange.checkpoint()))
exchange_resumed = a.Exchange.from_checkpoint(exchange_checkpoint)
assert exchange_resumed.step(10) == exchange.step(10)
assert exchange_resumed.balances() == exchange.balances()
exchange_checkpoint["balances"][0] += 1
try:
    a.Exchange.from_checkpoint(exchange_checkpoint)
except ValueError:
    pass
else:
    raise AssertionError("invalid exchange checkpoint accepted")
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
boids = [(1.0, 1.0, 0.5, 0.0), (2.0, 2.0, 0.0, 0.5)]
flock = a.Flock(10.0, 10.0, 2.0, 1.0, 1.0, 0.1, boids)
flock.step(17)
checkpoint = json.loads(json.dumps(flock.checkpoint()))
resumed = a.Flock.from_checkpoint(checkpoint)
assert resumed.step(20) == flock.step(20)
assert resumed.snapshot() == flock.snapshot()
checkpoint["boids"][0]["x"] = -1.0
try:
    a.Flock.from_checkpoint(checkpoint)
except ValueError:
    pass
else:
    raise AssertionError("invalid flock checkpoint accepted")
try:
    a.Schelling(2, 3, 80, 40, seed)
except ValueError as exc:
    assert str(exc) == "invalid grid dimensions"
else:
    raise AssertionError("width < 3 accepted")


record = a.create_record(256, 256, 80, [30, 40], 75, 2)
assert record["seed"] == "75"
replay = a.replay_record(record)
envelope = a.create_envelope(record, "a" * 40, True)
assert envelope["source_dirty"] is True and envelope["source_revision"] == "a" * 40
assert a.replay_envelope(json.loads(json.dumps(envelope))) == replay
envelope["source_revision"] = "invalid"
try:
    a.replay_envelope(envelope)
except ValueError:
    pass
else:
    raise AssertionError("invalid source revision accepted")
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
sampled_crowd = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
step_crowd = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
assert sampled_crowd.step_sampled(4, 2) == [[2, step_crowd.step(2)], [4, step_crowd.step(2)]]
crowd = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
crowd_series = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
crowd_steps = a.Crowd(json.dumps(crowd_case["config"]), json.dumps(crowd_case["people"]))
assert crowd_series.step_series(3) == [crowd_steps.step(1) for _ in range(3)]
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
