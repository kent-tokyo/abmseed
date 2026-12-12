import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment import checkpoint_batch_storage as storage


class BatchFileCLI(unittest.TestCase):
    def test_create_resume_and_fork(self):
        with tempfile.TemporaryDirectory() as d:
            first = Path(d) / "first.json"
            second = Path(d) / "second.json"
            cmd = [sys.executable, "-m", "tools.experiment.checkpoint_batch_file"]
            subprocess.check_call(
                cmd
                + [
                    "create",
                    str(first),
                    "--width",
                    "8",
                    "--height",
                    "8",
                    "--seeds",
                    "1",
                    "2",
                ]
            )
            result = json.loads(
                subprocess.check_output(
                    cmd + ["resume", str(first), "--target", "5", "--interval", "2"],
                    text=True,
                )
            )
            self.assertEqual((result["tick"], result["replicas"]), ("5", 2))
            subprocess.check_call(
                cmd + ["fork", str(first), str(second), "--threshold", "70"]
            )
            self.assertEqual(storage.load(second)["payload"]["threshold"], 70)
            self.assertNotEqual(
                subprocess.run(
                    cmd + ["fork", str(first), str(second), "--threshold", "70"],
                    capture_output=True,
                ).returncode,
                0,
            )
            self.assertEqual(
                json.loads(
                    subprocess.check_output(cmd + ["summary", str(first)], text=True)
                )["tick"],
                "5",
            )


if __name__ == "__main__":
    unittest.main()
