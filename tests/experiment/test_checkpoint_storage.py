import tempfile
import unittest
from pathlib import Path
from tools.experiment.checkpoint_storage import load, save
from tools.experiment.schelling_checkpoint import advance, create


class CheckpointStorage(unittest.TestCase):
    def test_atomic_overwrite_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'state.json'; initial=create(8,8,80,40,1)
            save(path,initial);self.assertEqual(load(path),initial)
            newer=advance(initial,3)['checkpoint']
            with self.assertRaises(FileExistsError): save(path,newer)
            self.assertEqual(load(path),initial)
            save(path,newer,overwrite=True);self.assertEqual(load(path),newer)
            bad=dict(newer,digest='0'*64)
            with self.assertRaises(ValueError): save(path,bad,overwrite=True)
            self.assertEqual(load(path),newer)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()),['state.json'])


if __name__ == '__main__': unittest.main()
