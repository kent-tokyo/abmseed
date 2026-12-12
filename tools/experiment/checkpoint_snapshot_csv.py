"""Export one checked Schelling state as a CSV row per stable agent ID."""
import csv
import sys
from .digest import load_json
from .schelling_checkpoint import restore


def write(envelope,output):
    model=restore(envelope)
    checkpoint=envelope['payload']['checkpoint']
    width=checkpoint['width'];cells=model.snapshot()
    writer=csv.writer(output,lineterminator='\n')
    writer.writerow(['agent_id','attribute','x','y','tick'])
    for ident,cell in enumerate(model.agent_positions()):
        writer.writerow([ident,cells[cell],cell%width,cell//width,checkpoint['tick']])


def main(): write(load_json(sys.stdin),sys.stdout)


if __name__ == '__main__': main()
