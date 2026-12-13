import base64
import copy
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

from tools.experiment import reproducibility_package as p
from tools.experiment import paired_metric_series as paired
from tools.experiment.digest import canonical


def metadata():
    return {'title':'Experiment','description':'reproducible sample','model':'model','engine_version':'0.1.0',
            'revision':'a'*40,'seed':str(2**64-1)}


def artifacts():
    return [{'path':'data/values.csv','media_type':'text/csv','content':b'tick,value\n0,1\n'},
            {'path':'config.json','media_type':'application/json','content':b'{"count":2}\n'},
            {'path':'data/copy.csv','media_type':'text/csv','content':b'tick,value\n0,1\n'}]


def base64text(data): return base64.b64encode(data).decode('ascii')


class ReproducibilityPackage(unittest.TestCase):
    def setUp(self): self.blob=p.create(metadata(),artifacts())

    def test_deterministic_package_and_queries(self):
        self.assertEqual(self.blob,p.create(metadata(),list(reversed(artifacts()))))
        self.assertTrue(p.validate(self.blob))
        self.assertEqual(p.metadata(self.blob),metadata())
        self.assertEqual(p.lineage(self.blob)['operation'],'create')
        self.assertEqual(p.paths(self.blob),['config.json','data/copy.csv','data/values.csv'])
        self.assertEqual(p.directories(self.blob),['data'])
        self.assertEqual(p.list_prefix(self.blob,'data'),['data/copy.csv','data/values.csv'])
        self.assertEqual(p.list_media(self.blob,'text/csv'),['data/copy.csv','data/values.csv'])
        self.assertEqual(p.duplicate_contents(self.blob),[['data/copy.csv','data/values.csv']])
        self.assertEqual(p.read_json(self.blob,'config.json'),{'count':2})
        self.assertEqual(p.read_text(self.blob,'data/values.csv'),'tick,value\n0,1\n')
        self.assertEqual(p.get(self.blob,'config.json'),b'{"count":2}\n')
        self.assertEqual(len(p.digest(self.blob)),64)
        self.assertEqual(p.size_summary(self.blob)['files'],3)
        self.assertEqual(set(p.hashes(self.blob)),set(p.paths(self.blob)))

    def test_transformations_and_lineage(self):
        amended=p.add_text(self.blob,'notes/readme.txt','hello')
        self.assertEqual(p.read_text(amended,'notes/readme.txt'),'hello')
        self.assertEqual(p.lineage(amended)['parents'],[p.digest(self.blob)])
        amended=p.add_json(amended,'more.json',{'b':2,'a':1})
        self.assertEqual(p.read_json(amended,'more.json'),{'a':1,'b':2})
        renamed=p.rename(amended,'more.json','results/more.json')
        reduced=p.remove(renamed,'config.json')
        subset=p.select(reduced,['results/more.json','data/values.csv'])
        self.assertEqual(p.paths(subset),['data/values.csv','results/more.json'])
        changed=metadata();changed['title']='Revised'
        altered=p.set_metadata(subset,changed)
        self.assertFalse(p.compare(subset,altered)['metadata_equal'])
        cmp=p.compare(self.blob,amended)
        self.assertEqual(cmp['added'],['more.json','notes/readme.txt'])
        a=p.select(self.blob,['config.json']); b=p.select(self.blob,['data/copy.csv'])
        combined=p.merge([a,b],metadata())
        self.assertEqual(p.lineage(combined)['parents'],[p.digest(a),p.digest(b)])
        self.assertEqual(len(p.paths(combined)),2)
        with self.assertRaises(ValueError): p.merge([a,a],metadata())
        self.assertEqual(len(p.paths(self.blob)),3)

    def test_paired_record_and_media_type_comparison(self):
        def replica(seed, value):
            return {'seed':seed, 'samples':[{'tick':'0','metrics':{'m':value}}]}
        record=paired.create({'model':'model','baseline_label':'base','treatment_label':'test',
                              'baseline':[replica('1',1)],'treatment':[replica('1',2)]})
        packaged=p.add_json(self.blob,'results/paired.json',record)
        self.assertEqual(paired.inspect(p.read_json(packaged,'results/paired.json')),paired.inspect(record))
        same=[dict(item) for item in artifacts()]
        same[0]['media_type']='text/plain'
        changed=p.create(metadata(),same)
        self.assertEqual(p.compare(self.blob,changed)['modified'],['data/values.csv'])
        with zipfile.ZipFile(io.BytesIO(packaged)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read('files/results/paired.json'),canonical(record)+b'\n')

    def test_validation_of_paths_and_collisions(self):
        for path in ('../x','/absolute','data/../../x','a\\b','a//b','CON.txt','a/file.', '.hidden','a:drive'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                p.create(metadata(),[{'path':path,'media_type':'text/plain','content':b'x'}])
        for items in ([{'path':'A','media_type':'text/plain','content':b''},{'path':'a','media_type':'text/plain','content':b''}],
                      [{'path':'A/x','media_type':'text/plain','content':b''},{'path':'a/y','media_type':'text/plain','content':b''}],
                      [{'path':'a','media_type':'text/plain','content':b''},{'path':'a/b','media_type':'text/plain','content':b''}]):
            with self.assertRaises(ValueError): p.create(metadata(),items)
        with self.assertRaises(ValueError): p.add(self.blob,'config.json','application/json',b'')
        with self.assertRaises(ValueError): p.add(self.blob,'x','text/plain; charset=utf-8',b'')
        with self.assertRaises(ValueError): p.get(self.blob,'missing')
        with self.assertRaises(ValueError): p.read_text(p.add(self.blob,'bad.bin','application/octet-stream',b'\xff'),'bad.bin')
        with self.assertRaises(ValueError): p.read_json(p.add_text(self.blob,'bad.json','{"x":1,"x":2}'),'bad.json')

    def test_untrusted_zip_rejection(self):
        def rewrite(transform):
            with zipfile.ZipFile(io.BytesIO(self.blob)) as source:
                entries=[(copy.copy(info),source.read(info)) for info in source.infolist()]
            entries=transform(entries)
            out=io.BytesIO()
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',UserWarning)
                with zipfile.ZipFile(out,'w') as archive:
                    for info,content in entries: archive.writestr(info,content)
            return out.getvalue()
        with self.assertRaises(ValueError): p.inspect(b'not-a-zip')
        def corrupt(entries):
            info,body=entries[1];entries[1]=(info,body+b'x');return entries
        with self.assertRaises(ValueError): p.inspect(rewrite(corrupt))
        with self.assertRaises(ValueError): p.inspect(rewrite(lambda entries:entries+[entries[-1]]))
        def symlink(entries):
            entries[1][0].external_attr=(stat.S_IFLNK|0o777)<<16
            return entries
        with self.assertRaises(ValueError): p.inspect(rewrite(symlink))
        def compressed(entries):
            entries[1][0].compress_type=zipfile.ZIP_DEFLATED
            return entries
        with self.assertRaises(ValueError): p.inspect(rewrite(compressed))
        def traversal(entries):
            manifest=json.loads(entries[0][1]);manifest['files'][0]['path']='../evil'
            entries[0]=(entries[0][0],canonical(manifest))
            entries[1][0].filename='files/../evil'
            return entries
        with self.assertRaises(ValueError): p.inspect(rewrite(traversal))
        def extra(entries):
            entries.append((zipfile.ZipInfo('extra.txt'),b'x'));return entries
        with self.assertRaises(ValueError): p.inspect(rewrite(extra))

    def test_atomic_save_and_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path=os.path.join(directory,'package.zip')
            p.save(path,self.blob)
            self.assertEqual(p.load(path),self.blob)
            with self.assertRaises(FileExistsError): p.save(path,self.blob)
            with self.assertRaises(ValueError): p.save(path,b'invalid',True)
            self.assertEqual(p.load(path),self.blob)
            other=p.add_text(self.blob,'x.txt','text')
            p.save(path,other,True)
            self.assertEqual(p.load(path),other)
            self.assertEqual(os.listdir(directory),['package.zip'])

    def test_cli_operations(self):
        encoded=base64text(self.blob)
        def call(command,request):
            result=subprocess.run([sys.executable,'-m','tools.experiment.reproducibility_package',command],
                                  input=json.dumps(request),text=True,capture_output=True,check=True)
            return json.loads(result.stdout)
        for command in ('inspect','validate','digest','metadata','lineage','files','paths','size-summary','hashes','duplicate-contents','directories'):
            with self.subTest(command=command): self.assertIsNotNone(call(command,{'package':encoded}))
        self.assertEqual(call('read-json',{'package':encoded,'path':'config.json'}),{'count':2})
        self.assertEqual(call('read-text',{'package':encoded,'path':'config.json'}),'{"count":2}\n')
        self.assertEqual(call('get',{'package':encoded,'path':'config.json'}),base64text(b'{"count":2}\n'))
        self.assertEqual(len(call('list-media',{'package':encoded,'media_type':'text/csv'})),2)
        self.assertEqual(len(call('list-prefix',{'package':encoded,'prefix':'data'})),2)
        self.assertTrue(call('compare',{'left':encoded,'right':encoded})['metadata_equal'])
        request={'metadata':metadata(),'files':[{'path':'x.txt','media_type':'text/plain','content_base64':base64text(b'x')}]}
        created=call('create',request)
        self.assertEqual(call('paths',{'package':created}),['x.txt'])
        added=call('add',{'package':created,'path':'y.txt','media_type':'text/plain','content_base64':base64text(b'y')})
        renamed=call('rename',{'package':added,'old':'y.txt','new':'z.txt'})
        selected=call('select',{'package':renamed,'paths':['z.txt']})
        removed=call('remove',{'package':renamed,'path':'z.txt'})
        self.assertEqual(call('paths',{'package':removed}),['x.txt'])
        self.assertEqual(call('paths',{'package':selected}),['z.txt'])
        modified=call('set-metadata',{'package':created,'metadata':metadata()})
        self.assertTrue(call('validate',{'package':modified}))
        merged=call('merge',{'packages':[created,selected],'metadata':metadata()})
        self.assertEqual(call('paths',{'package':merged}),['x.txt','z.txt'])


if __name__ == '__main__':
    unittest.main()
