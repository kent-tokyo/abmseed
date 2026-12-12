import json
import subprocess
import sys
import unittest


class RecordCLI(unittest.TestCase):
    def test_record_round_trip_and_invalid_version(self):
        cmd = [sys.executable, "-m", "tools.experiment.record"]
        record = json.loads(subprocess.check_output(cmd + ["create", "--seed", str(2**64 - 1), "--steps", "3"]))
        self.assertEqual(record["seed"], str(2**64 - 1))
        output = subprocess.check_output(cmd + ["replay"], input=json.dumps(record), text=True)
        self.assertEqual(json.loads(output)["baseline"]["tick"], 3)
        record["format_version"] = 999
        failed = subprocess.run(cmd + ["replay"], input=json.dumps(record), text=True, capture_output=True)
        self.assertNotEqual(failed.returncode, 0)


if __name__ == "__main__":
    unittest.main()
