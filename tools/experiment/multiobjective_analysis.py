"""Deterministic Pareto analysis of explicitly evaluated candidate objectives."""
import copy
import csv
from fractions import Fraction
import json
import math
import sys

from .record_version import is_version_one
from . import paired_metric_series as common
from .digest import canonical, load_json, verify, wrap

MAX_CANDIDATES = 1000
MAX_OBJECTIVES = 16
MAX_PAIR_WORK = 2_000_000
MAX_VALUE = 1e100


def _number(value, name):
    number = common._numeric(value)
    if number is None or abs(number) > MAX_VALUE:
        raise ValueError(f'{name} must be finite and within supported range')
    return number


def _spec(spec):
    if type(spec) is not dict or set(spec) != {'model','objectives','candidates'}:
        raise ValueError('invalid multiobjective specification')
    model = common._name(spec['model'])
    objectives = spec['objectives']
    if type(objectives) is not list or not 1 <= len(objectives) <= MAX_OBJECTIVES:
        raise ValueError('invalid objective count')
    names, clean_objectives = set(), []
    for objective in objectives:
        if type(objective) is not dict or set(objective) != {'name','direction'}:
            raise ValueError('invalid objective fields')
        name = common._name(objective['name'])
        if name in names or objective['direction'] not in ('min','max'):
            raise ValueError('objectives must have unique names and min/max directions')
        names.add(name)
        clean_objectives.append({'name':name,'direction':objective['direction']})
    candidates = spec['candidates']
    if type(candidates) is not list or not 1 <= len(candidates) <= MAX_CANDIDATES:
        raise ValueError('invalid candidate count')
    if len(candidates)*len(candidates)*len(objectives) > MAX_PAIR_WORK:
        raise ValueError('pairwise analysis exceeds work limit')
    ids, clean_candidates = set(), []
    for candidate in candidates:
        if type(candidate) is not dict or set(candidate) != {'id','parameters','values'}:
            raise ValueError('invalid candidate fields')
        ident = common._name(candidate['id'])
        if ident in ids:
            raise ValueError('candidate IDs must be distinct')
        ids.add(ident)
        if type(candidate['parameters']) is not dict:
            raise ValueError('candidate parameters must be an object')
        canonical(candidate['parameters'])
        if type(candidate['values']) is not dict or set(candidate['values']) != names:
            raise ValueError('candidate values must cover every objective')
        values = {o['name']:_number(candidate['values'][o['name']],o['name']) for o in clean_objectives}
        clean_candidates.append({'id':ident,'parameters':copy.deepcopy(candidate['parameters']),'values':values})
    return {'model':model,'objectives':clean_objectives,'candidates':clean_candidates}


def create(spec):
    return wrap({'format_version':1,'kind':'multiobjective-analysis','specification':_spec(spec)})


def inspect(record):
    value=verify(record)
    if (type(value) is not dict or set(value) != {'format_version','kind','specification'} or
            not is_version_one(value['format_version']) or value['kind'] != 'multiobjective-analysis'):
        raise ValueError('invalid multiobjective record')
    if canonical(create(value['specification'])) != canonical(record):
        raise ValueError('noncanonical multiobjective record')
    return copy.deepcopy(value)


def _data(record):
    spec=inspect(record)['specification']
    objectives=spec['objectives'];candidates=spec['candidates']
    points=[[c['values'][o['name']] * (1 if o['direction']=='min' else -1) for o in objectives] for c in candidates]
    return spec,points


def _index(spec, ident):
    for i,row in enumerate(spec['candidates']):
        if row['id']==ident:
            return i
    raise ValueError('candidate ID not present')


def candidates(record):
    return inspect(record)['specification']['candidates']


def objectives(record):
    return inspect(record)['specification']['objectives']


def candidate(record, ident):
    spec,_=_data(record)
    return spec['candidates'][_index(spec,ident)]


def _weak(a,b):
    return all(x<=y for x,y in zip(a,b))


def _dominates(a,b):
    return _weak(a,b) and any(x<y for x,y in zip(a,b))


def weakly_dominates(record, left, right):
    spec,points=_data(record)
    return _weak(points[_index(spec,left)],points[_index(spec,right)])


def dominates(record, left, right):
    spec,points=_data(record)
    return _dominates(points[_index(spec,left)],points[_index(spec,right)])


