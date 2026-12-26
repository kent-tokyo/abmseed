"""Exercise the installed wheel against the native Rust reference."""
import ast
import json
from importlib.metadata import distribution, version
from importlib.resources import files
import runpy
from pathlib import Path
import abmseed as a

assert a.self_check() is None
assert a.__version__ == version("abmseed")
package = distribution("abmseed")
for license_name in ("LICENSE-MIT", "LICENSE-APACHE"):
    matches = [file for file in package.files if str(file).endswith("/licenses/" + license_name)]
    assert len(matches) == 1
    assert package.locate_file(matches[0]).read_bytes() == Path(license_name).read_bytes()
assert files("abmseed").joinpath("__init__.pyi").is_file()
assert files("abmseed").joinpath("py.typed").is_file()

# A partial stub hides real APIs from type checkers even though imports work.
stub = ast.parse(files("abmseed").joinpath("__init__.pyi").read_text())
public_definitions = {
    item.name: item for item in stub.body
    if isinstance(item, (ast.ClassDef, ast.FunctionDef)) and not item.name.startswith("_")
}
runtime_names = {name for name in dir(a) if not name.startswith("_")} - {"abmseed"}
assert public_definitions.keys() == runtime_names, (public_definitions.keys(), runtime_names)
for name, definition in public_definitions.items():
    if isinstance(definition, ast.ClassDef):
        declared = {item.name for item in definition.body
                    if isinstance(item, ast.FunctionDef) and not item.name.startswith("_")}
        runtime = {item for item in dir(getattr(a, name)) if not item.startswith("_")}
        assert declared == runtime, (name, declared, runtime)

expected = json.loads(Path('target/reference.json').read_text())
grid = a.ParameterGrid([[1, 2], [7, 7, 9]])
assert iter(grid) is grid
assert next(grid) == [1.0, 7.0]
assert list(grid) == [[1.0, 7.0], [1.0, 9.0], [2.0, 7.0], [2.0, 7.0], [2.0, 9.0]]
assert list(a.ParameterGrid([[1], []])) == []
assert list(a.ParameterGrid([])) == [[]]
search = a.grid_search([[1, 2, 3], [0, 1]], lambda p: abs(p[0] - 2) + p[1])
assert search == {"parameters": [2.0, 0.0], "score": 0.0, "evaluated": 6}
assert a.grid_search([[1], []], lambda p: 0.0) is None
try:
    a.grid_search([[1]], lambda p: float("nan"))
except ValueError:
    pass
else:
    raise AssertionError("non-finite objective accepted")
def failed_objective(_):
    raise RuntimeError("objective failed")
try:
    a.grid_search([[1]], failed_objective)
except RuntimeError as exc:
    assert str(exc) == "objective failed"
else:
    raise AssertionError("objective error swallowed")
design = a.OneAtATime([1, 10], [[1, 2, 2], [10, 20]])
assert iter(design) is design
assert list(design) == [(None, [1, 10]), (0, [2, 10]), (0, [2, 10]), (1, [1, 20])]
assert list(a.OneAtATime([], [])) == [(None, [])]
for baseline, axes in [([1], []), ([float("nan")], [[2]])]:
    try:
        a.OneAtATime(baseline, axes)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid sensitivity design accepted")
ranking = a.rank_grid([[3, 1, 2, 1]], 3, lambda p: p[0])
assert ranking == {"evaluated": 4, "ranked": [{"parameters": [1.0], "score": 1.0}, {"parameters": [1.0], "score": 1.0}, {"parameters": [2.0], "score": 2.0}]}
assert a.rank_grid([[]], 1, lambda p: 0) == {"evaluated": 0, "ranked": []}
for limit, objective in [(0, lambda p: 0), (1, lambda p: float("nan"))]:
    try:
        a.rank_grid([[1]], limit, objective)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid ranking accepted")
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
statistics = a.OnlineStatistics()
assert statistics.count == 0 and statistics.mean is None
assert statistics.sample_variance is None and statistics.population_variance is None
for number in [2, 4, 4, 4, 5, 5, 7, 9]:
    statistics.push(number)
assert statistics.count == 8 and statistics.mean == 5.0
assert statistics.population_variance == 4.0 and statistics.sample_variance == 32.0 / 7.0
try:
    statistics.push(float("nan"))
except ValueError:
    pass
else:
    raise AssertionError("invalid observation accepted")
