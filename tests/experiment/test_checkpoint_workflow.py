import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.experiment.checkpoint_storage import load


def json_command(module,value,*args):
    return json.loads(subprocess.check_output([sys.executable,'-m','tools.experiment.'+module,*args],input=json.dumps(value),text=True))


class CheckpointWorkflow(unittest.TestCase):
    def test_create_resume_fork_record_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.json';b=Path(d)/'b.json'
            subprocess.check_call([sys.executable,'-m','tools.experiment.checkpoint_cli','create',str(a),'--width','8','--height','8'])
            subprocess.check_output([sys.executable,'-m','tools.experiment.checkpoint_resume',str(a),'--target','5','--interval','2'])
            subprocess.check_call([sys.executable,'-m','tools.experiment.checkpoint_fork_cli',str(a),str(b),'--threshold','70'])
            original,branch=load(a),load(b)
            self.assertEqual(original['payload']['checkpoint']['tick'],'5')
            record=json_command('checkpoint_fork_record',{'checkpoint':original,'threshold':70},'create')
            self.assertEqual(record['payload']['branch'],branch)
            replay=json_command('checkpoint_fork_replay',{'fork_record':record,'steps':3},'create')
            self.assertEqual(json_command('checkpoint_fork_replay',replay,'check')['steps'],3)
            html=subprocess.check_output([sys.executable,'-m','tools.experiment.checkpoint_report'],input=json.dumps({'fork_record':record,'steps':3}),text=True)
            self.assertIn('Checkpoint fork comparison',html)


if __name__ == '__main__': unittest.main()
