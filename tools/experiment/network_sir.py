"""Reproducible synchronous SIR experiments on checked undirected graphs.

Transmission is independent per infected neighbor and recovery is evaluated
for agents infected at the start of a step. This is a model example, not an
empirically calibrated disease model.
"""

import copy
import csv
import json
import math
import sys

import abmseed
from . import network_snapshot
from .digest import canonical, load_json, verify, wrap

_DENOMINATOR = 1_000_000


def _u64(value):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError("seed must be canonical decimal text")
    else:
        raise ValueError("seed must be an integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError("seed must fit in u64")
    return str(number)


def _nodes(values, live, name):
    if not isinstance(values, list) or any(
        type(i) is not int or i not in live for i in values
    ):
        raise ValueError(f"{name} must contain live node IDs")
    if len(set(values)) != len(values):
        raise ValueError(f"{name} must not contain duplicates")
    return sorted(values)


def _spec(spec):
    fields = {
        "graph",
        "seed",
        "steps",
        "transmission_ppm",
        "recovery_ppm",
        "infected",
        "initial_vaccinated",
        "vaccinations",
    }
    if not isinstance(spec, dict) or set(spec) != fields:
        raise ValueError("invalid SIR specification")
    graph = network_snapshot.inspect(spec["graph"])
    if graph["directed"]:
        raise ValueError("SIR requires an undirected graph")
    deleted = set(graph["removed"])
    live = {i for i in range(graph["slots"]) if i not in deleted}
    steps = spec["steps"]
    if type(steps) is not int or not 0 <= steps <= 2**32 - 1:
        raise ValueError("steps must fit in u32")
    for field in ("transmission_ppm", "recovery_ppm"):
        if type(spec[field]) is not int or not 0 <= spec[field] <= _DENOMINATOR:
            raise ValueError(f"{field} must be an integer from 0 to 1000000")
    infected = _nodes(spec["infected"], live, "infected")
    initially_vaccinated = _nodes(
        spec["initial_vaccinated"], live, "initial_vaccinated"
    )
    if set(infected) & set(initially_vaccinated):
        raise ValueError("initial infected and vaccinated nodes must be disjoint")
    if not isinstance(spec["vaccinations"], list):
        raise ValueError("vaccinations must be an array")
    vaccinations = []
    seen = set()
    for item in spec["vaccinations"]:
        if not isinstance(item, dict) or set(item) != {"tick", "nodes"}:
            raise ValueError("invalid vaccination fields")
        tick = item["tick"]
        if type(tick) is not int or not 1 <= tick <= steps or tick in seen:
            raise ValueError("vaccination ticks must be unique and within the run")
        seen.add(tick)
        vaccinations.append(
            {"tick": tick, "nodes": _nodes(item["nodes"], live, "vaccination nodes")}
        )
    vaccinations.sort(key=lambda item: item["tick"])
    clean = {
        "graph": copy.deepcopy(spec["graph"]),
        "seed": _u64(spec["seed"]),
        "steps": steps,
        "transmission_ppm": spec["transmission_ppm"],
        "recovery_ppm": spec["recovery_ppm"],
        "infected": infected,
        "initial_vaccinated": initially_vaccinated,
        "vaccinations": vaccinations,
    }
    return clean, graph, live


def run(spec):
    spec, graph, live = _spec(spec)
    adjacency = {node: set() for node in sorted(live)}
    for a, b in graph["edges"]:
        adjacency[a].add(b)
        adjacency[b].add(a)
    state = [None] * graph["slots"]
    for node in live:
        state[node] = "S"
    for node in spec["infected"]:
        state[node] = "I"
    for node in spec["initial_vaccinated"]:
        state[node] = "R"
    schedule = {item["tick"]: item["nodes"] for item in spec["vaccinations"]}

    def frame(tick, infections, recoveries, vaccinated):
        return {
            "tick": tick,
            "states": list(state),
            "susceptible": state.count("S"),
            "infectious": state.count("I"),
            "removed": state.count("R"),
            "infections": infections,
            "recoveries": recoveries,
            "vaccinated": vaccinated,
        }

    frames = [frame(0, [], [], [])]
    seed = int(spec["seed"])
    for tick in range(1, spec["steps"] + 1):
        vaccinated = []
        for node in schedule.get(tick, []):
            if state[node] == "S":
                state[node] = "R"
                vaccinated.append(node)
        infectious = {node for node in live if state[node] == "I"}
        infections = []
        for node in sorted(live):
            if state[node] != "S":
                continue
            successful = [
                source
                for source in sorted(adjacency[node] & infectious)
                if abmseed.random_sample(seed, tick - 1, node, source, _DENOMINATOR)
                < spec["transmission_ppm"]
            ]
            if successful:
                infections.append({"node": node, "source": successful[0]})
        recoveries = [
            node
            for node in sorted(infectious)
            if abmseed.random_sample(seed, tick - 1, node, 0, _DENOMINATOR)
            < spec["recovery_ppm"]
        ]
        for item in infections:
            state[item["node"]] = "I"
        for node in recoveries:
            state[node] = "R"
        frames.append(frame(tick, infections, recoveries, vaccinated))
    return wrap(
        {
            "format_version": 1,
            "kind": "network-sir",
            "engine_version": abmseed.__version__,
            "specification": spec,
            "frames": frames,
        }
    )


def check(record):
    payload = verify(record)
    if (
        not isinstance(payload, dict)
        or set(payload)
        != {"format_version", "kind", "engine_version", "specification", "frames"}
        or type(payload["format_version"]) is not int
        or payload["format_version"] != 1
        or payload["kind"] != "network-sir"
    ):
        raise ValueError("invalid SIR record")
    if payload["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(payload["specification"])) != canonical(record):
        raise ValueError("SIR replay differs")
    return payload


def frames(record):
    return check(record)["frames"]


def state_at(record, tick):
    value = check(record)
    if type(tick) is not int or not 0 <= tick < len(value["frames"]):
        raise ValueError("tick is outside the run")
    return value["frames"][tick]


def counts(record):
    return [
        {key: row[key] for key in ("tick", "susceptible", "infectious", "removed")}
        for row in frames(record)
    ]


def infections(record):
    return [
        {"tick": f["tick"], **event}
        for f in frames(record)
        for event in f["infections"]
    ]


def recoveries(record):
    return [
        {"tick": f["tick"], "node": node}
        for f in frames(record)
        for node in f["recoveries"]
    ]


def vaccinations(record):
    return [
        {"tick": f["tick"], "node": node}
        for f in frames(record)
        for node in f["vaccinated"]
    ]


def incidence(record):
    return [
        {"tick": f["tick"], "infections": len(f["infections"])} for f in frames(record)
    ]


def prevalence(record):
    return [{"tick": f["tick"], "infectious": f["infectious"]} for f in frames(record)]


def cumulative_infections(record):
    value = check(record)
    total = len(value["specification"]["infected"])
    rows = []
    for f in value["frames"]:
        total += len(f["infections"])
        rows.append({"tick": f["tick"], "ever_infected": total})
    return rows


def node_trajectory(record, node):
    value = check(record)
    graph = network_snapshot.inspect(value["specification"]["graph"])
    if (
        type(node) is not int
        or not 0 <= node < graph["slots"]
        or node in graph["removed"]
    ):
        raise ValueError("node must be live")
    return [{"tick": f["tick"], "state": f["states"][node]} for f in value["frames"]]


def lineage(record):
    value = check(record)
    initial = [
        {"tick": 0, "node": n, "source": None}
        for n in value["specification"]["infected"]
    ]
    return initial + [
        {"tick": f["tick"], **event}
        for f in value["frames"]
        for event in f["infections"]
    ]


def offspring(record):
    value = check(record)
    graph = network_snapshot.inspect(value["specification"]["graph"])
    deleted = set(graph["removed"])
    result = {i: 0 for i in range(graph["slots"]) if i not in deleted}
    for f in value["frames"]:
        for event in f["infections"]:
            result[event["source"]] += 1
    return [
        {"node": node, "attributed_infections": count} for node, count in result.items()
    ]


def summary(record):
    value = check(record)
    fs = value["frames"]
    spec = value["specification"]
    population = sum(1 for x in fs[0]["states"] if x is not None)
    ever = len(spec["infected"]) + sum(len(f["infections"]) for f in fs)
    peak = max(f["infectious"] for f in fs)
    return {
        "digest": record["digest"],
        "seed": spec["seed"],
        "population": population,
        "ever_infected": ever,
        "infected_fraction": ever / population if population else None,
        "peak_infectious": peak,
        "first_peak_tick": next(f["tick"] for f in fs if f["infectious"] == peak),
        "extinction_tick": next((f["tick"] for f in fs if f["infectious"] == 0), None),
        "initial_vaccinated": len(spec["initial_vaccinated"]),
        "later_vaccinated": sum(len(f["vaccinated"]) for f in fs),
        "final_susceptible": fs[-1]["susceptible"],
        "final_infectious": fs[-1]["infectious"],
        "final_removed": fs[-1]["removed"],
    }


def batch(template, seeds):
    if not isinstance(template, dict) or "seed" in template:
        raise ValueError("template must omit seed")
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be nonempty")
    seeds = [_u64(seed) for seed in seeds]
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    runs = [run({**template, "seed": seed}) for seed in seeds]
    return wrap(
        {
            "format_version": 1,
            "kind": "network-sir-batch",
            "template": copy.deepcopy(template),
            "seeds": seeds,
            "runs": runs,
        }
    )


def check_batch(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "template", "seeds", "runs"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "network-sir-batch"
    ):
        raise ValueError("invalid SIR batch")
    if canonical(batch(value["template"], value["seeds"])) != canonical(record):
        raise ValueError("batch replay differs")
    return value


def batch_summary(record):
    value = check_batch(record)
    rows = [summary(r) for r in value["runs"]]
    return {
        "digest": record["digest"],
        "runs": rows,
        "mean_ever_infected": math.fsum(r["ever_infected"] for r in rows) / len(rows),
        "mean_peak_infectious": math.fsum(r["peak_infectious"] for r in rows)
        / len(rows),
    }


def compare_batches(left, right):
    a, b = check_batch(left), check_batch(right)
    # Compare normalized model specifications: input node lists can be in
    # different orders even when they describe the same initial state.
    left_spec = a["runs"][0]["payload"]["specification"]
    right_spec = b["runs"][0]["payload"]["specification"]
    if a["seeds"] != b["seeds"] or any(
        left_spec[k] != right_spec[k]
        for k in ("graph", "steps", "infected", "initial_vaccinated")
    ):
        raise ValueError(
            "batches need identical graph, seeds, steps and initial states"
        )
    pairs = []
    for seed, x, y in zip(a["seeds"], a["runs"], b["runs"]):
        baseline, treatment = summary(x), summary(y)
        pairs.append(
            {
                "seed": seed,
                "baseline": baseline,
                "treatment": treatment,
                "ever_infected_delta": treatment["ever_infected"]
                - baseline["ever_infected"],
                "peak_delta": treatment["peak_infectious"]
                - baseline["peak_infectious"],
            }
        )
    return {
        "baseline_digest": left["digest"],
        "treatment_digest": right["digest"],
        "pairs": pairs,
        "mean_ever_infected_delta": math.fsum(p["ever_infected_delta"] for p in pairs)
        / len(pairs),
    }


def write_counts(record, output):
    rows = counts(record)
    fields = ("tick", "susceptible", "infectious", "removed")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_infections(record, output):
    rows = lineage(record)
    fields = ("tick", "node", "source")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_states(record, output):
    value = check(record)
    rows = value["frames"]
    fields = ("tick", "node", "state")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for frame in rows:
        for node, state in enumerate(frame["states"]):
            if state is not None:
                writer.writerow({"tick": frame["tick"], "node": node, "state": state})


def main():
    single = {
        "run": run,
        "check": check,
        "frames": frames,
        "counts": counts,
        "infections": infections,
        "recoveries": recoveries,
        "vaccinations": vaccinations,
        "incidence": incidence,
        "prevalence": prevalence,
        "cumulative": cumulative_infections,
        "lineage": lineage,
        "offspring": offspring,
        "summary": summary,
        "check-batch": check_batch,
        "batch-summary": batch_summary,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(single) | {
        "state",
        "node",
        "batch",
        "compare",
        "counts-csv",
        "infections-csv",
        "states-csv",
    }:
        raise SystemExit("usage: python -m tools.experiment.network_sir COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "state":
        result = state_at(data["record"], data["tick"])
    elif command == "node":
        result = node_trajectory(data["record"], data["node"])
    elif command == "batch":
        result = batch(data["template"], data["seeds"])
    elif command == "compare":
        result = compare_batches(data["baseline"], data["treatment"])
    elif command == "counts-csv":
        write_counts(data, sys.stdout)
        return
    elif command == "infections-csv":
        write_infections(data, sys.stdout)
        return
    elif command == "states-csv":
        write_states(data, sys.stdout)
        return
    else:
        result = single[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
