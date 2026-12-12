import json
import subprocess
import sys
import unittest
import abmseed


class BatchReplay(unittest.TestCase):
    def test_stream_and_invalid_line(self):
        cmd = [sys.executable, "-m", "tools.experiment.batch_replay"]
        record = abmseed.create_record(8, 8, 80, [30, 40], 9, 2)
        data = json.dumps(record) + "\n" + json.dumps(record) + "\n"
        rows = subprocess.check_output(cmd, input=data, text=True).splitlines()
        self.assertEqual(len(rows), 2)
        self.assertEqual(json.loads(rows[0])["result"], abmseed.replay_record(record))
        failed = subprocess.run(cmd, input=data + "bad\n", text=True, capture_output=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("line 3", failed.stderr)


if __name__ == "__main__":
    unittest.main()
