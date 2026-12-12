import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment.checkpoint_storage import load, save
from tools.experiment.schelling_checkpoint import create


class ResumeCLI(unittest.TestCase):
    def test_absolute_target(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';save(path,create(8,8,80,40,1))
            cmd=[sys.executable,'-m','tools.experiment.checkpoint_resume',str(path),'--target','7','--interval','3']
            self.assertEqual(json.loads(subprocess.check_output(cmd,text=True))['tick'],7)
            self.assertEqual(load(path)['payload']['checkpoint']['tick'],'7')
            self.assertEqual(json.loads(subprocess.check_output(cmd,text=True))['tick'],7)


if __name__ == '__main__': unittest.main()
