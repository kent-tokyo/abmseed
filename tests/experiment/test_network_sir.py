import copy
import csv
import io
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import network_sir as sir, network_snapshot as ns
from tools.experiment.digest import wrap


def spec():
    return {
        "graph": ns.create(False, 5, [4], [[0, 1], [0, 2], [1, 2], [2, 3]]),
        "seed": 17,
        "steps": 3,
        "transmission_ppm": 1_000_000,
        "recovery_ppm": 1_000_000,
        "infected": [1, 0],
        "initial_vaccinated": [],
        "vaccinations": [],
    }


def template():
    return {k: v for k, v in spec().items() if k != "seed"}


class NetworkSIRTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = sir.run(spec())
        cls.batch = sir.batch(template(), [17, 18])

    def test_synchronous_spread_and_lineage(self):
        fs = sir.frames(self.record)
        self.assertEqual(fs[0]["states"], ["I", "I", "S", "S", None])
        self.assertEqual(fs[1]["states"], ["R", "R", "I", "S", None])
        self.assertEqual(fs[1]["infections"], [{"node": 2, "source": 0}])
        self.assertEqual(fs[1]["recoveries"], [0, 1])
        self.assertEqual(fs[2]["states"], ["R", "R", "R", "I", None])
        self.assertEqual(fs[2]["infections"], [{"node": 3, "source": 2}])
        self.assertEqual(fs[3]["states"], ["R", "R", "R", "R", None])
        self.assertEqual(
            sir.lineage(self.record),
            [
                {"tick": 0, "node": 0, "source": None},
                {"tick": 0, "node": 1, "source": None},
                {"tick": 1, "node": 2, "source": 0},
                {"tick": 2, "node": 3, "source": 2},
            ],
        )
        self.assertEqual(
            sir.offspring(self.record),
            [
                {"node": 0, "attributed_infections": 1},
                {"node": 1, "attributed_infections": 0},
                {"node": 2, "attributed_infections": 1},
                {"node": 3, "attributed_infections": 0},
            ],
        )
        summary = sir.summary(self.record)
        self.assertEqual(
            (
                summary["ever_infected"],
                summary["peak_infectious"],
                summary["extinction_tick"],
            ),
            (4, 2, 3),
        )
        self.assertEqual(summary["infected_fraction"], 1)
        self.assertEqual(
            sir.node_trajectory(self.record, 3),
            [
                {"tick": 0, "state": "S"},
                {"tick": 1, "state": "S"},
                {"tick": 2, "state": "I"},
                {"tick": 3, "state": "R"},
            ],
        )
        self.assertEqual(sir.cumulative_infections(self.record)[-1]["ever_infected"], 4)
        self.assertEqual(sir.state_at(self.record, 1), fs[1])
        for row in sir.counts(self.record):
            self.assertEqual(row["susceptible"] + row["infectious"] + row["removed"], 4)

    def test_vaccination_and_zero_rates(self):
        data = spec()
        data["vaccinations"] = [{"tick": 1, "nodes": [0, 2]}]
        result = sir.run(data)
        self.assertEqual(sir.vaccinations(result), [{"tick": 1, "node": 2}])
        self.assertEqual(sir.summary(result)["ever_infected"], 2)
        self.assertEqual(sir.summary(result)["later_vaccinated"], 1)
        data = spec()
        data.update(
            {"transmission_ppm": 0, "recovery_ppm": 0, "initial_vaccinated": [3]}
        )
        result = sir.run(data)
        self.assertEqual(sir.infections(result), [])
        self.assertEqual(sir.recoveries(result), [])
        self.assertEqual(
            sir.prevalence(result), [{"tick": i, "infectious": 2} for i in range(4)]
        )
        self.assertIsNone(sir.summary(result)["extinction_tick"])

    def test_against_reference_per_edge_draws(self):
        for seed in range(20):
            data = spec()
            data.update(
                {
                    "seed": seed,
                    "transmission_ppm": 400_000,
                    "recovery_ppm": 350_000,
                    "steps": 1,
                }
            )
            frame = sir.state_at(sir.run(data), 1)
            successes = [
                source
                for source in (0, 1)
                if abmseed.random_sample(seed, 0, 2, source, 1_000_000) < 400_000
            ]
            expected_infections = (
                [{"node": 2, "source": min(successes)}] if successes else []
            )
            expected_recoveries = [
                node
                for node in (0, 1)
                if abmseed.random_sample(seed, 0, node, 0, 1_000_000) < 350_000
            ]
            self.assertEqual(frame["infections"], expected_infections)
            self.assertEqual(frame["recoveries"], expected_recoveries)
            self.assertEqual(sir.run(data), sir.run(data))

    def test_empty_and_batch_comparison(self):
        empty = spec()
        empty.update({"graph": ns.create(False, 0, [], []), "infected": [], "steps": 0})
        result = sir.run(empty)
        self.assertIsNone(sir.summary(result)["infected_fraction"])
        self.assertEqual(sir.summary(result)["extinction_tick"], 0)
        self.assertEqual(sir.check_batch(self.batch)["seeds"], ["17", "18"])
        alt = {**template(), "transmission_ppm": 0}
        other = sir.batch(alt, [17, 18])
        comparison = sir.compare_batches(self.batch, other)
        self.assertEqual(comparison["mean_ever_infected_delta"], -2)
        self.assertEqual(sir.batch_summary(self.batch)["mean_ever_infected"], 4)
        with self.assertRaises(ValueError):
            sir.compare_batches(self.batch, sir.batch(alt, [18, 17]))
        with self.assertRaises(ValueError):
            sir.batch(template(), [17, "17"])

    def test_validation_and_integrity(self):
        for key, value in [
            ("seed", True),
            ("seed", "01"),
            ("steps", True),
            ("steps", -1),
            ("transmission_ppm", 1000001),
            ("recovery_ppm", True),
            ("infected", [4]),
            ("infected", [0, 0]),
            ("initial_vaccinated", [0]),
            ("vaccinations", [{"tick": 0, "nodes": [2]}]),
            ("vaccinations", [{"tick": 1, "nodes": [True]}]),
        ]:
            data = copy.deepcopy(spec())
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                sir.run(data)
        data = spec()
        data["graph"] = ns.create(True, 2, [], [[0, 1]])
        with self.assertRaises(ValueError):
            sir.run(data)
        for node in (True, 4, -1):
            with self.assertRaises(ValueError):
                sir.node_trajectory(self.record, node)
        for tick in (True, -1, 4):
            with self.assertRaises(ValueError):
                sir.state_at(self.record, tick)
        bad = copy.deepcopy(self.record)
        bad["payload"]["frames"][1]["states"][2] = "S"
        with self.assertRaises(ValueError):
            sir.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            sir.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            sir.write_counts(bad, output)
        self.assertEqual(output.getvalue(), "")

    def test_csv_and_all_cli(self):
        for func in (sir.write_counts, sir.write_infections, sir.write_states):
            output = io.StringIO()
            func(self.record, output)
            self.assertTrue(list(csv.DictReader(io.StringIO(output.getvalue()))))
        single = (
            "check",
            "frames",
            "counts",
            "infections",
            "recoveries",
            "vaccinations",
            "incidence",
            "prevalence",
            "cumulative",
            "lineage",
            "offspring",
            "summary",
        )
        calls = {command: self.record for command in single}
        calls.update(
            {
                "run": spec(),
                "state": {"record": self.record, "tick": 1},
                "node": {"record": self.record, "node": 0},
                "batch": {"template": template(), "seeds": [17, 18]},
                "check-batch": self.batch,
                "batch-summary": self.batch,
                "compare": {"baseline": self.batch, "treatment": self.batch},
                "counts-csv": self.record,
                "infections-csv": self.record,
                "states-csv": self.record,
            }
        )
        self.assertGreaterEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [sys.executable, "-m", "tools.experiment.network_sir", command],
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
