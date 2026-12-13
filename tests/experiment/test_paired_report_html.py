import copy
import json
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

from tools.experiment import paired_metric_series as paired
from tools.experiment import paired_report_html as report


def sample():
    def replica(seed, values):
        return {'seed':seed, 'samples':[{'tick':'0','metrics':{'wealth':values[0]}},
                                      {'tick':str(2**53+1),'metrics':{'wealth':values[1]}}]}
    return paired.create({'model':'market', 'baseline_label':'base', 'treatment_label':'test',
                          'baseline':[replica('1',[1,2]),replica(str(2**64-1),[3,None])],
                          'treatment':[replica(str(2**64-1),[5,8]),replica('1',[2,4])]})


class PairedReportTests(unittest.TestCase):
    def test_checked_content_and_aggregates(self):
        record=sample()
        result=report.build(record)
        self.assertEqual(result['source_digest'],record['digest'])
        self.assertEqual(result['ticks'],['0',str(2**53+1)])
        self.assertEqual([r['seed'] for r in result['records']],['1',str(2**64-1)])
        summary=result['summaries']['wealth']
        self.assertEqual(summary[0]['mean_difference'],1.5)
        self.assertEqual((summary[1]['complete'],summary[1]['excluded']), (1,1))
        self.assertEqual(summary[1]['mean_difference'],2)
        self.assertEqual(record,sample())
        broken=copy.deepcopy(record);broken['payload']['model']='changed'
        with self.assertRaisesRegex(ValueError,'digest'): report.render(broken)

    def test_report_handles_large_signed_values(self):
        def replica(seed, value):
            return {'seed':seed, 'samples':[{'tick':'0','metrics':{'x':value}}]}
        record=paired.create({'model':'m','baseline_label':'a','treatment_label':'b',
                              'baseline':[replica('1',0),replica('2',0)],
                              'treatment':[replica('1',1.7e308),replica('2',-1.7e308)]})
        summary=report.build(record)['summaries']['x'][0]
        self.assertEqual(summary['mean_difference'],0)
        self.assertEqual(summary['median_difference'],0)

    def test_html_script_safety_and_roundtrip(self):
        title='</script><img src=x onerror=alert(1)> & test'
        html=report.render(sample(),title)
        self.assertNotIn(title,html)
        self.assertIn('\\u003c/script\\u003e',html)
        self.assertNotIn('__PAIRED_DATA__',html)
        match=re.search(r'<script id="paired-data" type="application/json">(.*?)</script>',html,re.S)
        self.assertIsNotNone(match)
        data=json.loads(match.group(1))
        self.assertEqual(data['title'],title)
        self.assertEqual(paired.inspect(data['record']),paired.inspect(sample()))
        self.assertIn('BigInt(data.ticks',html)
        self.assertNotIn('https://',html)
        self.assertNotIn('src="http',html)

    def test_limits_and_cli(self):
        with self.assertRaises(ValueError): report.render(sample(),'')
        with self.assertRaises(ValueError): report.render(sample(),'a'*201)
        with patch.object(report,'MAX_CELLS',1):
            with self.assertRaisesRegex(ValueError,'limit'): report.build(sample())
        with patch.object(report,'MAX_PAIRS',1):
            with self.assertRaisesRegex(ValueError,'limit'): report.build(sample())
        p=subprocess.run([sys.executable,'-m','tools.experiment.paired_report_html'],
                         input=json.dumps({'record':sample(),'title':'My report'}),
                         text=True,capture_output=True,check=True)
        self.assertIn('My report',p.stdout)
        self.assertTrue(p.stdout.startswith('<!doctype html>'))
        p=subprocess.run([sys.executable,'-m','tools.experiment.paired_report_html'],
                         input='{"record":{},"record":{}}',text=True,capture_output=True)
        self.assertNotEqual(p.returncode,0)


if __name__ == '__main__':
    unittest.main()
