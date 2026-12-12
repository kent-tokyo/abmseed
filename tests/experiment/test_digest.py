import copy
import io
import unittest
from tools.experiment.digest import load_json, wrap, verify


class Digest(unittest.TestCase):
    def test_canonical_and_tampering(self):
        a=wrap({'z':'日本語','a':[1,2]})
        b=wrap({'a':[1,2],'z':'日本語'})
        self.assertEqual(a['digest'], b['digest'])
        self.assertEqual(verify(a), a['payload'])
        bad=copy.deepcopy(a);bad['payload']['a'][0]=9
        with self.assertRaisesRegex(ValueError,'mismatch'): verify(bad)
        bad=copy.deepcopy(a);bad['digest']='Z'*64
        with self.assertRaises(ValueError): verify(bad)
        with self.assertRaises(ValueError): wrap(float('nan'))
        for text in ('{"x":1,"x":2}', '{"x":{"a":1,"a":2}}', '{"x":NaN}'):
            with self.assertRaises(ValueError): load_json(io.StringIO(text))


if __name__ == '__main__': unittest.main()
