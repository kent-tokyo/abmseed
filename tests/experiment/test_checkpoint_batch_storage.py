import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tools.experiment import checkpoint_batch as cb
from tools.experiment import checkpoint_batch_storage as storage


class BatchStorage(unittest.TestCase):
    def test_no_overwrite_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "batch.json"
            initial = cb.create(8, 8, 80, 30, [1, 2])
            storage.save(path, initial)
            with self.assertRaises(FileExistsError):
                storage.save(path, initial)
            self.assertEqual(storage.load(path), initial)
            stats = storage.resume(path, 7, 3)
            self.assertEqual(stats["tick"], "7")
            self.assertEqual(storage.load(path), cb.advance(initial, 7))
            with self.assertRaises(ValueError):
                storage.resume(path, 6, 2)
            with self.assertRaises(ValueError):
                storage.save(path, initial, overwrite="false")
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["batch.json"])

    def test_replica_failure_does_not_publish_partial_chunk(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "batch.json"
            initial = cb.create(8, 8, 80, 30, [1, 2])
            storage.save(path, initial)
            real = cb.schelling_checkpoint.advance
            calls = []

            def fail_second(*args, **kwargs):
                calls.append(1)
                if len(calls) == 2:
                    raise OSError("replica failed")
                return real(*args, **kwargs)

            with patch(
                "tools.experiment.checkpoint_batch.schelling_checkpoint.advance",
                side_effect=fail_second,
            ):
                with self.assertRaises(OSError):
                    storage.resume(path, 3, 3)
            self.assertEqual(storage.load(path), initial)

    def test_failure_keeps_last_complete_chunk(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "batch.json"
            initial = cb.create(8, 8, 80, 30, [1, 2])
            storage.save(path, initial)
            real = storage.save
            calls = []

            def interrupted(*args, **kwargs):
                calls.append(1)
                if len(calls) == 2:
                    raise OSError("simulated failure")
                return real(*args, **kwargs)

            with patch(
                "tools.experiment.checkpoint_batch_storage.save",
                side_effect=interrupted,
            ):
                with self.assertRaises(OSError):
                    storage.resume(path, 7, 3)
            self.assertEqual(storage.load(path), cb.advance(initial, 3))
            storage.resume(path, 7, 3)
            self.assertEqual(storage.load(path), cb.advance(initial, 7))


if __name__ == "__main__":
    unittest.main()
