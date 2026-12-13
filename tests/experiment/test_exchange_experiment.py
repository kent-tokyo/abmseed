import copy
import csv
import io
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import exchange_experiment as e
from tools.experiment.digest import wrap


def initial():
    return e.initial(10, 1, 17)


class ExchangeExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checkpoint = initial()
        cls.record = e.run(cls.checkpoint, [0, 1, 3, 6])

    def test_engine_replay_and_resume(self):
        value = e.check(self.record)
        model = abmseed.Exchange(10, 1, 17)
        previous = 0
        for frame in value["frames"]:
            stats = model.step(frame["offset"] - previous)
            previous = frame["offset"]
            self.assertEqual(frame["balances"], model.balances())
            self.assertEqual(frame["gini"], stats["gini"])
            self.assertEqual(sum(frame["balances"]), 100)
            self.assertEqual(frame["empty"], frame["balances"].count(0))
        final = e.restore(e.final_checkpoint(self.record))
        self.assertEqual(final.checkpoint(), model.checkpoint())
        extended = e.run(e.final_checkpoint(self.record), [0, 2])
        self.assertEqual(
            e.check(extended)["final"],
            e.run(self.checkpoint, [0, 8])["payload"]["final"],
        )
        self.assertEqual(e.regular_schedule(7, 3), [0, 3, 6, 7])
        self.assertEqual(e.regular_schedule(0, 2), [0])
        self.assertEqual(
            [x["tick"] for x in e.gini_series(self.record)], ["0", "1", "3", "6"]
        )
        self.assertEqual(len(e.empty_series(self.record)), 4)
        self.assertEqual(len(e.agent_trajectory(self.record, 2)), 4)

    def test_inequality_analysis_independent_calculation(self):
        cp = copy.deepcopy(e.initial(5, 1, 3)["payload"])
        cp["checkpoint"]["balances"] = [0, 0, 10, 10, 30]
        record = e.run(wrap(cp), [0])
        self.assertEqual(
            e.histogram(record, 0),
            [
                {"balance": 0, "agents": 2},
                {"balance": 10, "agents": 2},
                {"balance": 30, "agents": 1},
            ],
        )
        self.assertEqual(
            [r["rank"] for r in e.ranks(record, 0)], [1.5, 1.5, 3.5, 3.5, 5]
        )
        self.assertEqual(e.quantile(record, 0, 0.5), 10)
        self.assertEqual(e.quantile(record, 0, 0.25), 0)
        self.assertEqual(e.quantile(record, 0, 1), 30)
        self.assertEqual(e.top_share(record, 0, 1), 0.6)
        self.assertEqual(e.bottom_share(record, 0, 2), 0)
        self.assertEqual(e.top_share(record, 0, 0), 0)
        self.assertEqual(e.below(record, 0, 10), [0, 1])
        curve = e.lorenz_curve(record, 0)
        self.assertEqual(curve[-1]["wealth"], "50")
        area = sum(
            (a["wealth_share"] + b["wealth_share"])
            * (b["population_share"] - a["population_share"])
            / 2
            for a, b in zip(curve, curve[1:])
        )
        self.assertAlmostEqual(1 - 2 * area, e.snapshot(record, 0)["gini"])
        values = [0, 0, 10, 10, 30]
        direct = sum(abs(a - b) for a in values for b in values) / (
            2 * len(values) * sum(values)
        )
        self.assertAlmostEqual(direct, e.snapshot(record, 0)["gini"])

    def test_fork_and_comparison(self):
        other = e.fork(self.checkpoint, 11)
        treatment = e.run(other, [0, 1, 3, 6])
        result = e.compare(self.record, treatment)
        self.assertEqual(result["frames"][0]["different_agents"], 0)
        self.assertTrue(any(r["different_agents"] for r in result["frames"][1:]))
        changes = e.net_changes(self.record)
        self.assertEqual(sum(r["net_change"] for r in changes), 0)
        self.assertEqual(len(changes), 10)
        different_seed = e.run(e.initial(10, 1, 18), [0, 1, 3, 6])
        with self.assertRaises(ValueError):
            e.compare(self.record, different_seed)
        with self.assertRaises(ValueError):
            e.compare(self.record, e.run(other, [0, 2]))

    def test_validation_and_tampering(self):
        for population, minimum, seed in [
            (True, 1, 1),
            (1, 1, 1),
            (10, 0, 1),
            (10, True, 1),
            (10, 1, "01"),
            (10, 1, 2**64),
        ]:
            with self.subTest(
                population=population, minimum=minimum, seed=seed
            ), self.assertRaises(ValueError):
                e.initial(population, minimum, seed)
        for offsets in ([], [1], [False], [0, 0], [0, -1], [0, 2, 1], [0, 2**32]):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                e.run(self.checkpoint, offsets)
        with self.assertRaises(ValueError):
            e.regular_schedule(1, True)
        with self.assertRaises(ValueError):
            e.snapshot(self.record, 2)
        with self.assertRaises(ValueError):
            e.agent_trajectory(self.record, True)
        with self.assertRaises(ValueError):
            e.quantile(self.record, 0, float("nan"))
        with self.assertRaises(ValueError):
            e.top_share(self.record, 0, True)
        with self.assertRaises(ValueError):
            e.fork(self.checkpoint, 0)
        bad = copy.deepcopy(self.record)
        bad["payload"]["frames"][0]["gini"] = 0.5
        with self.assertRaises(ValueError):
            e.check(bad)
        with self.assertRaisesRegex(ValueError, "replay"):
            e.check(wrap(bad["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            e.write_agents(bad, output)
        self.assertEqual(output.getvalue(), "")

    def test_large_ticks_and_u64(self):
        cp = copy.deepcopy(self.checkpoint["payload"])
        cp["checkpoint"]["tick"] = str(2**53 + 1)
        record = e.run(wrap(cp), [0, 2])
        self.assertEqual(e.frames(record)[-1]["tick"], str(2**53 + 3))
        cp["checkpoint"]["tick"] = str(2**64 - 1)
        with self.assertRaises(ValueError):
            e.run(wrap(cp), [0, 1])
        with self.assertRaises(ValueError):
            e.restore(wrap({**cp, "checkpoint": {**cp["checkpoint"], "seed": "017"}}))

    def test_csv_and_cli(self):
        out = io.StringIO()
        e.write_series(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 4)
        out = io.StringIO()
        e.write_agents(self.record, out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))), 40)
        record_arg = {"record": self.record, "offset": 3}
        calls = {
            "initial": {"population": 10, "minimum": 1, "seed": 17},
            "fork": {"checkpoint": self.checkpoint, "minimum": 2},
            "schedule": {"steps": 7, "interval": 3},
            "run": {"checkpoint": self.checkpoint, "offsets": [0, 1]},
            "check": self.record,
            "final": self.record,
            "frames": self.record,
            "gini": self.record,
            "empty": self.record,
            "net-changes": self.record,
            "snapshot": record_arg,
            "histogram": record_arg,
            "ranks": record_arg,
            "lorenz": record_arg,
            "agent": {"record": self.record, "agent": 0},
            "quantile": {**record_arg, "probability": 0.5},
            "top-share": {**record_arg, "count": 1},
            "bottom-share": {**record_arg, "count": 1},
            "below": {**record_arg, "limit": 10},
            "compare": {"baseline": self.record, "treatment": self.record},
            "series-csv": self.record,
            "agents-csv": self.record,
        }
        self.assertGreaterEqual(len(calls), 20)
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.exchange_experiment",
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