assert statistics.count == 8 and statistics.mean == 5.0
errors = a.error_metrics([1, 4, 7], [2, 2, 4])
assert errors["count"] == 3
assert abs(errors["bias"] - 4 / 3) < 1e-15 and abs(errors["mae"] - 2) < 1e-15
assert abs(errors["rmse"] - (14 / 3)**0.5) < 1e-15
for simulated, observed in [([], []), ([1], []), ([float("nan")], [0])]:
    try:
        a.error_metrics(simulated, observed)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid calibration data accepted")
for values, probabilities in [([], [0.5]), ([1], [1.1]), ([float("nan")], [0.5])]:
    try:
        a.quantiles(values, probabilities)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid quantile input accepted")
metrics = a.weighted_error_metrics([1, 4, 100], [2, 2, 0], [1, 3, 0])
assert metrics["count"] == 2 and abs(metrics["bias"] - 1.25) < 1e-15
assert abs(metrics["mae"] - 1.75) < 1e-15 and abs(metrics["rmse"] - (13/4)**0.5) < 1e-15
try:
    a.weighted_error_metrics([1], [1], [0])
except ValueError:
    pass
else:
    raise AssertionError("zero total weight accepted")
t = a.mean_t_interval([1, 2, 3, 4, 5], 0.95)
assert t["mean"] == 3 and abs(t["upper"] - 3 - 2.7764451051977987 * 0.5**0.5) < 1e-12
assert a.paired_t_interval([10, 20, 50], [12, 22, 52], 0.95)["lower"] == 2
try:
    a.mean_t_interval([1.0], 0.95)
except ValueError:
    pass
else:
    raise AssertionError("single observation accepted")
paired = a.paired_bootstrap([10, 20, 50], [12, 22, 52], 17, 0.95, 100)
assert paired == {"mean": 2.0, "lower": 2.0, "upper": 2.0, "observations": 3, "confidence": 0.95, "resamples": 100, "seed": "17"}
try:
    a.paired_bootstrap([1, 2], [1], 17, 0.95, 100)
except ValueError:
    pass
else:
    raise AssertionError("unmatched paired observations accepted")
effect = a.paired_effect_size([1, 1, 1], [2, 3, 4])
assert effect["observations"] == 3 and abs(effect["mean_difference"] - 2) < 1e-15
assert abs(effect["sample_stddev"] - 1) < 1e-15 and abs(effect["cohen_dz"] - 2) < 1e-15
try:
    a.paired_effect_size([0, 0], [1, 1])
except ValueError:
    pass
else:
    raise AssertionError("zero-variance paired effect accepted")
assert abs(a.pearson_correlation([1, 2, 3], [6, 4, 2]) + 1) < 1e-15
try:
    a.pearson_correlation([1, 1], [1, 2])
except ValueError:
    pass
else:
    raise AssertionError("constant correlation series accepted")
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
assert str(a.random_draw(seed, 7, 3, 9)) == expected["random_draw"]
assert a.random_sample(seed, 7, 3, 9, 17) == expected["random_sample"]
assert a.random_sample(seed, 7, 3, 9, 1) == 0
agents = [3, 1, 3, 2**32 - 1]
assert a.random_draws(seed, 7, agents, 9) == [a.random_draw(seed, 7, agent, 9) for agent in agents]
assert a.random_samples(seed, 7, agents, 9, 17) == [a.random_sample(seed, 7, agent, 9, 17) for agent in agents]
assert a.random_draws(seed, 7, [], 9) == []
try:
    a.random_samples(seed, 7, [], 9, 0)
except ValueError:
    pass
else:
    raise AssertionError("zero batch random bound accepted")
try:
    a.random_sample(seed, 7, 3, 9, 0)
except ValueError:
    pass
else:
    raise AssertionError("zero random bound accepted")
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
market = a.Market(0, 2, 1)
assert market.run_until(10) == {"time": 10, "stock": 2, "supplied": 0, "sold": 0, "missed": 0, "processed": 0}
market.restock(10, 3)
assert market.run_until(10)["processed"] == 1
assert market.run_until(2**64 - 1)["time"] == 2**64 - 1 and market.time() == 2**64 - 1
try:
    market.run_until(10)
    raise AssertionError("run_until accepted a past time")
except ValueError:
    pass
