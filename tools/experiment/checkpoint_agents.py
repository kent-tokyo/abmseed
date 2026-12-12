"""Export stable agents whose positions differ between two checkpoints."""
import csv
import sys
from .checkpoint_compare import compare
from .digest import load_json
from .schelling_checkpoint import restore


def write(left,right,output):
    compare(left,right)
    a,b=restore(left),restore(right)
    width=left['payload']['checkpoint']['width']
    cells=a.snapshot()
    writer=csv.writer(output,lineterminator='\n')
    writer.writerow(['agent_id','attribute','baseline_x','baseline_y','treatment_x','treatment_y'])
    for ident,(first,second) in enumerate(zip(a.agent_positions(),b.agent_positions())):
        if first != second:
            writer.writerow([ident,cells[first],first % width,first // width,second % width,second // width])


def main():
    data=load_json(sys.stdin)
    write(data['baseline'],data['treatment'],sys.stdout)


if __name__ == '__main__': main()
