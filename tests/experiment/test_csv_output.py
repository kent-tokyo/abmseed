import io
import unittest

from tools.experiment.csv_output import dict_writer


class CsvOutputTests(unittest.TestCase):
    def test_header_order_escaping_and_line_endings(self):
        stream = io.StringIO(newline='')
        writer = dict_writer(stream, ('name', 'value'))
        writer.writerow({'value': 'a,"b"\nc', 'name': '東京'})
        self.assertEqual(stream.getvalue(), 'name,value\n東京,"a,""b""\nc"\n')

    def test_empty_output_and_extra_field(self):
        stream = io.StringIO(newline='')
        writer = dict_writer(stream, ('id', 'value'))
        self.assertEqual(stream.getvalue(), 'id,value\n')
        with self.assertRaises(ValueError):
            writer.writerow({'id': 1, 'unexpected': 2})
        self.assertEqual(stream.getvalue(), 'id,value\n')
