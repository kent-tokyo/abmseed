"""Output helpers shared by experiment command-line tools."""

import json


def write_json(value, stream, *, ensure_ascii=True):
    """Write formatted JSON followed by a newline, rejecting nonfinite numbers."""
    json.dump(value, stream, indent=2, ensure_ascii=ensure_ascii, allow_nan=False)
    stream.write("\n")
