import copy
import csv
import io
import json
import math
import random
import subprocess
import sys
import unittest

from tools.experiment import geo_network as g
from tools.experiment import network_snapshot as ns
from tools.experiment.digest import wrap


def line(ident,coords,properties=None):
    return {'type':'Feature','id':ident,'geometry':{'type':'LineString','coordinates':coords},'properties':properties}


def collection():
    return {'type':'FeatureCollection','features':[
        line('a',[[0,0],[1,0],[2,0]],{'name':'east'}),
        line('b',[[1,0],[1,1]]),
        line('c',[[1,0],[0,0]])]}


class GeoNetwork(unittest.TestCase):
    def setUp(self):self.record=g.create(collection())

    def test_graph_structure_provenance_and_roundtrip(self):
        self.assertEqual(g.counts(self.record),{'features':3,'nodes':4,'edges':3,'directed':False})
        self.assertEqual(g.feature_ids(self.record),['a','b','c'])
        self.assertEqual(g.node(self.record,1),{'id':1,'longitude':1.0,'latitude':0.0})
        self.assertEqual(g.feature(self.record,'a')['properties'],{'name':'east'})
        self.assertEqual(g.edge(self.record,1,0)['features'],['a','c'])
        self.assertEqual(g.bounds(self.record),{'west':0,'south':0,'east':2,'north':1})
        self.assertEqual(g.geojson(self.record),g.inspect(self.record)['source'])
        self.assertEqual(g.create(g.geojson(self.record)),self.record)
        self.assertEqual(ns.inspect(g.graph_snapshot(self.record))['edges'],[[0,1],[1,2],[1,3]])
        self.assertAlmostEqual(g.total_length(self.record),3*g.haversine([0,0],[1,0]),places=6)
        self.assertAlmostEqual(g.feature_length(self.record,'a'),2*g.haversine([0,0],[1,0]),places=6)
        self.assertEqual(len(g.feature_segments(self.record,'a')),2)
        changed=g.nodes(self.record);changed[0]['longitude']=99
        self.assertNotEqual(g.nodes(self.record)[0]['longitude'],99)

    def test_geodesy_antimeridian_bearing_and_small_delta(self):
        self.assertAlmostEqual(g.haversine([0,0],[1,0]),111195.0802335,places=4)
        self.assertAlmostEqual(g.haversine([179,0],[-179,0]),2*g.haversine([0,0],[1,0]),places=6)
        self.assertEqual(g.haversine([180,0],[-180,0]),0)
        self.assertEqual(g.haversine([10,90],[120,90]),0)
        self.assertGreater(g.haversine([0,0],[1e-14,0]),0)
        self.assertAlmostEqual(g.initial_bearing([0,0],[1,0]),90)
        self.assertAlmostEqual(g.initial_bearing([0,0],[0,1]),0)
        self.assertIsNone(g.initial_bearing([0,0],[0,0]))
        self.assertIsNone(g.initial_bearing([0,0],[180,0]))
        self.assertGreater(g.haversine([0,90],[0,-90]),20_000_000)
        close={'type':'FeatureCollection','features':[line('small',[[0,0],[1e-14,0]])]}
        self.assertGreater(g.total_length(g.create(close)),0)

    def test_routes_nearest_bounds_and_csv(self):
        deg=g.degrees(self.record)
        self.assertEqual([r['out_degree'] for r in deg],[1,3,1,1])
        self.assertEqual([r['node'] for r in g.neighbors(self.record,1)],[0,2,3])
        self.assertEqual(g.nearest_node(self.record,[.9,.1])['node'],1)
        self.assertEqual(len(g.nearest_nodes(self.record,[.9,.1],2)),2)
        path=g.shortest_path(self.record,0,3)
        self.assertEqual(path['nodes'],[0,1,3])
        self.assertAlmostEqual(g.shortest_distance(self.record,0,3),2*g.haversine([0,0],[1,0]),places=6)
        self.assertEqual([r['node'] for r in g.reachable_within(self.record,0,120000)],[0,1])
        self.assertEqual(len(g.distances_from(self.record,0)),4)
        self.assertEqual(g.route_geojson(self.record,0,3)['geometry']['coordinates'],[[0,0],[1,0],[2,0]])
        self.assertEqual(g.route_geojson(self.record,0,0)['geometry']['coordinates'],[[0,0],[0,0]])
        self.assertEqual(g.select_bbox(self.record,.5,-.5,1.5,.5),[1])
        self.assertEqual(g.isolated_nodes(self.record),[])
        self.assertEqual(g.weak_components(self.record),[[0,1,2,3]])
        self.assertEqual(g.strong_components(self.record),[[0,1,2,3]])
        self.assertEqual(g.density(self.record),.5)
        self.assertEqual(g.length_summary(self.record)['count'],3)
        out=io.StringIO();g.write_nodes_csv(self.record,out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))),4)
        out=io.StringIO();g.write_edges_csv(self.record,out)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.getvalue())))),3)

    def test_directed_routes_and_disconnected_crossing(self):
        directed=g.create(collection(),True)
        self.assertEqual(g.shortest_path(directed,0,3)['nodes'],[0,1,3])
        self.assertIsNone(g.shortest_path(directed,3,0))
        self.assertEqual(g.neighbors(directed,0,'in')[0]['node'],1)
        self.assertEqual(g.weak_components(directed),[[0,1,2,3]])
        self.assertEqual(g.strong_components(directed),[[0,1],[2],[3]])
        self.assertIsNone(g.distances_from(directed,3)[0]['distance_m'])
        crossing={'type':'FeatureCollection','features':[line('a',[[-1,0],[1,0]]),line('b',[[0,-1],[0,1]])]}
        record=g.create(crossing)
        self.assertEqual(len(g.weak_components(record)),2)
        self.assertIsNone(g.shortest_path(record,0,1))
        # Reordered features generate the same deterministic record.
        reordered=copy.deepcopy(collection());reordered['features'].reverse()
        self.assertEqual(g.create(reordered),self.record)

    def test_shortest_paths_against_floyd_warshall(self):
        rng=random.Random(8)
        coords=[[float(i),float((i*i)%7)] for i in range(6)]
        for directed in (False,True):
            for iteration in range(8):
                pairs=[(i,j) for i in range(6) for j in range(i+1,6) if rng.randrange(3)==0]
                if not pairs:
                    pairs=[(0,1)]
                source={'type':'FeatureCollection','features':[line(f'e{k}',[coords[i],coords[j]])
                                                                for k,(i,j) in enumerate(pairs)]}
                record=g.create(source,directed)
                value=g.inspect(record);n=len(value['nodes'])
                matrix=[[0.0 if i==j else math.inf for j in range(n)] for i in range(n)]
                for edge in value['edges']:
                    a,b=edge['source'],edge['target'];matrix[a][b]=edge['length_m']
                    if not directed:matrix[b][a]=edge['length_m']
                for k in range(n):
                    for i in range(n):
                        for j in range(n):matrix[i][j]=min(matrix[i][j],matrix[i][k]+matrix[k][j])
                for i in range(n):
                    for j in range(n):
                        distance=g.shortest_distance(record,i,j)
                        if math.isinf(matrix[i][j]):self.assertIsNone(distance)
                        else:self.assertAlmostEqual(distance,matrix[i][j],places=6)

    def test_validation_and_integrity(self):
        for a,b in [([0,91],[0,0]),([181,0],[0,0]),([True,0],[0,0]),([0,float('nan')],[0,0])]:
            with self.subTest(a=a),self.assertRaises(ValueError):g.haversine(a,b)
        for coords in ([[0,0]], [[0,0],[0,0]], [[180,0],[-180,0]], [[10,90],[120,90]]):
            with self.subTest(coords=coords),self.assertRaises(ValueError):
                g.create({'type':'FeatureCollection','features':[line('a',coords)]})
        dup=collection();dup['features'][1]['id']='a'
        with self.assertRaises(ValueError):g.create(dup)
        invalid=collection();invalid['features'][0]['geometry']['type']='Polygon'
        with self.assertRaises(ValueError):g.create(invalid)
        with self.assertRaises(ValueError):g.create(collection(),1)
        with self.assertRaises(ValueError):g.nearest_nodes(self.record,[0,0],0)
        with self.assertRaises(ValueError):g.shortest_path(self.record,True,0)
        with self.assertRaises(ValueError):g.select_bbox(self.record,179,-10,-179,10)
        bad=copy.deepcopy(self.record);bad['payload']['nodes'][0]['latitude']=7
        with self.assertRaises(ValueError):g.inspect(bad)
        forged=copy.deepcopy(self.record['payload']);forged['edges'][0]['length_m']=1
        with self.assertRaisesRegex(ValueError,'reconstruction'):g.inspect(wrap(forged))

    def test_all_cli_operations(self):
        args={'node':{'ident':0},'feature':{'ident':'a'},'neighbors':{'ident':0},'edge':{'source':0,'target':1},
              'nearest_nodes':{'coordinate':[0,0]},'nearest_node':{'coordinate':[0,0]},
              'shortest_path':{'source':0,'target':3},'shortest_distance':{'source':0,'target':3},
              'route_geojson':{'source':0,'target':3},'distances_from':{'source':0},
              'reachable_within':{'source':0,'distance_m':100},'select_bbox':{'west':0,'south':0,'east':2,'north':1},
              'feature_length':{'ident':'a'},'feature_segments':{'ident':'a'}}
        for name in g._NAMES:
            with self.subTest(name=name):
                request={'record':self.record,**args.get(name,{})}
                p=subprocess.run([sys.executable,'-m','tools.experiment.geo_network',name.replace('_','-')],
                                 input=json.dumps(request),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        for command,request in [('create',{'collection':collection()}),('haversine',{'a':[0,0],'b':[1,0]}),
                                ('initial-bearing',{'a':[0,0],'b':[1,0]}),
                                ('nodes-csv',{'record':self.record}),('edges-csv',{'record':self.record})]:
            subprocess.run([sys.executable,'-m','tools.experiment.geo_network',command],
                           input=json.dumps(request),text=True,capture_output=True,check=True)


if __name__=='__main__':
    unittest.main()