def relation(record, left, right):
    spec,points=_data(record);a,b=points[_index(spec,left)],points[_index(spec,right)]
    if a==b: return 'equal'
    if _dominates(a,b): return 'left-dominates'
    if _dominates(b,a): return 'right-dominates'
    return 'tradeoff'


def tradeoffs(record, left, right):
    spec,points=_data(record);a,b=points[_index(spec,left)],points[_index(spec,right)]
    return [{'objective':obj['name'],'left':spec['candidates'][_index(spec,left)]['values'][obj['name']],
             'right':spec['candidates'][_index(spec,right)]['values'][obj['name']],
             'right_minus_left':spec['candidates'][_index(spec,right)]['values'][obj['name']]-spec['candidates'][_index(spec,left)]['values'][obj['name']],
             'right_result':'better' if b[i]<a[i] else 'worse' if b[i]>a[i] else 'equal'}
            for i,obj in enumerate(spec['objectives'])]


def _layers(spec, points):
    n=len(points);out=[[] for _ in points];incoming=[0]*n
    for i in range(n):
        for j in range(i+1,n):
            if _dominates(points[i],points[j]):
                out[i].append(j);incoming[j]+=1
            elif _dominates(points[j],points[i]):
                out[j].append(i);incoming[i]+=1
    active=[i for i in range(n) if incoming[i]==0]
    result=[]
    while active:
        active.sort();result.append(active)
        following=[]
        for i in active:
            for j in out[i]:
                incoming[j]-=1
                if incoming[j]==0: following.append(j)
        active=following
    return result


def front(record):
    spec,points=_data(record)
    first=_layers(spec,points)[0]
    return [spec['candidates'][i]['id'] for i in first]


def layers(record):
    spec,points=_data(record)
    return [[spec['candidates'][i]['id'] for i in layer] for layer in _layers(spec,points)]


def ranks(record):
    spec,points=_data(record);ranks_by_index={}
    for rank,layer in enumerate(_layers(spec,points)):
        for index in layer:ranks_by_index[index]=rank
    return [{'id':row['id'],'rank':ranks_by_index[i]} for i,row in enumerate(spec['candidates'])]


def dominators(record, ident):
    spec,points=_data(record);target=_index(spec,ident)
    return [row['id'] for i,row in enumerate(spec['candidates']) if _dominates(points[i],points[target])]


def dominated(record, ident):
    spec,points=_data(record);target=_index(spec,ident)
    return [row['id'] for i,row in enumerate(spec['candidates']) if _dominates(points[target],points[i])]


def dominance_counts(record):
    spec,points=_data(record)
    return [{'id':row['id'], 'dominates':sum(_dominates(points[i],other) for other in points),
             'dominated_by':sum(_dominates(other,points[i]) for other in points)}
            for i,row in enumerate(spec['candidates'])]


def dominance_matrix(record):
    spec,points=_data(record)
    return {'ids':[r['id'] for r in spec['candidates']],
            'matrix':[[_dominates(a,b) for b in points] for a in points]}


def crowding(record, rank=0):
    spec,points=_data(record);all_layers=_layers(spec,points)
    if type(rank) is not int or not 0 <= rank < len(all_layers):
        raise ValueError('rank is not present')
    layer=all_layers[rank];dist={i:0.0 for i in layer};boundary=set()
    for axis in range(len(spec['objectives'])):
        order=sorted(layer,key=lambda i:(points[i][axis],i))
        low,high=points[order[0]][axis],points[order[-1]][axis]
        if low==high: continue
        boundary.update(i for i in order if points[i][axis] in (low,high))
        for j in range(1,len(order)-1):
            difference=points[order[j+1]][axis]-points[order[j-1]][axis]
            contribution=difference/(high-low)
            if difference and contribution==0:
                raise ValueError('crowding distance is not representable')
            dist[order[j]]+=contribution
    return [{'id':spec['candidates'][i]['id'],'boundary':i in boundary,'distance':None if i in boundary else dist[i]}
            for i in layer]


def ranges(record):
    spec,points=_data(record);result=[]
    for i,obj in enumerate(spec['objectives']):
        raw=[row['values'][obj['name']] for row in spec['candidates']]
        low,high=min(raw),max(raw)
        result.append({'objective':obj['name'],'direction':obj['direction'],'minimum':low,'maximum':high,
                       'ideal':low if obj['direction']=='min' else high,'nadir':high if obj['direction']=='min' else low})
    return result


