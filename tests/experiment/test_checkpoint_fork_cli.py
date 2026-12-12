import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment.checkpoint_storage import load, save
from tools.experiment.schelling_checkpoint import create


class ForkCLI(unittest.TestCase):
    def test_distinct_destination(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.json';b=Path(d)/'b.json';save(a,create(8,8,80,30,1))
            cmd=[sys.executable,'-m','tools.experiment.checkpoint_fork_cli',str(a),str(b),'--threshold','70']
            subprocess.check_call(cmd)
            self.assertEqual(load(a)['payload']['checkpoint']['threshold'],30)
            self.assertEqual(load(b)['payload']['checkpoint']['threshold'],70)
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)


if __name__ == '__main__': unittest.main()
