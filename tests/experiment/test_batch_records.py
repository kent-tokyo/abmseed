import json
import subprocess
import sys
import unittest


class BatchRecords(unittest.TestCase):
    def test_seed_order_and_validation(self):
        cmd = [sys.executable, "-m", "tools.experiment.batch_records", "--steps", "1"]
        data = json.dumps(["18446744073709551615", 0, 0])
        result = subprocess.check_output(cmd, input=data, text=True)
        self.assertEqual([json.loads(line)["seed"] for line in result.splitlines()], ["18446744073709551615", "0", "0"])
        for bad in ([], [True], [-1], [2**64], ["1.0"], [1, -1], [1, True]):
            result = subprocess.run(cmd, input=json.dumps(bad), text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
