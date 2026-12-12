"""Resume a checkpoint in atomic chunks until an absolute tick."""
import argparse
import json
import sys
from .checkpoint_runner import run


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoint')
    parser.add_argument('--target',type=int,required=True)
    parser.add_argument('--interval',type=int,required=True)
    args=parser.parse_args(argv)
    json.dump(run(args.checkpoint,args.target,args.interval),sys.stdout,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__': main()