paired = [a.Market(buyers, 5, 17).run_until(40)["time"] for buyers in (3, 9)]
assert paired == [40, 40]
analytic = expected["analytic"]
walk = a.RandomWalk(50, 2, 17)
assert walk.step(100) == analytic["random_walk"]["stats"]
assert walk.positions() == analytic["random_walk"]["positions"]
assert walk.observe() == analytic["random_walk"]["stats"]
voter = a.Voter(8, 8, 40, 17)
assert voter.step(30) == analytic["voter"]["stats"]
assert list(voter.snapshot()) == analytic["voter"]["snapshot"]
assert a.Voter.from_opinions(3, 3, [1] * 9, 0).step(1)["consensus"] == 1
ising = a.Ising(8, 8, 2.269, 0.1, 17)
assert ising.step(50) == analytic["ising"]["stats"]
assert ising.snapshot() == analytic["ising"]["snapshot"]
assert a.Ising.from_spins(2, 2, [1, 1, 1, 1], 1.0, 0.0, 0).observe()["energy"] == -8.0
percolation = a.Percolation(8, 6, 17)
assert len(percolation.step_series(25)) == 25
assert percolation.observe() == analytic["percolation"]["stats"]
assert list(percolation.snapshot()) == analytic["percolation"]["snapshot"]
assert percolation.labels() == analytic["percolation"]["labels"]
langton = a.LangtonsAnt(12, 9, "RLLR", [(3, 4, 0), (7, 2, 1)])
assert langton.step(200) == analytic["langton"]["stats"]
assert list(langton.snapshot()) == analytic["langton"]["snapshot"]
assert [list(t) for t in langton.ants()] == [[t["x"], t["y"], t["heading"]] for t in analytic["langton"]["ants"]]
assert a.LangtonsAnt(5, 5).ants() == [(2, 2, 0)]
life = a.CellularAutomaton.random(12, 9, 40, 17, boundary="reflective")
assert life.step(20) == analytic["life"]["stats"]
assert list(life.snapshot()) == analytic["life"]["snapshot"]
assert a.CellularAutomaton(3, 3, [0] * 9).step(1)["live"] == 0
unbounded = a.UnboundedAnt("RL", [(0, 0, 0), (3, -2, 1)])
assert unbounded.step(300) == analytic["unbounded_ant"]["stats"]
assert [list(t) for t in unbounded.ants()] == analytic["unbounded_ant"]["ants"]
assert [list(t) for t in unbounded.cells()] == analytic["unbounded_ant"]["cells"]
traffic = a.Traffic(60, 18, 5, 25, 17)
assert traffic.step(100) == analytic["traffic"]["stats"]
assert traffic.positions() == analytic["traffic"]["positions"]
assert traffic.speeds() == analytic["traffic"]["speeds"]
colony = a.AntForaging(24, 20, 30, 0.02, 0.1, 17)
assert colony.step(200) == analytic["foraging"]["stats"]
assert colony.food() == analytic["foraging"]["food"]
assert colony.pheromone() == analytic["foraging"]["pheromone"]
assert len(colony.ants()) == 30
town = a.Sugarscape(16, 14, 60, 10, 80, 17)
assert town.step(50) == analytic["sugarscape"]["stats"]
assert town.sugar() == analytic["sugarscape"]["sugar"]
assert [list(t) for t in town.agents()] == analytic["sugarscape"]["agents"]
minority = a.MinorityGame(31, 3, 2, 17)
assert minority.step(80) == analytic["minority"]["stats"]
assert minority.wins() == analytic["minority"]["wins"]
evolution = a.EvolutionaryGame(200, 100, [-2, 2, 0, 1], 0.01, 17)
assert evolution.step(60) == analytic["evolution"]["stats"]
assert list(evolution.snapshot()) == analytic["evolution"]["snapshot"]
pile = a.Sandpile(7, 5, 17)
assert pile.step(300) == analytic["sandpile"]["stats"]
assert list(pile.snapshot()) == analytic["sandpile"]["snapshot"]
corner = a.Sandpile.from_heights(2, 2, [3, 3, 3, 3], 0)
corner.add_grain(0)
assert corner.observe()["avalanche"] > 0
epidemic = a.Epidemic(12, 9, 4, 0.2, 0.3, 0.1, 17)
assert epidemic.step(30) == analytic["epidemic"]["stats"]
assert list(epidemic.snapshot()) == analytic["epidemic"]["snapshot"]
assert a.Epidemic.from_states(3, 3, [0] * 9, 0.5, 0.5, 0.0, 1).step(3)["susceptible"] == 9
network = a.PreferentialAttachment(80, 3, 17)
assert network.step(60) == analytic["attachment"]["stats"]
assert network.degrees() == analytic["attachment"]["degrees"]
assert [n for e in network.edges() for n in e] == analytic["attachment"]["edges"]
culture = a.CulturalDissemination(8, 6, 4, 5, 17)
assert culture.step(40) == analytic["culture"]["stats"]
assert list(culture.snapshot()) == analytic["culture"]["snapshot"]
assert a.CulturalDissemination.from_traits(2, 1, 1, [0, 0], 1).observe()["cultures"] == 1
opinions = a.BoundedConfidence(60, 200_000, 40, 17)
assert opinions.step(20) == analytic["confidence"]["stats"]
assert opinions.opinions() == analytic["confidence"]["opinions"]
assert a.BoundedConfidence.from_opinions([0, 10], 10, 50, 1).step(1)["spread"] == 0.0
cascade = a.ThresholdCascade(100, 0, 30, 17)
assert cascade.step(10) == analytic["cascade"]["stats"]
assert list(cascade.snapshot()) == analytic["cascade"]["snapshot"]
assert cascade.thresholds() == analytic["cascade"]["thresholds"]
assert a.ThresholdCascade.from_thresholds(list(range(100))).step(100)["active"] == 100
auction = a.DoubleAuction(30, 25, 100, True, 17)
assert auction.step(500) == analytic["auction"]["stats"]
assert auction.values() == analytic["auction"]["values"]
assert auction.costs() == analytic["auction"]["costs"]
assert auction.prices() == analytic["auction"]["prices"]
assert a.DoubleAuction.from_values([10], [1], 10, True, 1).step(1000)["max_surplus"] == 9
herd = a.Herding(50, 25, 0.02, 0.8, 17)
assert herd.step(1000) == analytic["herding"]["stats"]
dilemma = a.SpatialDilemma(20, 16, 60, 185, 17)
assert dilemma.step(30) == analytic["dilemma"]["stats"]
assert list(dilemma.snapshot()) == analytic["dilemma"]["snapshot"]
assert a.SpatialDilemma.from_strategies(3, 3, [0] * 9, 185).step(1)["cooperators"] == 9
for bad in (lambda: a.LangtonsAnt(8, 8, "RX"), lambda: a.RandomWalk(1, 4, 0), lambda: a.Ising(3, 4, 1.0, 0.0, 0), lambda: a.Voter(2, 3, 50, 0)):
    try:
        bad()
    except ValueError:
        pass
    else:
        raise AssertionError("invalid analytic model accepted")
