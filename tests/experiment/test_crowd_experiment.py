import copy
import csv
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import crowd_experiment as c
from tools.experiment.digest import wrap


def scenario():
    return {
        "config": {
            "size": [10, 10],
            "radius": 0.25,
            "speed": 1,
            "dt": 1,
            "obstacles": [],
        },
        "people": [{"start": [1, 1], "route": [[4, 1]]}],
        "steps": 5,
    }


class CrowdExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = c.run(scenario())

    def test_state_and_independent_native_execution(self):
        data = json.loads(Path("tests/crowd.json").read_text())
        spec = {**data, "steps": 20}
        record = c.run(spec)
        value = c.check(record)
        model = abmseed.Crowd.from_data(data["config"], data["people"])
        for frame in value["frames"]:
            stats = model.step(0 if frame["tick"] == 0 else 1)
            self.assertEqual(frame["states"], model.snapshot())
            self.assertEqual(
                (frame["active"], frame["exited"], frame["blocked_last_step"]),
                (stats["active"], stats["exited"], stats["blocked_last_step"]),
            )
        self.assertEqual(c.run(spec), record)

    def test_exact_exit_and_trajectory(self):
        self.assertEqual(c.exit_times(self.record), [{"person": 0, "exit_tick": 3}])
        self.assertEqual(c.first_exit(self.record), {"person": 0, "exit_tick": 3})
        self.assertEqual(c.last_exit(self.record), {"person": 0, "exit_tick": 3})
        self.assertEqual(c.completion_tick(self.record), 3)
        self.assertEqual(c.active_ids(self.record, 2), [0])
        self.assertEqual(c.exited_ids(self.record, 3), [0])
        self.assertEqual(c.person_at(self.record, 2, 0)["position"], [3.0, 1.0])
        self.assertEqual(len(c.trajectory(self.record, 0)), 6)
        self.assertEqual(c.distance_to_exit(self.record, 2)[0]["distance"], 1.0)
        self.assertEqual(c.path_lengths(self.record)[0]["distance"], 3.0)
        self.assertEqual(c.progress(self.record, 3)[0]["next_waypoint"], 1)
        self.assertIsNone(c.minimum_clearance(self.record, 0))
        self.assertEqual(c.completion_series(self.record)[3]["exited_fraction"], 1.0)
        self.assertEqual(c.density_series(self.record)[0]["active_per_room_area"], 0.01)
        self.assertEqual(sum(r["new_exits"] for r in c.exit_incidence(self.record)), 1)
        self.assertEqual(c.summary(self.record)["completion_tick"], 3)

    def test_blocked_and_scenario_comparison(self):
        data = scenario()
        data["people"] = [
            {"start": [1, 1], "route": [[4, 1]]},
            {"start": [2, 1], "route": [[4, 1]]},
        ]
        result = c.run(data)
        self.assertGreater(c.peak_blocked(result)["blocked"], 0)
        self.assertAlmostEqual(c.minimum_clearance(result, 0)["clearance"], 0.5)
        self.assertEqual(c.blocked_series(result)[1]["blocked"], 1)
        changed = copy.deepcopy(scenario())
        changed["config"]["speed"] = 2
        other = c.run(changed)
        comparison = c.compare(self.record, other)
        self.assertEqual(c.completion_tick(other), 2)
        self.assertEqual(comparison["frames"][2]["exited_delta"], 1)
        self.assertEqual(comparison["frames"][0]["mean_position_difference"], 0)
        changed["config"]["dt"] = 0.5
        with self.assertRaises(ValueError):
            c.compare(self.record, c.run(changed))

    def test_empty_zero_and_limits(self):
        data = scenario()
        data["people"] = []
        data["steps"] = 0
        empty = c.run(data)
        self.assertEqual(c.completion_tick(empty), 0)
        self.assertEqual(c.summary(empty)["population"], 0)
        self.assertIsNone(c.completion_series(empty)[0]["exited_fraction"])
        self.assertIsNone(c.first_exit(empty))
        self.assertIsNone(c.last_exit(empty))
        for person in (True, -1, 1):
            with self.assertRaises(ValueError):
                c.trajectory(self.record, person)
        for tick in (True, -1, 6):
            with self.assertRaises(ValueError):
                c.state_at(self.record, tick)

    def test_validation_and_tamper(self):
        for key, value in [
            ("steps", True),
            ("steps", -1),
            ("steps", 2**32),
            ("people", "bad"),
        ]:
            bad = copy.deepcopy(scenario())
            bad[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.run(bad)
        for key, value in [
            ("size", [True, 10]),
            ("radius", float("nan")),
            ("speed", 10**400),
            ("obstacles", [[[0, 0]]]),
        ]:
            bad = copy.deepcopy(scenario())
            bad["config"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.run(bad)
        bad = copy.deepcopy(self.record)
        bad["payload"]["frames"][1]["states"][0]["position"][0] = 9
        with self.assertRaises(ValueError):
            c.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            c.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            c.write_positions(bad, output)
        self.assertEqual(output.getvalue(), "")

    def test_csv_and_all_cli(self):
        for func in (c.write_counts, c.write_positions, c.write_exits):
            output = io.StringIO()
            func(self.record, output)
            self.assertTrue(list(csv.DictReader(io.StringIO(output.getvalue()))))
        singles = (
            "check",
            "frames",
            "exit-times",
            "first-exit",
            "last-exit",
            "completion-tick",
            "counts",
            "incidence",
            "blocked",
            "peak-blocked",
            "path-lengths",
            "density",
            "completion",
            "summary",
        )
        calls = {name: self.record for name in singles}
        for name in (
            "state",
            "active",
            "exited",
            "progress",
            "distance-to-exit",
            "clearance",
        ):
            calls[name] = {"record": self.record, "tick": 1}
        calls.update(
            {
                "run": scenario(),
                "person": {"record": self.record, "tick": 1, "person": 0},
                "trajectory": {"record": self.record, "person": 0},
                "compare": {"baseline": self.record, "treatment": self.record},
                "counts-csv": self.record,
                "positions-csv": self.record,
                "exits-csv": self.record,
            }
        )
        self.assertGreaterEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.crowd_experiment",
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
