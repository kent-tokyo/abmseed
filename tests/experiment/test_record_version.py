import unittest

from tools.experiment.record_version import is_version_one


class RecordVersionTests(unittest.TestCase):
    def test_strict_integer_version(self):
        self.assertTrue(is_version_one(1))
        for value in (None, True, False, 0, 2, -1, 1.0, '1', [], {}):
            with self.subTest(value=value):
                self.assertFalse(is_version_one(value))