# Native limit is 2^26 cells or agents (WebAssembly keeps 2^22).
assert len(a.RandomWalk(4_194_305, 1, 0).positions()) == 4_194_305
try:
    a.RandomWalk(67_108_865, 1, 0)
except ValueError:
    pass
else:
    raise AssertionError("expected the 2^26 limit")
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
sweep = a.schelling_sweep(15, 18, 80, [30, 40, 30], [17, seed, 17], 10)
for threshold, replicas in sweep:
    for seed_text, stats in replicas:
        assert stats == a.Schelling(15, 18, 80, threshold, int(seed_text)).step(10)
assert [row[0] for row in sweep] == [30, 40, 30]
assert [row[0] for row in sweep[0][1]] == ["17", str(seed), "17"]
for thresholds, seeds in [([], [17]), ([30], []), ([101], [17])]:
    try:
        a.schelling_sweep(15, 18, 80, thresholds, seeds, 10)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid sweep accepted")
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

# Both record entry points must reject malformed and non-serializable inputs.
for operation in (lambda value: a.replay_record(value),
                  lambda value: a.create_envelope(value, "a" * 40, False)):
    try:
        operation({})
    except ValueError:
        pass
    else:
        raise AssertionError("malformed record accepted")
    try:
        operation(object())
    except TypeError:
        pass
    else:
        raise AssertionError("non-serializable record accepted")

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
event_example = runpy.run_path("examples/python/event_market.py")
assert event_example["run"]() == {"stock": 0, "sales": [{"time": 1, "buyer": 0}, {"time": 3, "buyer": 1}], "final_time": 3}
print("Python matches Rust")
