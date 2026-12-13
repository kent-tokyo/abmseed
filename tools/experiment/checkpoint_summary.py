"""Inspect a checked Schelling checkpoint without advancing its state."""
import sys
from .cli_output import write_json
from .digest import load_json
from .schelling_checkpoint import restore


def summarize(envelope):
    model=restore(envelope)
    state=envelope['payload']['checkpoint']
    return {'format_version':1,'digest':envelope['digest'],'engine_version':state['engine_version'],
            'width':state['width'],'height':state['height'],'seed':state['seed'],'tick_decimal':state['tick'],
            'threshold':state['threshold'],'statistics':model.step(0)}


def main():
    write_json(summarize(load_json(sys.stdin)), sys.stdout)


if __name__ == '__main__': main()
