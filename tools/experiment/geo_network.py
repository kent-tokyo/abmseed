"""GeoJSON LineString networks with bounded spherical routing operations."""
from collections import deque
import copy
import csv
import heapq
import json
import math
import platform
import statistics
import sys

import abmseed
from . import network_snapshot as ns
from . import paired_metric_series as common
from .digest import canonical, load_json, verify, wrap

EARTH_RADIUS_M = 6_371_008.8
MAX_FEATURES = 1000
MAX_NODES = 5000
MAX_SEGMENTS = 20_000
MAX_SOURCE_BYTES = 5_000_000


def _coordinate(value):
    if type(value) is not list or len(value) != 2:
        raise ValueError('coordinate must contain longitude and latitude')
    numbers = [common._numeric(x) for x in value]
    if any(x is None for x in numbers) or not -180 <= numbers[0] <= 180 or not -90 <= numbers[1] <= 90:
        raise ValueError('coordinate outside longitude/latitude bounds')
    return [0.0 if x == 0 else x for x in numbers]


def _delta_lon(a,b):
    # Avoid adding 180 to small differences: that would round them to zero.
    delta=b-a
    if delta>180: delta-=360
    elif delta < -180: delta+=360
    return delta


def _distance(a,b):
    if a[1] == b[1] and abs(a[1]) == 90:
        return 0.0
    lat1,lat2 = math.radians(a[1]),math.radians(b[1])
    dlat,dlon = math.radians(b[1]-a[1]),math.radians(_delta_lon(a[0],b[0]))
    h = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    h = max(0.0,min(1.0,h))
    return EARTH_RADIUS_M*2*math.atan2(math.sqrt(h),math.sqrt(1-h))


def haversine(a,b):
    return _distance(_coordinate(a),_coordinate(b))


def initial_bearing(a,b):
    a,b=_coordinate(a),_coordinate(b)
    delta=_delta_lon(a[0],b[0])
    if _distance(a,b)==0 or (a[1]==-b[1] and abs(delta)==180):
        return None
    lat1,lat2=math.radians(a[1]),math.radians(b[1])
    lon=math.radians(delta)
    x=math.sin(lon)*math.cos(lat2)
    y=math.cos(lat1)*math.sin(lat2)-math.sin(lat1)*math.cos(lat2)*math.cos(lon)
    return (math.degrees(math.atan2(x,y))+360)%360


def _features(collection):
    if type(collection) is not dict or set(collection) != {'type','features'} or collection['type']!='FeatureCollection':
        raise ValueError('input must be a FeatureCollection with features')
    features=collection['features']
    if type(features) is not list or not 1 <= len(features) <= MAX_FEATURES:
        raise ValueError('invalid feature count')
    result=[];seen=set();segments=0
    for feature in features:
        if type(feature) is not dict or set(feature)!={'type','id','geometry','properties'} or feature['type']!='Feature':
            raise ValueError('invalid feature fields')
        ident=common._name(feature['id'])
        if ident in seen:
            raise ValueError('feature IDs must be distinct')
        seen.add(ident)
        geometry=feature['geometry']
        if type(geometry) is not dict or set(geometry)!={'type','coordinates'} or geometry['type']!='LineString':
            raise ValueError('only LineString geometry is supported')
        coordinates=geometry['coordinates']
        if type(coordinates) is not list or len(coordinates)<2:
            raise ValueError('LineString needs at least two coordinates')
        segments+=len(coordinates)-1
        if segments>MAX_SEGMENTS:
            raise ValueError('network exceeds segment limit')
        coordinates=[_coordinate(x) for x in coordinates]
        if any(_distance(a,b)==0 for a,b in zip(coordinates,coordinates[1:])):
            raise ValueError('zero-length segment')
        properties=feature['properties']
        if properties is not None and type(properties) is not dict:
            raise ValueError('properties must be an object or null')
        canonical(properties)
        result.append({'type':'Feature','id':ident,'geometry':{'type':'LineString','coordinates':coordinates},
                       'properties':copy.deepcopy(properties)})
    normalized={'type':'FeatureCollection','features':sorted(result,key=lambda f:f['id'])}
    if len(canonical(normalized))>MAX_SOURCE_BYTES:
        raise ValueError('source exceeds size limit')
    return normalized


def create(collection, directed=False):
    if type(directed) is not bool:
        raise ValueError('directed must be boolean')
    source=_features(collection)
    locations=sorted({tuple(coord) for feature in source['features'] for coord in feature['geometry']['coordinates']})
    if len(locations)>MAX_NODES:
        raise ValueError('network exceeds node limit')
    ids={coord:i for i,coord in enumerate(locations)}
    links={}
    for feature in source['features']:
        coords=feature['geometry']['coordinates']
        for a,b in zip(coords,coords[1:]):
            x,y=ids[tuple(a)],ids[tuple(b)]
            edge=(x,y) if directed else tuple(sorted((x,y)))
            links.setdefault(edge,set()).add(feature['id'])
    edges=[{'source':a,'target':b,'length_m':_distance(locations[a],locations[b]),'features':sorted(links[(a,b)])}
           for a,b in sorted(links)]
    return wrap({'format_version':1,'kind':'geo-line-network','engine_version':abmseed.__version__,
                 'python_implementation':platform.python_implementation(),'python_version':platform.python_version(),
                 'directed':directed,'source':source,
                 'nodes':[{'id':i,'longitude':p[0],'latitude':p[1]} for i,p in enumerate(locations)],'edges':edges})


