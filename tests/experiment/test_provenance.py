import json
import subprocess
import sys
import unittest
import abmseed


class ProvenanceCLI(unittest.TestCase):
    def test_envelope_and_validation(self):
        cmd = [sys.executable, "-m", "tools.experiment.provenance"]
        record = abmseed.create_record(8, 8, 80, [30, 40], 1, 2)
        wrapped = subprocess.check_output(cmd + ["create", "--revision", "a"*40, "--dirty"], input=json.dumps(record), text=True)
        self.assertTrue(json.loads(wrapped)["source_dirty"])
        replay = subprocess.check_output(cmd + ["replay"], input=wrapped, text=True)
        self.assertEqual(json.loads(replay), abmseed.replay_record(record))
        rejected = subprocess.run(cmd + ["create", "--revision", "abc"], input=json.dumps(record), text=True, capture_output=True)
        self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
