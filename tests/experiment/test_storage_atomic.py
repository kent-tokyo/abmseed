import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.experiment.storage import write_atomic


class AtomicStorageTests(unittest.TestCase):
    def test_create_and_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'artifact'
            write_atomic(path, b'first', overwrite=False, prefix='.test-')
            self.assertEqual(path.read_bytes(), b'first')
            write_atomic(path, b'second', overwrite=True, prefix='.test-')
            self.assertEqual(path.read_bytes(), b'second')
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_existing_file_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'artifact'
            path.write_bytes(b'original')
            with self.assertRaises(FileExistsError):
                write_atomic(path, b'new', overwrite=False, prefix='.test-')
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_failed_publication_cleans_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'artifact'
            path.write_bytes(b'original')
            with patch('tools.experiment.storage.os.replace', side_effect=OSError('failed')):
                with self.assertRaises(OSError):
                    write_atomic(path, b'new', overwrite=True, prefix='.test-')
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(list(Path(directory).iterdir()), [path])
