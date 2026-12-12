import unittest
from tools.experiment.latin_hypercube import design
from tools.experiment.evaluate_design import evaluate
from tools.experiment.bundle import create
from tools.experiment.bundle_html import render


class BundleHTML(unittest.TestCase):
    def test_offline_and_escaping(self):
        d=design({'samples':1,'seed':3,'dimensions':[{'name':'density','lower':60,'upper':90},{'name':'threshold','lower':20,'upper':50}]})
        d['python_version']='</pre><script>alert(1)</script>'
        ev=evaluate({'design':d,'width':8,'height':8,'steps':2,'seeds':[1]})
        bundle=create(ev,.5,1)
        page=render(bundle)
        self.assertIn('&lt;/pre&gt;&lt;script&gt;',page)
        self.assertNotIn('<script>',page)
        self.assertNotIn('https://',page)
        self.assertIn(bundle['digest'],page)
        bundle['digest']='0'*64
        with self.assertRaises(ValueError): render(bundle)


if __name__ == '__main__': unittest.main()