def ideal(record):
    return {row['objective']:row['ideal'] for row in ranges(record)}


def nadir(record):
    return {row['objective']:row['nadir'] for row in ranges(record)}


def _normalized(spec,points):
    lows=[min(point[i] for point in points) for i in range(len(spec['objectives']))]
    highs=[max(point[i] for point in points) for i in range(len(spec['objectives']))]
    result=[]
    for point in points:
        row=[]
        for i,value in enumerate(point):
            normalized=(value-lows[i])/(highs[i]-lows[i]) if highs[i]!=lows[i] else 0.0
            if lows[i] < value < highs[i] and normalized in (0.0,1.0):
                raise ValueError('objective normalization loses a distinct value')
            row.append(normalized)
        result.append(row)
    return result


def normalized(record):
    spec,points=_data(record);data=_normalized(spec,points)
    return [{'id':row['id'],'values':{o['name']:data[i][j] for j,o in enumerate(spec['objectives'])}}
            for i,row in enumerate(spec['candidates'])]


def _weights(spec, weights):
    names={o['name'] for o in spec['objectives']}
    if type(weights) is not dict or set(weights)!=names:
        raise ValueError('weights must cover every objective')
    raw=[_number(weights[o['name']],'weight') for o in spec['objectives']]
    if any(w<0 for w in raw) or not any(raw):
        raise ValueError('weights must be nonnegative and not all zero')
    scale=max(raw);scaled=[w/scale for w in raw];total=math.fsum(scaled)
    result=[w/total for w in scaled]
    if any(w>0 and normalized==0 for w,normalized in zip(raw,result)):
        raise ValueError('weight normalization loses a positive weight')
    return result


def _weighted_products(weights, values):
    products = [weight*value for weight,value in zip(weights,values)]
    if any(weight>0 and value>0 and product==0 for weight,value,product in zip(weights,values,products)):
        raise ValueError('weighted contribution is not representable')
    return products


def weighted_sum(record, weights):
    spec,points=_data(record);weight=_weights(spec,weights);normalized_points=_normalized(spec,points)
    result=[{'id':row['id'],'score':math.fsum(_weighted_products(weight,normalized_points[i]))}
            for i,row in enumerate(spec['candidates'])]
    return sorted(result,key=lambda row:row['score'])


def weighted_chebyshev(record, weights):
    spec,points=_data(record);weight=_weights(spec,weights);normalized_points=_normalized(spec,points)
    result=[{'id':row['id'],'score':max(_weighted_products(weight,normalized_points[i]))}
            for i,row in enumerate(spec['candidates'])]
    return sorted(result,key=lambda row:row['score'])


def distance_to_ideal(record, norm='euclidean'):
    if norm not in ('euclidean','manhattan'):
        raise ValueError('norm must be euclidean or manhattan')
    spec,points=_data(record);data=_normalized(spec,points)
    result=[{'id':row['id'],'distance':math.hypot(*data[i]) if norm=='euclidean' else math.fsum(data[i])}
            for i,row in enumerate(spec['candidates'])]
    return sorted(result,key=lambda row:row['distance'])


def lexicographic(record, order):
    spec,points=_data(record)
    names=[o['name'] for o in spec['objectives']]
    if type(order) is not list or any(type(x) is not str for x in order) or len(order)!=len(names) or set(order)!=set(names):
        raise ValueError('order must list every objective exactly once')
    indices=[names.index(name) for name in order]
    return [spec['candidates'][i]['id'] for i in sorted(range(len(points)),key=lambda i:tuple(points[i][j] for j in indices))]


def feasible(record, bounds):
    spec,_=_data(record)
    if type(bounds) is not dict or not set(bounds) <= {o['name'] for o in spec['objectives']}:
        raise ValueError('bounds contain unknown objectives')
    checked={}
    for name,limit in bounds.items():
        if type(limit) is not dict or not limit or not set(limit) <= {'min','max'}:
            raise ValueError('each bound must contain min, max or both')
        checked[name]={key:_number(value,'bound') for key,value in limit.items()}
        if 'min' in checked[name] and 'max' in checked[name] and checked[name]['min']>checked[name]['max']:
            raise ValueError('minimum bound exceeds maximum')
    return [row['id'] for row in spec['candidates'] if all(
        ('min' not in limit or row['values'][name]>=limit['min']) and
        ('max' not in limit or row['values'][name]<=limit['max']) for name,limit in checked.items())]


