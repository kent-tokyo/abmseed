"""Exercise batch operations through the JSON and file command interfaces."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment import checkpoint_batch as cb
from tools.experiment.digest import wrap


def run(command, data):
    return json.loads(
        subprocess.check_output(
            [sys.executable, "-m", "tools.experiment.checkpoint_batch", command],
            input=json.dumps(data),
            text=True,
        )
    )


class BatchWorkflow(unittest.TestCase):
    def test_integrity_and_reproducibility(self):
        spec = {
            "width": 8,
            "height": 8,
            "density": 80,
            "threshold": 30,
            "seeds": [1, 2, 3],
        }
        initial = run("create", spec)
        result = run("advance", {"batch": initial, "steps": 4})
        self.assertEqual(
            run("verify", {"initial": initial, "final": result, "steps": 4})[
                "replicas"
            ],
            3,
        )
        selected = run("select", {"batch": result, "indices": [2, 0]})
        combined = run(
            "combine",
            {
                "batches": [
                    selected["batch"],
                    run("select", {"batch": result, "indices": [1]})["batch"],
                ]
            },
        )
        self.assertEqual(
            [e["seed"] for e in cb.inspect(combined["batch"])["entries"]],
            ["3", "1", "2"],
        )
        fork = run("fork", {"batch": initial, "threshold": 40})
        self.assertEqual(
            len(
                run("divergence", {"baseline": initial, "treatment": fork, "steps": 3})[
                    "pairs"
                ]
            ),
            3,
        )
        end = run("advance", {"batch": fork, "steps": 4})
        self.assertEqual(
            run(
                "interval",
                {
                    "baseline": result,
                    "treatment": end,
                    "seed": 7,
                    "confidence": 0.95,
                    "resamples": 50,
                },
            )["interval"]["valid"],
            3,
        )
        broken = copy.deepcopy(initial["payload"])
        broken["entries"][0]["checkpoint"]["payload"]["checkpoint"]["tick"] = "3"
        with self.assertRaises(ValueError):
            cb.inspect(wrap(broken))


if __name__ == "__main__":
    unittest.main()
