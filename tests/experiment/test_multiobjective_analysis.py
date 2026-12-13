import copy
import csv
from fractions import Fraction
import io
import json
import math
import random
import subprocess
import sys
import unittest

from tools.experiment import multiobjective_analysis as m
from tools.experiment.digest import wrap


def spec():
    points=[('a',1,.6),('b',2,.9),('c',3,.7),('d',4,.4),('e',1,.6),('f',5,.9)]
    return {'model':'experiment','objectives':[{'name':'cost','direction':'min'},{'name':'accuracy','direction':'max'}],
            'candidates':[{'id':name,'parameters':{'index':i},'values':{'cost':cost,'accuracy':accuracy}}
                          for i,(name,cost,accuracy) in enumerate(points)]}


class MultiobjectiveAnalysis(unittest.TestCase):
    def setUp(self):self.record=m.create(spec())

    def test_dominance_layers_and_ties(self):
        self.assertTrue(m.dominates(self.record,'b','c'))
        self.assertFalse(m.dominates(self.record,'a','e'))
        self.assertTrue(m.weakly_dominates(self.record,'a','e'))
        self.assertEqual(m.relation(self.record,'a','e'),'equal')
        self.assertEqual(m.relation(self.record,'a','b'),'tradeoff')
        self.assertEqual(m.relation(self.record,'c','b'),'right-dominates')
        self.assertEqual(m.front(self.record),['a','b','e'])
        self.assertEqual(m.layers(self.record),[['a','b','e'],['c','f'],['d']])
        self.assertEqual([r['rank'] for r in m.ranks(self.record)],[0,0,1,2,0,1])
        self.assertEqual(m.dominators(self.record,'c'),['b'])
        self.assertEqual(m.dominated(self.record,'c'),['d'])
        matrix=m.dominance_matrix(self.record)
        self.assertTrue(matrix['matrix'][1][2])
        self.assertFalse(any(matrix['matrix'][i][i] for i in range(6)))
        self.assertEqual(m.candidate(self.record,'a')['parameters'],{'index':0})
        changes=m.tradeoffs(self.record,'a','b')
        self.assertEqual([r['right_result'] for r in changes],['worse','better'])
        self.assertEqual([r['id'] for r in m.crowding(self.record)],['a','b','e'])
        self.assertTrue(all(r['boundary'] and r['distance'] is None for r in m.crowding(self.record)))

    def test_ranges_weights_constraints_and_selection(self):
        self.assertEqual(m.ideal(self.record),{'cost':1,'accuracy':.9})
        self.assertEqual(m.nadir(self.record),{'cost':5,'accuracy':.4})
        self.assertEqual(m.best_by_objective(self.record,'cost')['ids'],['a','e'])
        self.assertEqual(m.normalized(self.record)[1]['values']['accuracy'],0)
        self.assertEqual([r['id'] for r in m.weighted_sum(self.record,{'cost':1,'accuracy':1})],['b','a','e','c','f','d'])
        self.assertEqual(m.weighted_chebyshev(self.record,{'cost':1,'accuracy':1})[0]['id'],'b')
        self.assertEqual(m.distance_to_ideal(self.record)[0]['id'],'b')
        self.assertEqual(m.lexicographic(self.record,['accuracy','cost'])[:2],['b','f'])
        self.assertEqual(m.feasible(self.record,{'cost':{'max':2},'accuracy':{'min':.8}}),['b'])
        selected=m.select(self.record,['b','a'])
        self.assertEqual(selected['source_digest'],self.record['digest'])
        self.assertEqual(m.front(selected['record']),['a','b'])
        self.assertEqual(len(m.candidates(self.record)),6)
        output=io.StringIO();m.write_csv(self.record,output)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output.getvalue())))),6)

    def test_exact_hypervolume_and_contributions(self):
        data=spec();data['candidates']=data['candidates'][:3]
        record=m.create(data);ref={'cost':6,'accuracy':0}
        self.assertAlmostEqual(m.hypervolume_2d(record,ref),4.2)
        contributions={r['id']:r['contribution'] for r in m.hypervolume_contributions_2d(record,ref)}
        self.assertAlmostEqual(contributions['a'],.6)
        self.assertAlmostEqual(contributions['b'],.9)
        self.assertEqual(contributions['c'],0)
        duplicate=copy.deepcopy(data);duplicate['candidates'].append({**copy.deepcopy(data['candidates'][0]),'id':'z'})
        contrib={r['id']:r['contribution'] for r in m.hypervolume_contributions_2d(m.create(duplicate),ref)}
        self.assertEqual(contrib['a'],0);self.assertEqual(contrib['z'],0)
        with self.assertRaises(ValueError):m.hypervolume_2d(record,{'cost':2,'accuracy':0})

    def test_crowding_and_constant_objective(self):
        data={'model':'m','objectives':[{'name':'x','direction':'min'},{'name':'y','direction':'min'},
                                       {'name':'constant','direction':'max'}],
              'candidates':[{'id':str(i),'parameters':{},'values':{'x':x,'y':y,'constant':7}}
                            for i,(x,y) in enumerate([(0,1),(.5,.5),(1,0)])]}
        record=m.create(data)
        result=m.crowding(record)
        self.assertTrue(result[0]['boundary'])
        self.assertFalse(result[1]['boundary'])
        self.assertAlmostEqual(result[1]['distance'],2)
        self.assertTrue(result[2]['boundary'])
        self.assertTrue(all(row['values']['constant']==0 for row in m.normalized(record)))
        with self.assertRaises(ValueError):m.hypervolume_2d(record,{'x':2,'y':2})

    def test_tiny_exclusive_hypervolume_is_not_lost_to_cancellation(self):
        data={'model':'m','objectives':[{'name':'x','direction':'min'},{'name':'y','direction':'min'}],
              'candidates':[{'id':'a','parameters':{},'values':{'x':0,'y':1}},
                            {'id':'b','parameters':{},'values':{'x':1,'y':1-2**-53}}]}
        result=m.hypervolume_contributions_2d(m.create(data),{'x':1e100,'y':2})
        expected=float((Fraction(1e100)-1)*(Fraction(1)-Fraction(1-2**-53)))
        self.assertEqual(result[1]['contribution'],expected)
        self.assertGreater(result[1]['contribution'],0)

    def test_bruteforce_dominance_reference(self):
        rng=random.Random(7)
        for _ in range(30):
            data={'model':'m','objectives':[{'name':'x','direction':'min'},{'name':'y','direction':'max'}],
                  'candidates':[{'id':f'c{i}','parameters':{},'values':{'x':rng.randrange(5),'y':rng.randrange(5)}} for i in range(8)]}
            record=m.create(data);rows=data['candidates']
            expected=[]
            for a in rows:
                dominated=any((b['values']['x']<=a['values']['x'] and b['values']['y']>=a['values']['y'] and
                               (b['values']['x']<a['values']['x'] or b['values']['y']>a['values']['y'])) for b in rows)
                if not dominated:expected.append(a['id'])
            self.assertEqual(m.front(record),expected)

    def test_validation_extremes_and_tampering(self):
        for mutation in ('duplicate-id','missing-objective','bool-value','infinite','invalid-direction'):
            data=spec()
            if mutation=='duplicate-id':data['candidates'][1]['id']='a'
            if mutation=='missing-objective':del data['candidates'][0]['values']['cost']
            if mutation=='bool-value':data['candidates'][0]['values']['cost']=True
            if mutation=='infinite':data['candidates'][0]['values']['cost']=float('inf')
            if mutation=='invalid-direction':data['objectives'][0]['direction']='up'
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):m.create(data)
        with self.assertRaises(ValueError):m.weighted_sum(self.record,{'cost':0,'accuracy':0})
        with self.assertRaises(ValueError):m.weighted_sum(self.record,{'cost':1e100,'accuracy':5e-324})
        with self.assertRaisesRegex(ValueError,'contribution'):
            m._weighted_products([5e-324,1.0],[.5,0.0])
        with self.assertRaises(ValueError):m.lexicographic(self.record,['cost','cost'])
        with self.assertRaises(ValueError):m.feasible(self.record,{'cost':{'min':3,'max':1}})
        bad=copy.deepcopy(self.record);bad['payload']['specification']['model']='tampered'
        with self.assertRaises(ValueError):m.inspect(bad)
        data={'model':'m','objectives':[{'name':'x','direction':'min'}],
              'candidates':[{'id':'a','parameters':{},'values':{'x':0}},
                            {'id':'b','parameters':{},'values':{'x':5e-324}},
                            {'id':'c','parameters':{},'values':{'x':1e100}}]}
        with self.assertRaisesRegex(ValueError,'normalization loses'):m.normalized(m.create(data))
        with self.assertRaises(ValueError):m.inspect(wrap({'format_version':True,'kind':'multiobjective-analysis','specification':spec()}))

    def test_all_cli_operations(self):
        args={'candidate':{'ident':'a'},'weakly_dominates':{'left':'a','right':'b'},
              'dominates':{'left':'a','right':'b'},'relation':{'left':'a','right':'b'},'tradeoffs':{'left':'a','right':'b'},
              'dominators':{'ident':'a'},'dominated':{'ident':'a'},'weighted_sum':{'weights':{'cost':1,'accuracy':1}},
              'weighted_chebyshev':{'weights':{'cost':1,'accuracy':1}},'lexicographic':{'order':['cost','accuracy']},
              'feasible':{'bounds':{'cost':{'max':3}}},'best_by_objective':{'objective':'cost'},
              'hypervolume_2d':{'reference':{'cost':6,'accuracy':0}},
              'hypervolume_contributions_2d':{'reference':{'cost':6,'accuracy':0}},'select':{'ids':['a','b']}}
        for name in m._NAMES:
            with self.subTest(name=name):
                request={'record':self.record,**args.get(name,{})}
                p=subprocess.run([sys.executable,'-m','tools.experiment.multiobjective_analysis',name.replace('_','-')],
                                 input=json.dumps(request),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        for command,request in [('create',{'spec':spec()}),('csv',{'record':self.record})]:
            subprocess.run([sys.executable,'-m','tools.experiment.multiobjective_analysis',command],
                           input=json.dumps(request),text=True,capture_output=True,check=True)


if __name__=='__main__':
    unittest.main()
