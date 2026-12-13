import copy
from html.parser import HTMLParser
import json
import re
import shutil
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from tools.experiment import (
    checkpoint_divergence,
    checkpoint_fork_record,
    fork_replay_html,
)
from tools.experiment.digest import wrap
from tools.experiment.schelling_checkpoint import advance, create, restore


def fork(threshold=80, density=80):
    original = advance(create(8, 8, density, 30, 17), 2)["checkpoint"]
    return checkpoint_fork_record.create(original, threshold)


class ReplayParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.reading = False
        self.text = ""

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "replay-data":
            self.reading = True

    def handle_data(self, data):
        if self.reading:
            self.text += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False


class ForkReplayTests(unittest.TestCase):
    def test_matches_native_and_divergence(self):
        record = fork()
        data = fork_replay_html.build(record, 4)
        self.assertEqual([f["tick"] for f in data["frames"]], ["2", "3", "4", "5", "6"])
        left = restore(record["payload"]["original"])
        right = restore(record["payload"]["branch"])
        self.assertEqual(data["frames"][0]["baseline_cells"], list(left.snapshot()))
        for frame in data["frames"][1:]:
            self.assertEqual(frame["baseline_decisions"], left.step_traced())
            self.assertEqual(frame["treatment_decisions"], right.step_traced())
            self.assertEqual(frame["baseline_cells"], list(left.snapshot()))
            self.assertEqual(
                frame["treatment_positions"], list(right.agent_positions())
            )
        self.assertEqual(
            data["baseline_final"],
            advance(record["payload"]["original"], 4)["checkpoint"],
        )
        self.assertEqual(
            data["treatment_final"],
            advance(record["payload"]["branch"], 4)["checkpoint"],
        )
        reference = checkpoint_divergence.find(
            record["payload"]["original"], record["payload"]["branch"], 4
        )
        for key in ("first_decision", "first_movement"):
            self.assertEqual(data[key]["frame"], reference[key]["tick"] - 2)
            self.assertEqual(data[key]["agent"], reference[key]["baseline"]["id"])

    def test_zero_empty_and_identical(self):
        record = fork(threshold=30)
        self.assertEqual(fork_replay_html.build(record, 0)["different_frames"], [])
        data = fork_replay_html.build(record, 3)
        self.assertIsNone(data["first_decision"])
        self.assertIsNone(data["first_movement"])
        empty = fork_replay_html.build(fork(density=0), 2)
        self.assertEqual(empty["frames"][0]["baseline_positions"], [])
        self.assertIsNone(empty["first_decision"])

    def test_invalid_tamper_and_large_tick(self):
        record = fork()
        for steps in (True, -1, 2**32, 1.2):
            with self.assertRaises(ValueError):
                fork_replay_html.build(record, steps)
        bad = copy.deepcopy(record)
        bad["payload"]["threshold"] = 44
        with self.assertRaises(ValueError):
            fork_replay_html.build(bad, 1)
        original = copy.deepcopy(record["payload"]["original"]["payload"])
        original["checkpoint"]["tick"] = str(2**53 + 1)
        large = checkpoint_fork_record.create(wrap(original), 80)
        self.assertEqual(
            fork_replay_html.build(large, 1)["frames"][-1]["tick"], str(2**53 + 2)
        )
        original["checkpoint"]["tick"] = str(2**64 - 1)
        with self.assertRaises(ValueError):
            fork_replay_html.build(checkpoint_fork_record.create(wrap(original), 80), 1)

    def test_embedded_json_and_script_escaping(self):
        record = fork()
        html = fork_replay_html.render(record, 2)
        parser = ReplayParser()
        parser.feed(html)
        data = json.loads(parser.text)
        self.assertEqual(data, fork_replay_html.build(record, 2))
        self.assertIn("Content-Security-Policy", html)
        danger = {"seed": "</script><script>alert(1)</script>&"}
        with patch.object(fork_replay_html, "build", return_value=danger):
            output = fork_replay_html.render(record, 0)
        self.assertNotIn("</script><script>alert(1)", output)
        parser = ReplayParser()
        parser.feed(output)
        self.assertEqual(json.loads(parser.text), danger)

    @unittest.skipUnless(shutil.which("node"), "node is unavailable")
    def test_controller_in_isolated_dom(self):
        record = fork()
        html = fork_replay_html.render(record, 4)
        source = re.search(r"<script>\n(.*?)</script>", html, re.S).group(1)
        data = fork_replay_html.build(record, 4)
        self.assertIsNotNone(data["first_decision"])
        script = Path(__file__).with_name("fork_replay_js_test.js")
        proc = subprocess.run(
            ["node", str(script)],
            input=json.dumps({"source": source, "data": data}),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("controller checks passed", proc.stdout)

    def test_cli(self):
        record = fork()
        data = {"fork_record": record, "steps": 1}
        result = subprocess.run(
            [sys.executable, "-m", "tools.experiment.fork_replay_html"],
            input=json.dumps(data),
            capture_output=True,
            text=True,
            check=True,
        )
        parser = ReplayParser()
        parser.feed(result.stdout)
        self.assertEqual(len(json.loads(parser.text)["frames"]), 2)


if __name__ == "__main__":
    unittest.main()
