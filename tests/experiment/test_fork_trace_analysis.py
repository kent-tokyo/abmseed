import copy
import csv
import io
import json
import subprocess
import sys
import unittest

from tools.experiment import (
    checkpoint_divergence,
    checkpoint_fork_record,
    fork_trace_analysis as t,
)
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import advance, create


def fork(threshold=80, density=80):
    original = advance(create(8, 8, density, 30, 17), 2)["checkpoint"]
    return checkpoint_fork_record.create(original, threshold)


class ForkTraceAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fork = fork()
        cls.trace = t.create(cls.fork, 4)

    def test_trace_replay_and_final_states(self):
        data = t.check(self.trace)
        self.assertEqual([f["tick"] for f in data["frames"]], ["3", "4", "5", "6"])
        original = self.fork["payload"]["original"]
        branch = self.fork["payload"]["branch"]
        final = t.final_states(self.trace)
        self.assertEqual(final["baseline"], advance(original, 4)["checkpoint"])
        self.assertEqual(final["treatment"], advance(branch, 4)["checkpoint"])
        result = checkpoint_divergence.find(original, branch, 4)
        for key, actual in [
            ("first_decision", t.first_decision(self.trace)),
            ("first_movement", t.first_movement(self.trace)),
        ]:
            reference = result[key]
            if reference is None:
                self.assertIsNone(actual)
            else:
                self.assertEqual(
                    actual,
                    {
                        "tick": str(reference["tick"]),
                        "baseline": reference["baseline"],
                        "treatment": reference["treatment"],
                    },
                )

    def test_tampering_and_input_validation(self):
        bad = copy.deepcopy(self.trace)
        bad["payload"]["frames"][0]["pairs"][0]["baseline"]["same"] += 1
        with self.assertRaises(ValueError):
            t.check(bad)
        bad = wrap(bad["payload"])
        with self.assertRaisesRegex(ValueError, "replay"):
            t.check(bad)
        for steps in (True, -1, 1.5, 2**32):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                t.create(self.fork, steps)
        for agent in (True, -1, 9999):
            with self.assertRaises(ValueError):
                t.agent_timeline(self.trace, agent)
        for tick in (True, 3, "03", "-1", str(2**64), "2"):
            with self.subTest(tick=tick), self.assertRaises(ValueError):
                t.tick_decisions(self.trace, tick)
        with self.assertRaises(ValueError):
            t.origin_heatmap(self.trace, "other")
        output = io.StringIO()
        with self.assertRaises(ValueError):
            t.write_csv(bad, output)
        self.assertEqual(output.getvalue(), "")

    def test_selection_and_summaries(self):
        rows = t._rows(self.trace)
        self.assertGreater(len(t.differences(self.trace)), 0)
        for function, key in [
            (t.happiness_differences, "unhappy"),
            (t.proposal_differences, "target"),
            (t.movement_differences, "moved"),
            (t.position_differences, "from"),
            (t.same_count_differences, "same"),
            (t.occupied_count_differences, "occupied"),
        ]:
            self.assertEqual(
                function(self.trace),
                [r for r in rows if r["baseline"][key] != r["treatment"][key]],
            )
        frame = t.tick_decisions(self.trace, "3")
        self.assertEqual(frame["tick"], "3")
        timeline = t.agent_timeline(self.trace, 0)
        self.assertEqual(len(timeline), 4)
        self.assertEqual(timeline[0]["baseline"], frame["pairs"][0]["baseline"])
        agents = t.agent_summary(self.trace)
        ticks = t.tick_summary(self.trace)
        self.assertEqual(
            sum(a["decision_differences"] for a in agents),
            len(t.differences(self.trace)),
        )
        self.assertEqual(
            sum(a["baseline_moves"] for a in agents),
            sum(r["baseline_moves"] for r in ticks),
        )
        self.assertEqual(
            sum(a["treatment_moves"] for a in agents),
            sum(r["treatment_moves"] for r in ticks),
        )

    def test_collisions_and_heatmaps(self):
        data = t.check(self.trace)
        for row in t.collisions(self.trace):
            frame = next(f for f in data["frames"] if f["tick"] == row["tick"])
            decisions = [
                p[row["side"]]
                for p in frame["pairs"]
                if p[row["side"]]["target"] == row["target"]
            ]
            self.assertEqual(len(decisions), row["proposals"])
            self.assertEqual(sum(d["moved"] for d in decisions), 1)
        for side in ("baseline", "treatment"):
            decisions = [p[side] for f in data["frames"] for p in f["pairs"]]
            total = lambda matrix: sum(map(sum, matrix))
            self.assertEqual(total(t.origin_heatmap(self.trace, side)), len(decisions))
            self.assertEqual(
                total(t.proposal_heatmap(self.trace, side)),
                sum(d["target"] is not None for d in decisions),
            )
            self.assertEqual(
                total(t.arrival_heatmap(self.trace, side)),
                sum(d["moved"] for d in decisions),
            )

    def test_large_tick_precision_and_overflow(self):
        original = copy.deepcopy(self.fork["payload"]["original"]["payload"])
        original["checkpoint"]["tick"] = str(2**53 + 1)
        fork_record = checkpoint_fork_record.create(wrap(original), 80)
        trace = t.create(fork_record, 2)
        self.assertEqual(
            [f["tick"] for f in t.check(trace)["frames"]],
            [str(2**53 + 2), str(2**53 + 3)],
        )
        original["checkpoint"]["tick"] = str(2**64 - 1)
        fork_record = checkpoint_fork_record.create(wrap(original), 80)
        with self.assertRaises(ValueError):
            t.create(fork_record, 1)

    def test_empty_equal_and_csv(self):
        empty = t.create(fork(density=0), 2)
        self.assertEqual(t.differences(empty), [])
        self.assertEqual(t.tick_summary(empty)[0]["baseline_moves"], 0)
        zero = t.create(self.fork, 0)
        self.assertIsNone(t.first_decision(zero))
        self.assertIsNone(t.first_movement(zero))
        self.assertEqual(t.tick_summary(zero), [])
        equal = t.create(fork(threshold=30), 3)
        self.assertEqual(t.differences(equal), [])
        output = io.StringIO()
        t.write_csv(self.trace, output)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        self.assertEqual(len(rows), len(t._rows(self.trace)))
        self.assertEqual(rows[0]["tick"], "3")

    def test_cli_commands(self):
        singles = (
            "check",
            "differences",
            "first-decision",
            "first-movement",
            "happiness-differences",
            "proposal-differences",
            "movement-differences",
            "position-differences",
            "same-differences",
            "occupied-differences",
            "agent-summary",
            "tick-summary",
            "collisions",
            "final",
        )
        calls = {command: self.trace for command in singles}
        calls.update(
            {
                "create": {"fork_record": self.fork, "steps": 1},
                "agent": {"trace": self.trace, "agent_id": 0},
                "tick": {"trace": self.trace, "tick": "3"},
                "origin-heatmap": {"trace": self.trace, "side": "baseline"},
                "proposal-heatmap": {"trace": self.trace, "side": "baseline"},
                "arrival-heatmap": {"trace": self.trace, "side": "treatment"},
            }
        )
        for command, data in calls.items():
            with self.subTest(command=command):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.fork_trace_analysis",
                        command,
                    ],
                    input=json.dumps(data),
                    text=True,
                    capture_output=True,
                    check=True,
                )
                json.loads(result.stdout)
        result = subprocess.run(
            [sys.executable, "-m", "tools.experiment.fork_trace_analysis", "csv"],
            input=json.dumps(self.trace),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertTrue(result.stdout.startswith("tick,agent_id,"))


if __name__ == "__main__":
    unittest.main()
