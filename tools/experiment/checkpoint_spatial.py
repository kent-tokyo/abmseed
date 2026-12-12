"""Spatial analysis of checked Schelling checkpoints.

The model uses an eight-neighbor periodic grid. Comparison distances describe
final positions, not the paths actually travelled by agents.
"""

from collections import deque
import json
import sys

from .checkpoint_compare import compare
from .digest import load_json
from .schelling_checkpoint import restore


def _state(envelope):
    model = restore(envelope)
    cp = envelope["payload"]["checkpoint"]
    return cp, list(model.snapshot()), list(model.agent_positions())


def _neighbors(index, width, height):
    x, y = index % width, index // width
    return sorted(
        ((y + dy) % height) * width + (x + dx) % width
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
        if dx or dy
    )


def _index(x, y, cp):
    if (
        type(x) is not int
        or type(y) is not int
        or not 0 <= x < cp["width"]
        or not 0 <= y < cp["height"]
    ):
        raise ValueError("coordinates must identify an in-bounds cell")
    return y * cp["width"] + x


def _region(cp, rectangle):
    if (
        not isinstance(rectangle, list)
        or len(rectangle) != 4
        or any(type(v) is not int for v in rectangle)
    ):
        raise ValueError("rectangle must contain four integer bounds")
    x0, y0, x1, y1 = rectangle
    if not (0 <= x0 < x1 <= cp["width"] and 0 <= y0 < y1 <= cp["height"]):
        raise ValueError("rectangle must be nonempty and in bounds")
    return x0, y0, x1, y1


def _counts(cells):
    return {
        "vacant": cells.count(0),
        "group_1": cells.count(1),
        "group_2": cells.count(2),
    }


def cell_grid(envelope):
    cp, cells, _ = _state(envelope)
    w = cp["width"]
    return [cells[y * w : (y + 1) * w] for y in range(cp["height"])]


