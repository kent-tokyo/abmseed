"""Save a threshold fork to a separate checkpoint file."""
import argparse
from .checkpoint_fork import fork
from .checkpoint_storage import load, save


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input');parser.add_argument('output')
    parser.add_argument('--threshold',type=int,required=True)
    args=parser.parse_args(argv)
    # The storage layer refuses existing destinations, including the input.
    save(args.output,fork(load(args.input),args.threshold))


if __name__ == '__main__': main()
