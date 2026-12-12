"""Store checked checkpoints atomically on the local filesystem."""
import json
import os
from pathlib import Path
import tempfile
from .digest import load_json
from .schelling_checkpoint import restore


def load(path):
    with open(path, encoding='utf-8') as stream:
        envelope = load_json(stream)
    restore(envelope)
    return envelope


def save(path, envelope, *, overwrite=False):
    """Write in the destination directory; an existing file is kept by default."""
    if type(overwrite) is not bool:
        raise ValueError('overwrite must be a boolean')
    restore(envelope)
    destination = Path(path)
    data = json.dumps(envelope, ensure_ascii=False, allow_nan=False, indent=2).encode('utf-8') + b'\n'
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.abmseed-', delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temp, destination)
        else:
            os.link(temp, destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
