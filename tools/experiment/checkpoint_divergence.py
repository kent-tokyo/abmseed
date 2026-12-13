"""Find first decision and movement differences after a checkpoint fork.

Both checked states must have identical initial grids and ID positions, tick,
seed and dimensions. A matching state does not prove shared provenance.
"""
import json
import sys
from .checkpoint_steps import check_tick_advance
from .checkpoint_compare import compare
from .digest import load_json
from .schelling_checkpoint import capture, restore


def find(left,right,steps):
    if isinstance(steps,bool) or not isinstance(steps,int) or not 0 <= steps <= 2**32-1:
        raise ValueError('steps must fit in u32')
    same=compare(left,right)
    if same['agents_moved'] or same['different_cells']:
        raise ValueError('starting states differ')
    start=int(same['tick'])
    check_tick_advance(start, steps)
    a,b=restore(left),restore(right)
    decision=movement=None
    for offset in range(1,steps+1):
        aa,bb=a.step_traced(),b.step_traced()
        if len(aa)!=len(bb): raise ValueError('populations differ')
        for x,y in zip(aa,bb):
            if x['id']!=y['id']: raise ValueError('agent IDs differ')
            item={'tick':start+offset,'baseline':x,'treatment':y}
            if decision is None and x!=y: decision=item
            xpos=x['target'] if x['moved'] else x['from']
            ypos=y['target'] if y['moved'] else y['from']
            if movement is None and xpos!=ypos: movement=item
    return {'format_version':1,'start_tick':str(start),'steps':steps,'first_decision':decision,
            'first_decision_tick_decimal':str(decision['tick']) if decision is not None else None,
            'first_movement':movement,
            'first_movement_tick_decimal':str(movement['tick']) if movement is not None else None,
            'baseline':capture(a),'treatment':capture(b)}


def main():
    data=load_json(sys.stdin)
    json.dump(find(data['baseline'],data['treatment'],data['steps']),sys.stdout,indent=2,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
