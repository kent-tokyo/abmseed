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
graph = a.DirectedGraph()
assert [graph.add_node() for _ in range(3)] == [0, 1, 2]
assert graph.add_edge(2, 1) and graph.add_edge(0, 1) and graph.add_edge(1, 0)
assert not graph.add_edge(0, 1)
assert graph.predecessors(1) == [0, 2] and graph.successors(1) == [0]
assert graph.remove_node(1) and not graph.remove_node(1)
assert graph.node_count == 2 and graph.edge_count == 0
assert graph.successors(0) == [] and graph.add_node() == 3
try:
    graph.add_edge(1, 3)
except ValueError:
    pass
else:
    raise AssertionError("removed graph node accepted")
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
