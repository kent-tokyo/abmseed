import csv
import io
import json
import subprocess
import sys
import unittest


def run(module, data, *args):
    return subprocess.check_output([sys.executable, "-m", "tools.experiment." + module, *args], input=data, text=True)


class Workflow(unittest.TestCase):
    def test_seed_to_selected_replay(self):
        records = run("batch_records", '[1,2,18446744073709551615]', "--steps", "2")
        comparison = run("compare_records", records)
        parsed = json.loads(comparison)
        self.assertEqual([pair["seed"] for pair in parsed["pairs"]], ["1", "2", str(2**64 - 1)])
        rows = list(csv.DictReader(io.StringIO(run("comparison_csv", comparison))))
        self.assertEqual(len(rows), 3)
        selected = run("rank_pairs", comparison, "--limit", "2")
        replay = run("batch_replay", selected)
        self.assertEqual(len(replay.splitlines()), 2)
        for line in replay.splitlines():
            self.assertEqual(json.loads(line)["result"]["baseline"]["tick"], 2)


if __name__ == "__main__":
    unittest.main()
