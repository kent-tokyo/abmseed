import csv
import io
import unittest
from tools.experiment.calibration_csv import write


class CalibrationCSV(unittest.TestCase):
    def test_rows_and_mismatch(self):
        params={'density':20,'threshold':30}
        data={'evaluation':{'candidates':[{'index':0,'parameters':params,'point':{'density':20.9,'threshold':30.1}}]},
              'scores':[{'index':0,'parameters':params,'mean_absolute_error':None,'valid':0,'total':1}]}
        out=io.StringIO(newline=''); write(data,out)
        row=list(csv.DictReader(io.StringIO(out.getvalue())))[0]
        self.assertEqual((row['density_sample'],row['density'],row['mean_absolute_error']),('20.9','20',''))
        data['scores'][0]['parameters']={'density':21,'threshold':30}
        with self.assertRaises(ValueError): write(data,io.StringIO())


if __name__ == '__main__': unittest.main()