def best_by_objective(record, objective):
    spec,_=_data(record)
    matches=[o for o in spec['objectives'] if o['name']==objective]
    if not matches: raise ValueError('objective not present')
    raw=[r['values'][objective] for r in spec['candidates']]
    best=(min if matches[0]['direction']=='min' else max)(raw)
    return {'objective':objective,'value':best,'ids':[r['id'] for r in spec['candidates'] if r['values'][objective]==best]}


def _hypervolume(points, reference):
    # Exact binary ratios avoid losing narrow exclusive areas to cancellation.
    refx,refy=map(Fraction,reference)
    height=refy;area=Fraction(0)
    for x,y in sorted((Fraction(x),Fraction(y)) for x,y in points):
        if y<height:
            area+=(refx-x)*(height-y)
            height=y
    return area


def _represent_area(area):
    try:
        value=float(area)
    except OverflowError:
        raise ValueError('hypervolume is not representable') from None
    if not math.isfinite(value) or (area and value==0):
        raise ValueError('hypervolume is not representable')
    return value


def _reference(spec, points, reference):
    if len(spec['objectives'])!=2 or type(reference) is not dict or set(reference)!={o['name'] for o in spec['objectives']}:
        raise ValueError('hypervolume requires a two-objective reference')
    ref=[_number(reference[o['name']],'reference')*(1 if o['direction']=='min' else -1) for o in spec['objectives']]
    if any(any(point[i]>ref[i] for i in range(2)) for point in points):
        raise ValueError('reference must be no better than every candidate')
    return ref


def hypervolume_2d(record, reference):
    spec,points=_data(record);return _represent_area(_hypervolume(points,_reference(spec,points,reference)))


def hypervolume_contributions_2d(record, reference):
    spec,points=_data(record);ref=_reference(spec,points,reference)
    if len(points)>200: raise ValueError('hypervolume contribution work limit exceeded')
    total=_hypervolume(points,ref)
    return [{'id':row['id'],'contribution':_represent_area(total-_hypervolume(points[:i]+points[i+1:],ref))}
            for i,row in enumerate(spec['candidates'])]


def select(record, ids):
    spec,_=_data(record)
    if type(ids) is not list or not ids or any(type(x) is not str for x in ids) or len(ids)!=len(set(ids)):
        raise ValueError('IDs must be a nonempty distinct array')
    selected=set(ids)
    if not selected <= {row['id'] for row in spec['candidates']}:
        raise ValueError('candidate ID not present')
    subset=copy.deepcopy(spec)
    subset['candidates']=[row for row in spec['candidates'] if row['id'] in selected]
    return {'source_digest':record['digest'],'record':create(subset)}


def write_csv(record, output):
    spec,_=_data(record);names=[o['name'] for o in spec['objectives']]
    writer=csv.writer(output,lineterminator='\n');writer.writerow(['id']+names)
    for row in spec['candidates']:
        writer.writerow([row['id']]+[row['values'][name] for name in names])


_NAMES=('inspect','candidates','objectives','candidate','weakly_dominates','dominates','relation','tradeoffs',
        'front','layers','ranks','dominators','dominated','dominance_counts','dominance_matrix','crowding',
        'ranges','ideal','nadir','normalized','weighted_sum','weighted_chebyshev','distance_to_ideal',
        'lexicographic','feasible','best_by_objective','hypervolume_2d','hypervolume_contributions_2d','select')
_OPERATIONS={name.replace('_','-'):globals()[name] for name in _NAMES}


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in (*_OPERATIONS,'create','csv'):
        raise SystemExit('usage: python -m tools.experiment.multiobjective_analysis OPERATION < request.json')
    request=load_json(sys.stdin)
    if type(request) is not dict: raise ValueError('request must be an object')
    if sys.argv[1]=='csv':
        write_csv(request['record'],sys.stdout)
    else:
        result=create(request['spec']) if sys.argv[1]=='create' else _OPERATIONS[sys.argv[1]](**request)
        json.dump(result,sys.stdout,ensure_ascii=False,allow_nan=False)
        sys.stdout.write('\n')


if __name__=='__main__':
    main()