def agents(envelope):
    cp, cells, positions = _state(envelope)
    w = cp["width"]
    return [
        {"id": ident, "attribute": cells[pos], "x": pos % w, "y": pos // w}
        for ident, pos in enumerate(positions)
    ]


def counts(envelope):
    _, cells, _ = _state(envelope)
    return _counts(cells)


def density(envelope):
    cp, _, positions = _state(envelope)
    return len(positions) / (cp["width"] * cp["height"])


def neighbors(envelope, x, y):
    cp, cells, positions = _state(envelope)
    pos = _index(x, y, cp)
    ids = {position: ident for ident, position in enumerate(positions)}
    return [
        {
            "x": n % cp["width"],
            "y": n // cp["width"],
            "attribute": cells[n],
            "agent_id": ids.get(n),
        }
        for n in _neighbors(pos, cp["width"], cp["height"])
    ]


def agent_neighborhoods(envelope):
    cp, cells, positions = _state(envelope)
    result = []
    for ident, pos in enumerate(positions):
        values = [cells[n] for n in _neighbors(pos, cp["width"], cp["height"])]
        same = values.count(cells[pos])
        occupied = sum(value != 0 for value in values)
        result.append(
            {
                "id": ident,
                "same": same,
                "different": occupied - same,
                "occupied": occupied,
                "vacant": 8 - occupied,
                "same_share": same / occupied if occupied else None,
                "unhappy": same * 100 < cp["threshold"] * occupied,
            }
        )
    return result


def isolated_agents(envelope):
    return [r["id"] for r in agent_neighborhoods(envelope) if r["occupied"] == 0]


def unhappy_agents(envelope):
    return [r["id"] for r in agent_neighborhoods(envelope) if r["unhappy"]]


def boundary_agents(envelope):
    return [r["id"] for r in agent_neighborhoods(envelope) if r["different"] > 0]


def contact_counts(envelope):
    cp, cells, _ = _state(envelope)
    counts = {"1_1": 0, "1_2": 0, "2_2": 0}
    for pos, value in enumerate(cells):
        if not value:
            continue
        for other in _neighbors(pos, cp["width"], cp["height"]):
            if other <= pos or not cells[other]:
                continue
            a, b = sorted((value, cells[other]))
            counts[f"{a}_{b}"] += 1
    return counts


def _components(cp, cells, include):
    remaining = {i for i, v in enumerate(cells) if include(v)}
    result = []
    for root in range(len(cells)):
        if root not in remaining:
            continue
        remaining.remove(root)
        queue = deque([root])
        component = []
        while queue:
            pos = queue.popleft()
            component.append(pos)
            for other in _neighbors(pos, cp["width"], cp["height"]):
                if other in remaining and cells[other] == cells[pos]:
                    remaining.remove(other)
                    queue.append(other)
        result.append({"attribute": cells[root], "cells": sorted(component)})
    return result


def group_components(envelope):
    cp, cells, _ = _state(envelope)
    return _components(cp, cells, lambda value: value != 0)


def vacancy_components(envelope):
    cp, cells, _ = _state(envelope)
    return _components(cp, cells, lambda value: value == 0)


def row_profile(envelope):
    cp, cells, _ = _state(envelope)
    w = cp["width"]
    return [
        {"y": y, **_counts(cells[y * w : (y + 1) * w])} for y in range(cp["height"])
    ]


def column_profile(envelope):
    cp, cells, _ = _state(envelope)
    w = cp["width"]
    return [{"x": x, **_counts(cells[x::w])} for x in range(w)]


def region_counts(envelope, rectangle):
    cp, cells, _ = _state(envelope)
    x0, y0, x1, y1 = _region(cp, rectangle)
    selected = [
        cells[y * cp["width"] + x] for y in range(y0, y1) for x in range(x0, x1)
    ]
    return _counts(selected)


def region_agents(envelope, rectangle):
    cp, cells, positions = _state(envelope)
    x0, y0, x1, y1 = _region(cp, rectangle)
    w = cp["width"]
    return [
        {"id": ident, "attribute": cells[pos], "x": pos % w, "y": pos // w}
        for ident, pos in enumerate(positions)
        if x0 <= pos % w < x1 and y0 <= pos // w < y1
    ]


def occupancy_mask(envelope):
    return [[value != 0 for value in row] for row in cell_grid(envelope)]


def attribute_mask(envelope, attribute):
    if type(attribute) is not int or attribute not in (0, 1, 2):
        raise ValueError("attribute must be 0, 1 or 2")
    return [[value == attribute for value in row] for row in cell_grid(envelope)]


def displacement(left, right):
    compare(left, right)
    cp, cells, a = _state(left)
    _, _, b = _state(right)
    w, h = cp["width"], cp["height"]
    result = []
    for ident, (p, q) in enumerate(zip(a, b)):
        x0, y0, x1, y1 = p % w, p // w, q % w, q // w
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        result.append(
            {
                "id": ident,
                "attribute": cells[p],
                "baseline": [x0, y0],
                "treatment": [x1, y1],
                "changed": p != q,
                "toroidal_manhattan": min(dx, w - dx) + min(dy, h - dy),
            }
        )
    return result


def cell_transitions(left, right):
    compare(left, right)
    _, a, _ = _state(left)
    _, b, _ = _state(right)
    matrix = [[0] * 3 for _ in range(3)]
    for x, y in zip(a, b):
        matrix[x][y] += 1
    return matrix


def main():
    single = {
        "grid": cell_grid,
        "agents": agents,
        "counts": counts,
        "density": density,
        "neighborhoods": agent_neighborhoods,
        "isolated": isolated_agents,
        "unhappy": unhappy_agents,
        "boundary": boundary_agents,
        "contacts": contact_counts,
        "groups": group_components,
        "vacancies": vacancy_components,
        "rows": row_profile,
        "columns": column_profile,
        "occupancy-mask": occupancy_mask,
    }
    commands = set(single) | {
        "neighbors",
        "region-counts",
        "region-agents",
        "attribute-mask",
        "displacement",
        "transitions",
    }
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit("usage: python -m tools.experiment.checkpoint_spatial COMMAND")
    data = load_json(sys.stdin)
    command = sys.argv[1]
    if command in single:
        result = single[command](data)
    elif command == "neighbors":
        result = neighbors(data["checkpoint"], data["x"], data["y"])
    elif command == "region-counts":
        result = region_counts(data["checkpoint"], data["rectangle"])
    elif command == "region-agents":
        result = region_agents(data["checkpoint"], data["rectangle"])
    elif command == "attribute-mask":
        result = attribute_mask(data["checkpoint"], data["attribute"])
    elif command == "displacement":
        result = displacement(data["baseline"], data["treatment"])
    else:
        result = cell_transitions(data["baseline"], data["treatment"])
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
