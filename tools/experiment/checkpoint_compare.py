"""Compare two checked Schelling states at the same tick.

Equal dimensions, tick and seed are required. Matching fields do not prove
that checkpoints share an ancestor. Agent positions are compared by stable ID.
"""
import json
import sys
from .digest import load_json
from .schelling_checkpoint import restore


def compare(left,right):
    a,b=restore(left),restore(right)
    x,y=left['payload']['checkpoint'],right['payload']['checkpoint']
    for key in ('width','height','tick','seed'):
        if x[key] != y[key]: raise ValueError(f'checkpoints differ in {key}')
    ap,bp=a.agent_positions(),b.agent_positions()
    if len(ap) != len(bp): raise ValueError('populations differ')
    ac,bc=a.snapshot(),b.snapshot()
    if any(ac[i] != bc[j] for i,j in zip(ap,bp)):
        raise ValueError('agent attributes differ')
    return {'format_version':1,'baseline_digest':left['digest'],'treatment_digest':right['digest'],
            'tick':x['tick'],'baseline_threshold':x['threshold'],'treatment_threshold':y['threshold'],
            'population':len(ap),'agents_moved':sum(i!=j for i,j in zip(ap,bp)),
            'different_cells':sum(i!=j for i,j in zip(ac,bc))}


def main():
    data=load_json(sys.stdin)
    json.dump(compare(data['baseline'],data['treatment']),sys.stdout,indent=2,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
