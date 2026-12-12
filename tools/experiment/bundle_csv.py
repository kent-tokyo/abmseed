"""Export verified bundle candidate scores as CSV.

Validates the digest and derived data before producing output. The digest does
not authenticate source or guarantee that the simulations were recomputed.
"""
import io
import sys
from .bundle import inspect
from .calibration_csv import write
from .digest import load_json


def export(envelope):
    payload = inspect(envelope)
    scored = {'evaluation':payload['evaluation'], 'scores':payload['scores']}
    output = io.StringIO(newline='')
    write(scored, output)
    return output.getvalue()


def main(): sys.stdout.write(export(load_json(sys.stdin)))


if __name__ == '__main__': main()
