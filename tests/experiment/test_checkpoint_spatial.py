import copy
import itertools
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import checkpoint_spatial as s
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import capture, create, advance


def checkpoint(width, height, cells, threshold=50):
    return capture(abmseed.Schelling.from_cells(width, height, cells, threshold, 7))


class CheckpointSpatialTests(unittest.TestCase):
    def test_grid_counts_masks_and_profiles(self):
        cp = checkpoint(3, 3, [1, 0, 2, 0, 1, 0, 2, 0, 0])
        self.assertEqual(s.cell_grid(cp), [[1, 0, 2], [0, 1, 0], [2, 0, 0]])
        self.assertEqual(s.counts(cp), {"vacant": 5, "group_1": 2, "group_2": 2})
        self.assertEqual(s.density(cp), 4 / 9)
        self.assertEqual(
            s.occupancy_mask(cp),
            [[True, False, True], [False, True, False], [True, False, False]],
        )
        self.assertEqual(
            s.attribute_mask(cp, 2),
            [[False, False, True], [False, False, False], [True, False, False]],
        )
        self.assertEqual(
            s.row_profile(cp)[0], {"y": 0, "vacant": 1, "group_1": 1, "group_2": 1}
        )
        self.assertEqual(
            s.column_profile(cp)[0], {"x": 0, "vacant": 1, "group_1": 1, "group_2": 1}
        )
        self.assertEqual(
            s.region_counts(cp, [0, 0, 2, 2]), {"vacant": 2, "group_1": 2, "group_2": 0}
        )
        self.assertEqual([r["id"] for r in s.region_agents(cp, [0, 0, 2, 2])], [0, 2])
        self.assertEqual(len(s.agents(cp)), 4)
        for rectangle in (
            [0, 0, 0, 1],
            [0, 0, 4, 1],
            [False, 0, 1, 1],
            [-1, 0, 1, 1],
            "0001",
        ):
            with self.assertRaises(ValueError):
                s.region_counts(cp, rectangle)
        for attribute in (True, 3, -1, "1"):
            with self.assertRaises(ValueError):
                s.attribute_mask(cp, attribute)

    def test_periodic_neighbors_and_components(self):
        cells = [1, 0, 2, 0, 1, 0, 2, 0, 0]
        cp = checkpoint(3, 3, cells, 50)
        self.assertEqual(len(s.neighbors(cp, 0, 0)), 8)
        self.assertEqual(
            {(r["x"], r["y"]) for r in s.neighbors(cp, 0, 0)},
            {(x, y) for x in range(3) for y in range(3)} - {(0, 0)},
        )
        self.assertEqual(s.unhappy_agents(cp), [0, 1, 2, 3])
        self.assertEqual(s.boundary_agents(cp), [0, 1, 2, 3])
        self.assertEqual(s.isolated_agents(cp), [])
        self.assertEqual(s.contact_counts(cp), {"1_1": 1, "1_2": 4, "2_2": 1})
        self.assertEqual(
            s.group_components(cp),
            [{"attribute": 1, "cells": [0, 4]}, {"attribute": 2, "cells": [2, 6]}],
        )
        self.assertEqual(
            s.vacancy_components(cp), [{"attribute": 0, "cells": [1, 3, 5, 7, 8]}]
        )
        self.assertEqual(s.isolated_agents(checkpoint(5, 5, [1] + [0] * 24)), [0])
        for xy in ((True, 0), (-1, 0), (0, 3)):
            with self.assertRaises(ValueError):
                s.neighbors(cp, *xy)

    def test_comparison(self):
        left = checkpoint(3, 3, [1, 0, 0, 0, 2, 0, 0, 0, 0])
        cp = copy.deepcopy(left["payload"])
        cp["checkpoint"]["cells"] = [0, 0, 1, 0, 0, 0, 0, 0, 2]
        cp["checkpoint"]["positions"] = [2, 8]
        right = wrap(cp)
        rows = s.displacement(left, right)
        self.assertEqual(
            [(r["id"], r["toroidal_manhattan"]) for r in rows], [(0, 1), (1, 2)]
        )
        self.assertEqual(
            s.cell_transitions(left, right), [[5, 1, 1], [1, 0, 0], [1, 0, 0]]
        )
        self.assertTrue(all(r["changed"] for r in rows))
        different_tick = advance(right, 1)["checkpoint"]
        with self.assertRaises(ValueError):
            s.displacement(left, different_tick)
        broken = copy.deepcopy(left)
        broken["payload"]["checkpoint"]["cells"][0] = 0
        with self.assertRaises(ValueError):
            s.counts(broken)

    def test_neighborhood_agrees_with_native_engine(self):
        for seed in range(30):
            for threshold in (0, 25, 50, 100):
                cp = advance(create(7, 8, 70, threshold, seed), 3)["checkpoint"]
                model = abmseed.Schelling.from_checkpoint(cp["payload"]["checkpoint"])
                stats = model.step(0)
                rows = s.agent_neighborhoods(cp)
                shares = [r["same_share"] for r in rows if r["same_share"] is not None]
                self.assertEqual(
                    sum(r["unhappy"] for r in rows), stats["unhappy_count"]
                )
                self.assertAlmostEqual(
                    sum(shares) / len(shares), stats["same_neighbor_share"]
                )
                self.assertEqual(len(s.unhappy_agents(cp)), stats["unhappy_count"])
                self.assertEqual(sum(s.counts(cp).values()), 56)

    def test_exhaustive_three_by_three_contact_counts(self):
        for cells in itertools.product(range(3), repeat=9):
            expected = {"1_1": 0, "1_2": 0, "2_2": 0}
            for i in range(9):
                for j in range(i + 1, 9):
                    if cells[i] and cells[j]:
                        x, y = sorted((cells[i], cells[j]))
                        expected[f"{x}_{y}"] += 1
            actual = s.contact_counts(checkpoint(3, 3, list(cells)))
            self.assertEqual(actual, expected)

    def test_cli_all_twenty_commands(self):
        cp = checkpoint(3, 3, [1, 0, 2, 0, 1, 0, 2, 0, 0])
        singles = (
            "grid",
            "agents",
            "counts",
            "density",
            "neighborhoods",
            "isolated",
            "unhappy",
            "boundary",
            "contacts",
            "groups",
            "vacancies",
            "rows",
            "columns",
            "occupancy-mask",
        )
        calls = {command: cp for command in singles}
        calls.update(
            {
                "neighbors": {"checkpoint": cp, "x": 0, "y": 0},
                "region-counts": {"checkpoint": cp, "rectangle": [0, 0, 2, 2]},
                "region-agents": {"checkpoint": cp, "rectangle": [0, 0, 2, 2]},
                "attribute-mask": {"checkpoint": cp, "attribute": 1},
                "displacement": {"baseline": cp, "treatment": cp},
                "transitions": {"baseline": cp, "treatment": cp},
            }
        )
        self.assertEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.checkpoint_spatial",
                        command,
                    ],
                    input=json.dumps(data),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                json.loads(proc.stdout)


if __name__ == "__main__":
    unittest.main()