def inspect(record):
    value=verify(record)
    fields={'format_version','kind','engine_version','python_implementation','python_version','directed','source','nodes','edges'}
    if type(value) is not dict or set(value)!=fields or type(value['format_version']) is not int or value['format_version']!=1 or value['kind']!='geo-line-network':
        raise ValueError('invalid geographic network')
    if (value['engine_version'],value['python_implementation'],value['python_version']) != (abmseed.__version__,platform.python_implementation(),platform.python_version()):
        raise ValueError('network runtime differs')
    if canonical(create(value['source'],value['directed']))!=canonical(record):
        raise ValueError('network reconstruction differs')
    return copy.deepcopy(value)


def nodes(record): return inspect(record)['nodes']
def edges(record): return inspect(record)['edges']
def geojson(record): return inspect(record)['source']
def feature_ids(record): return [f['id'] for f in inspect(record)['source']['features']]


def _node(value, node):
    if type(node) is not int or not 0 <= node < len(value['nodes']):
        raise ValueError('invalid node ID')
    return node


def node(record, ident):
    value=inspect(record);return value['nodes'][_node(value,ident)]


def feature(record, ident):
    for row in inspect(record)['source']['features']:
        if row['id']==ident:return row
    raise ValueError('feature ID not present')


def graph_snapshot(record):
    value=inspect(record)
    return ns.create(value['directed'],len(value['nodes']),[],[[e['source'],e['target']] for e in value['edges']])


def bounds(record):
    points=nodes(record)
    return {'west':min(n['longitude'] for n in points),'south':min(n['latitude'] for n in points),
            'east':max(n['longitude'] for n in points),'north':max(n['latitude'] for n in points)}


def counts(record):
    value=inspect(record)
    return {'features':len(value['source']['features']),'nodes':len(value['nodes']),
            'edges':len(value['edges']),'directed':value['directed']}


def total_length(record):
    return math.fsum(e['length_m'] for e in edges(record))


def length_summary(record):
    values=[e['length_m'] for e in edges(record)]
    return {'count':len(values),'total_m':math.fsum(values),'mean_m':statistics.fmean(values),
            'median_m':statistics.median(values),'minimum_m':min(values),'maximum_m':max(values)}


def _adjacency(value, direction='out'):
    if direction not in ('out','in'):
        raise ValueError('direction must be out or in')
    result=[[] for _ in value['nodes']]
    for e in value['edges']:
        a,b=e['source'],e['target']
        if direction=='in' and value['directed']:a,b=b,a
        result[a].append((b,e['length_m']))
        if not value['directed']:result[b].append((a,e['length_m']))
    for row in result:row.sort()
    return result


def neighbors(record, ident, direction='out'):
    value=inspect(record);ident=_node(value,ident)
    return [{'node':node,'length_m':length} for node,length in _adjacency(value,direction)[ident]]


def degrees(record):
    value=inspect(record);out=_adjacency(value,'out');inc=_adjacency(value,'in')
    return [{'node':i,'out_degree':len(out[i]),'in_degree':len(inc[i])} for i in range(len(out))]


def edge(record, source, target):
    value=inspect(record);a,b=_node(value,source),_node(value,target)
    if not value['directed'] and b<a:a,b=b,a
    for row in value['edges']:
        if row['source']==a and row['target']==b:return row
    raise ValueError('edge not present')


def nearest_nodes(record, coordinate, count=1):
    value=inspect(record);coordinate=_coordinate(coordinate)
    if type(count) is not int or not 1 <= count <= len(value['nodes']):
        raise ValueError('count exceeds node count')
    ranked=[{'node':n['id'],'distance_m':_distance(coordinate,[n['longitude'],n['latitude']])} for n in value['nodes']]
    return sorted(ranked,key=lambda row:(row['distance_m'],row['node']))[:count]


def nearest_node(record, coordinate):
    return nearest_nodes(record,coordinate,1)[0]


def _dijkstra(value, source):
    source=_node(value,source);adjacency=_adjacency(value)
    distances={source:0.0};previous={};heap=[(0.0,source)]
    while heap:
        distance,current=heapq.heappop(heap)
        if distance!=distances[current]:continue
        for target,length in adjacency[current]:
            proposed=distance+length
            if target not in distances or proposed<distances[target]:
                distances[target]=proposed;previous[target]=current
                heapq.heappush(heap,(proposed,target))
    return distances,previous


