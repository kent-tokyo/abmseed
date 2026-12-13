"""Output helpers shared by experiment command-line tools."""

import json


def write_json(value, stream):
    """Write formatted JSON followed by a newline, rejecting nonfinite numbers."""
    json.dump(value, stream, indent=2, allow_nan=False)
    stream.write("\n")
