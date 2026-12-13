"""Store checked checkpoints atomically on the local filesystem."""
from .storage import write_atomic
import json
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
    data = json.dumps(envelope, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"
    write_atomic(path, data, overwrite=overwrite, prefix=".abmseed-")
