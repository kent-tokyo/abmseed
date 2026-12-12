import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment.checkpoint_storage import load


class CheckpointCLI(unittest.TestCase):
    def test_create_and_advance(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.json';b=Path(d)/'b.json'
            cmd=[sys.executable,'-m','tools.experiment.checkpoint_cli']
            subprocess.check_call(cmd+['create',str(a),'--seed',str(2**64-1)])
            out=subprocess.check_output(cmd+['advance',str(a),str(b),'--steps','5'],text=True)
            self.assertEqual(json.loads(out)['tick'],5)
            self.assertEqual(load(b)['payload']['checkpoint']['tick'],'5')
            result=subprocess.run(cmd+['advance',str(a),str(b),'--steps','5'],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(load(a)['payload']['checkpoint']['tick'],'0')


if __name__ == '__main__': unittest.main()
