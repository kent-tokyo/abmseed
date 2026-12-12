"""Create and advance Schelling checkpoint files."""
import argparse
import json
import sys
from . import checkpoint_storage as storage
from .schelling_checkpoint import advance, create


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('create')
    start.add_argument('output')
    for name, default in (('width',32),('height',32),('density',80),('threshold',40),('seed',17)):
        start.add_argument('--'+name, type=int, default=default)
    step = commands.add_parser('advance')
    step.add_argument('input');step.add_argument('output');step.add_argument('--steps',type=int,required=True)
    step.add_argument('--overwrite',action='store_true')
    args=parser.parse_args(argv)
    if args.command == 'create':
        state=create(args.width,args.height,args.density,args.threshold,args.seed)
        storage.save(args.output,state)
    else:
        state=storage.load(args.input)
        result=advance(state,args.steps)
        storage.save(args.output,result['checkpoint'],overwrite=args.overwrite)
        json.dump(result['statistics'],sys.stdout,allow_nan=False)
        sys.stdout.write('\n')


if __name__ == '__main__': main()