def shortest_path(record, source, target):
    value=inspect(record);source,target=_node(value,source),_node(value,target)
    distances,previous=_dijkstra(value,source)
    if target not in distances:return None
    path=[target]
    while path[-1]!=source:path.append(previous[path[-1]])
    path.reverse()
    return {'nodes':path,'distance_m':distances[target]}


def shortest_distance(record, source, target):
    result=shortest_path(record,source,target)
    return result['distance_m'] if result is not None else None


def route_geojson(record, source, target):
    value=inspect(record);result=shortest_path(record,source,target)
    if result is None:return None
    coordinates=[[value['nodes'][i]['longitude'],value['nodes'][i]['latitude']] for i in result['nodes']]
    # GeoJSON LineStrings require two coordinates, including a zero-length route.
    if len(coordinates)==1:coordinates.append(list(coordinates[0]))
    return {'type':'Feature','properties':{'distance_m':result['distance_m']},
            'geometry':{'type':'LineString','coordinates':coordinates}}


def distances_from(record, source):
    value=inspect(record);distances,_=_dijkstra(value,source)
    return [{'node':i,'distance_m':distances.get(i)} for i in range(len(value['nodes']))]


def reachable_within(record, source, distance_m):
    value=inspect(record);limit=common._numeric(distance_m)
    if limit is None or limit<0:
        raise ValueError('distance must be finite and nonnegative')
    distances,_=_dijkstra(value,source)
    return [{'node':i,'distance_m':d} for i,d in sorted(distances.items(),key=lambda item:(item[1],item[0])) if d<=limit]


def select_bbox(record, west, south, east, north):
    value=inspect(record);a=_coordinate([west,south]);b=_coordinate([east,north])
    if a[0]>b[0] or a[1]>b[1]:
        raise ValueError('bounding box must be ordered and not cross the antimeridian')
    return [n['id'] for n in value['nodes'] if a[0]<=n['longitude']<=b[0] and a[1]<=n['latitude']<=b[1]]


def isolated_nodes(record):
    value=inspect(record);out=_adjacency(value);inc=_adjacency(value,'in')
    return [i for i in range(len(out)) if not out[i] and not inc[i]]


def weak_components(record):
    value=inspect(record);adj=[set() for _ in value['nodes']]
    for e in value['edges']:
        a,b=e['source'],e['target'];adj[a].add(b);adj[b].add(a)
    remaining=set(range(len(adj)));result=[]
    while remaining:
        root=min(remaining);remaining.remove(root);queue=deque([root]);part=[]
        while queue:
            current=queue.popleft();part.append(current)
            for target in sorted(adj[current] & remaining):
                remaining.remove(target);queue.append(target)
        result.append(sorted(part))
    return result


def strong_components(record):
    value=inspect(record)
    if not value['directed']:
        return weak_components(record)
    return ns.strong_components(graph_snapshot(record))


def density(record):
    value=inspect(record);n=len(value['nodes'])
    possible=n*(n-1) if value['directed'] else n*(n-1)//2
    return len(value['edges'])/possible if possible else None


def feature_length(record, ident):
    row=feature(record,ident)
    return math.fsum(_distance(a,b) for a,b in zip(row['geometry']['coordinates'],row['geometry']['coordinates'][1:]))


def feature_segments(record, ident):
    value=inspect(record);feature(record,ident)
    return [row for row in value['edges'] if ident in row['features']]


def write_nodes_csv(record, output):
    writer=csv.DictWriter(output,fieldnames=('id','longitude','latitude'),lineterminator='\n')
    writer.writeheader();writer.writerows(nodes(record))


def write_edges_csv(record, output):
    writer=csv.DictWriter(output,fieldnames=('source','target','length_m','features'),lineterminator='\n')
    writer.writeheader()
    for row in edges(record):
        writer.writerow({**row,'features':json.dumps(row['features'],ensure_ascii=False,separators=(',',':'))})


_NAMES=('inspect','nodes','edges','geojson','feature_ids','node','feature','graph_snapshot','bounds','counts',
        'total_length','length_summary','neighbors','degrees','edge','nearest_nodes','nearest_node','shortest_path',
        'shortest_distance','route_geojson','distances_from','reachable_within','select_bbox','isolated_nodes',
        'weak_components','strong_components','density','feature_length','feature_segments')
_OPERATIONS={name.replace('_','-'):globals()[name] for name in _NAMES}


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in (*_OPERATIONS,'create','nodes-csv','edges-csv','haversine','initial-bearing'):
        raise SystemExit('usage: python -m tools.experiment.geo_network OPERATION < request.json')
    request=load_json(sys.stdin)
    if type(request) is not dict:raise ValueError('request must be an object')
    command=sys.argv[1]
    if command in ('nodes-csv','edges-csv'):
        (write_nodes_csv if command=='nodes-csv' else write_edges_csv)(request['record'],sys.stdout)
    else:
        function={'create':create,'haversine':haversine,'initial-bearing':initial_bearing}.get(command,_OPERATIONS.get(command))
        json.dump(function(**request),sys.stdout,ensure_ascii=False,allow_nan=False)
        sys.stdout.write('\n')


if __name__=='__main__':
    main()
