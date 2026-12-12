import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.experiment.checkpoint_storage import load, save
from tools.experiment.schelling_checkpoint import advance, create
from tools.experiment.checkpoint_runner import run


class CheckpointRunner(unittest.TestCase):
    def test_interruption_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json';state=create(8,8,80,40,17);save(path,state)
            from tools.experiment.checkpoint_runner import save as real_save
            calls=[]
            def interrupted(*args,**kwargs):
                calls.append(1)
                if len(calls)==2: raise OSError('simulated interruption')
                return real_save(*args,**kwargs)
            with patch('tools.experiment.checkpoint_runner.save',side_effect=interrupted):
                with self.assertRaises(OSError): run(path,10,3)
            self.assertEqual(load(path)['payload']['checkpoint']['tick'],'3')
            result=run(path,10,3)
            expected=advance(state,10)
            self.assertEqual(load(path),expected['checkpoint'])
            self.assertEqual(result,expected['statistics'])
            with self.assertRaises(ValueError): run(path,9,3)
            with self.assertRaises(ValueError): run(path,11,0)


if __name__ == '__main__': unittest.main()
