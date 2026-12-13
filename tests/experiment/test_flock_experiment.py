import copy
import csv
import io
import json
import math
import random
import subprocess
import sys
import unittest
from unittest.mock import patch

import abmseed
from tools.experiment import flock_experiment as f
from tools.experiment.digest import wrap


def config():
    return {
        "width": 10.0,
        "height": 10.0,
        "radius": 2.0,
        "separation": 1.0,
        "speed": 1.0,
        "dt": 0.1,
    }


def boids():
    return [
        {"x": 0.0, "y": 0.0, "vx": 1.0, "vy": 0.0},
        {"x": 9.0, "y": 0.0, "vx": 1.0, "vy": 0.0},
        {"x": 5.0, "y": 5.0, "vx": 0.0, "vy": 0.0},
    ]


class FlockExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checkpoint = f.initial(config(), boids())
        cls.record = f.run(cls.checkpoint, [0, 1, 3, 6])

    def test_native_states_and_resume(self):
        value = f.check(self.record)
        model = abmseed.Flock(
            10.0,
            10.0,
            2.0,
            1.0,
            1.0,
            0.1,
            [(0.0, 0.0, 1.0, 0.0), (9.0, 0.0, 1.0, 0.0), (5.0, 5.0, 0.0, 0.0)],
        )
        previous = 0
        for frame in value["frames"]:
            stats = model.step(frame["offset"] - previous)
            previous = frame["offset"]
            self.assertEqual(frame["checkpoint"], model.checkpoint())
            self.assertEqual(frame["polarization"], stats["polarization"])
            self.assertEqual(frame["population"], 3)
        self.assertEqual(
            f.restore(f.final_checkpoint(self.record)).checkpoint(), model.checkpoint()
        )
        extended = f.run(f.final_checkpoint(self.record), [0, 2])
        self.assertEqual(
            f.check(extended)["final"],
            f.run(self.checkpoint, [0, 8])["payload"]["final"],
        )
        self.assertEqual(f.regular_schedule(7, 3), [0, 3, 6, 7])
        self.assertEqual(f.regular_schedule(0, 3), [0])
        self.assertEqual(
            [r["tick"] for r in f.polarization_series(self.record)],
            ["0", "1", "3", "6"],
        )
        self.assertEqual(len(f.agent_trajectory(self.record, 1)), 4)

    def test_periodic_network_analysis(self):
        self.assertEqual(f.neighbors(self.record, 0, 0), [1])
        self.assertEqual(f.neighbor_edges(self.record, 0), [[0, 1]])
        self.assertEqual(
            f.neighbor_counts(self.record, 0),
            [
                {"agent": 0, "neighbors": 1},
                {"agent": 1, "neighbors": 1},
                {"agent": 2, "neighbors": 0},
            ],
        )
        self.assertEqual(
            f.degree_histogram(self.record, 0),
            [{"neighbors": 0, "agents": 1}, {"neighbors": 1, "agents": 2}],
        )
        self.assertEqual(f.components(self.record, 0), [[0, 1], [2]])
        self.assertEqual(f.isolated(self.record, 0), [2])
        self.assertAlmostEqual(f.pair_distance(self.record, 0, 0, 1), 1.0)
        self.assertEqual(
            f.nearest(self.record, 0)[0], {"agent": 0, "nearest": 1, "distance": 1.0}
        )
        self.assertEqual(f.speeds(self.record, 0)[2]["speed"], 0.0)
        self.assertIsNone(f.headings(self.record, 0)[2]["radians"])
        self.assertAlmostEqual(f.headings(self.record, 0)[0]["radians"], 0.0)
        for offset in (0, 1, 3, 6):
            cp = f.snapshot(self.record, offset)["checkpoint"]
            model = abmseed.Flock.from_checkpoint(cp)
            for agent in range(3):
                self.assertEqual(
                    f.neighbors(self.record, offset, agent), model.neighbors(agent)
                )

    def test_neighbor_edges_against_independent_periodic_geometry(self):
        rng = random.Random(19)
        for _ in range(20):
            items = [
                {"x": rng.random() * 10, "y": rng.random() * 10, "vx": 0.0, "vy": 0.0}
                for _ in range(12)
            ]
            record = f.run(f.initial(config(), items), [0])
            expected = []
            for i, a in enumerate(items):
                for j in range(i + 1, len(items)):
                    b = items[j]
                    dx = abs(a["x"] - b["x"])
                    dy = abs(a["y"] - b["y"])
                    if math.hypot(min(dx, 10 - dx), min(dy, 10 - dy)) <= 2:
                        expected.append([i, j])
            self.assertEqual(f.neighbor_edges(record, 0), expected)

    def test_boundary_asymmetry_is_symmetrized_for_network_analysis(self):
        class AsymmetricNativeModel:
            def snapshot(self):
                return [None, None]

            def neighbors(self, agent):
                return [1] if agent == 0 else []

        with patch.object(f, "_model_at", return_value=AsymmetricNativeModel()):
            self.assertEqual(f.neighbor_edges(self.record, 0), [[0, 1]])
            self.assertEqual(
                f.neighbor_counts(self.record, 0),
                [{"agent": 0, "neighbors": 1}, {"agent": 1, "neighbors": 1}],
            )
            self.assertEqual(f.components(self.record, 0), [[0, 1]])
            self.assertEqual(f.isolated(self.record, 0), [])

    def test_fork_comparison_and_displacement(self):
        alternative = {**config(), "radius": 4.0, "separation": 1.5}
        forked = f.fork(self.checkpoint, alternative)
        other = f.run(forked, [0, 1, 3, 6])
        comparison = f.compare(self.record, other)
        self.assertEqual(comparison["frames"][0]["mean_minimum_image_distance"], 0.0)
        self.assertTrue(
            any(
                row["mean_minimum_image_distance"] > 0
                for row in comparison["frames"][1:]
            )
        )
        rows = f.displacement(self.record)
        self.assertEqual(len(rows), 3)
        space = abmseed.PeriodicSpace2D(10, 10)
        for row in rows:
            self.assertEqual(
                row["minimum_image_distance"],
                space.distance(row["initial"], row["final"]),
            )
        with self.assertRaises(ValueError):
            f.compare(self.record, f.run(forked, [0, 2]))
        different = f.initial(config(), boids()[:2])
        with self.assertRaises(ValueError):
            f.compare(self.record, f.run(different, [0, 1, 3, 6]))

    def test_empty_and_one_agent(self):
        empty = f.run(f.initial(config(), []), [0, 1])
        self.assertEqual(f.components(empty, 0), [])
        self.assertEqual(f.nearest(empty, 0), [])
        self.assertIsNone(
            f.compare(empty, empty)["frames"][0]["mean_minimum_image_distance"]
        )
        one = f.run(f.initial(config(), boids()[:1]), [0])
        self.assertEqual(
            f.nearest(one, 0), [{"agent": 0, "nearest": None, "distance": None}]
        )

    def test_validation_integrity_and_large_tick(self):
        for change in ({"radius": True}, {"radius": float("nan")}, {"width": -1}):
            with self.assertRaises(ValueError):
                f.initial({**config(), **change}, boids())
        bad_boids = boids()
        bad_boids[0]["x"] = True
        with self.assertRaises(ValueError):
            f.initial(config(), bad_boids)
        for offsets in ([], [1], [False], [0, 0], [0, -1], [0, 2, 1], [0, 2**32]):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                f.run(self.checkpoint, offsets)
        for agent in (True, -1, 3):
            with self.assertRaises(ValueError):
                f.neighbors(self.record, 0, agent)
        with self.assertRaises(ValueError):
            f.snapshot(self.record, 2)
        corrupted = copy.deepcopy(self.record)
        corrupted["payload"]["frames"][0]["polarization"] = 0.5
        with self.assertRaises(ValueError):
            f.check(corrupted)
        with self.assertRaisesRegex(ValueError, "replay"):
            f.check(wrap(corrupted["payload"]))
        out = io.StringIO()
        with self.assertRaises(ValueError):
            f.write_agents(corrupted, out)
        self.assertEqual(out.getvalue(), "")
        cp = copy.deepcopy(self.checkpoint["payload"])
        cp["checkpoint"]["tick"] = str(2**53 + 1)
        self.assertEqual(f.frames(f.run(wrap(cp), [0, 2]))[-1]["tick"], str(2**53 + 3))
        cp["checkpoint"]["tick"] = str(2**64 - 1)
        with self.assertRaises(ValueError):
            f.run(wrap(cp), [0, 1])

    def test_csv_and_cli(self):
        out = io.StringIO()
        f.write_series(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 4)
        out = io.StringIO()
        f.write_agents(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 12)
        arg = {"record": self.record, "offset": 0}
        singles = ("check", "final", "frames", "polarization", "displacement")
        calls = {cmd: self.record for cmd in singles}
        for cmd in (
            "snapshot",
            "edges",
            "degrees",
            "degree-histogram",
            "components",
            "isolated",
            "nearest",
            "speeds",
            "headings",
        ):
            calls[cmd] = arg
        calls.update(
            {
                "initial": {"config": config(), "boids": boids()},
                "fork": {"checkpoint": self.checkpoint, "config": config()},
                "schedule": {"steps": 3, "interval": 2},
                "run": {"checkpoint": self.checkpoint, "offsets": [0, 1]},
                "agent": {"record": self.record, "agent": 0},
                "neighbors": {**arg, "agent": 0},
                "distance": {**arg, "a": 0, "b": 1},
                "compare": {"baseline": self.record, "treatment": self.record},
                "series-csv": self.record,
                "agents-csv": self.record,
            }
        )
        self.assertGreaterEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.flock_experiment",
                        command,
                    ],
                    input=json.dumps(data),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if command.endswith("csv"):
                    self.assertTrue(list(csv.DictReader(io.StringIO(proc.stdout))))
                else:
                    json.loads(proc.stdout)


if __name__ == "__main__":
    unittest.main()
