import io
import unittest

from tools.experiment.cli_output import write_json


class JsonOutputTests(unittest.TestCase):
    def test_format_unicode_and_newline(self):
        stream = io.StringIO()
        write_json({'name': '東京', 'values': [1, None]}, stream)
        self.assertEqual(stream.getvalue(), '{\n  "name": "\\u6771\\u4eac",\n  "values": [\n    1,\n    null\n  ]\n}\n')

    def test_preserve_unicode_when_requested(self):
        stream = io.StringIO()
        write_json({'name': '東京'}, stream, ensure_ascii=False)
        self.assertEqual(stream.getvalue(), '{\n  "name": "東京"\n}\n')
        with self.assertRaises(ValueError):
            write_json(float('nan'), io.StringIO(), ensure_ascii=False)

    def test_reject_nonfinite_numbers(self):
        for number in (float('nan'), float('inf'), float('-inf')):
            with self.subTest(number=number):
                with self.assertRaises(ValueError):
                    write_json(number, io.StringIO())
