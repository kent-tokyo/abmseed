"""Atomic local file publication for experiment artifacts."""

import os
from pathlib import Path
import tempfile


def write_atomic(path, data, *, overwrite, prefix):
    """Write bytes in the destination directory and publish them atomically."""
    destination = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=prefix, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
