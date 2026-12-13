# Multi-seed checkpoint experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

These repository tools require an installed `abmseed` Python wheel. Run them
from the repository root and retain the exact wheel and source with results.
Each batch embeds all grids and agent positions, so large grids or many seeds
can require substantial memory and disk space.

Create a batch and advance every replica to an absolute tick. A complete batch
is saved after each chunk. If interrupted, run the same resume command again.

```sh
python -m tools.experiment.checkpoint_batch_file create batch.json --width 32 --height 32 --density 80 --threshold 30 --seeds 1 2 3
python -m tools.experiment.checkpoint_batch_file resume batch.json --target 100 --interval 10
python -m tools.experiment.checkpoint_batch_file summary batch.json
python -m tools.experiment.checkpoint_batch_file fork batch.json treatment.json --threshold 45
```

Files are written through a temporary file in the destination directory. New
files do not overwrite existing files. Chunked resume atomically replaces the
batch after each completed chunk. It does not serialize concurrent writers or
fsync directory metadata, so use one writer per file and keep backups.

The `checkpoint_batch` module also reads a JSON value on standard input. Its
commands provide creation, inspection, advancement, threshold forks, selection,
combination, paired comparison, first divergence, summary and CSV export. `extract` returns one
replica with its source index and digest. `split` partitions a batch into
ordered parts with source index maps.

```sh
python -m tools.experiment.checkpoint_batch inspect < batch.json > inspected.json
python -m tools.experiment.checkpoint_batch csv < batch.json > agents-summary.csv
```

For commands requiring multiple values, pass a JSON object. The example below
compares the two states at the moment of the fork. Advance both to the same
later tick to compare evolved states.

```python
import json
from pathlib import Path

a = json.loads(Path('batch.json').read_text())
b = json.loads(Path('treatment.json').read_text())
Path('paired.json').write_text(json.dumps({'baseline': a, 'treatment': b}))
```

```sh
python -m tools.experiment.checkpoint_batch compare < paired.json > comparison.json
python -m tools.experiment.checkpoint_batch_report < paired.json > comparison.html
```

The report is a static, offline HTML file containing both complete batches. It
does not rerun simulations or verify edits made to the HTML. JSON digests detect
changes but do not authenticate an author or prove binary identity. The stored
initial density is supplied when the batch is created and is not independently
proved by a later checkpoint.

The Python `select` operation returns a source digest and index mapping. The
`combine` operation preserves input order and returns source digests and counts.
Both create new batches and renumber their entries. `verify_trajectory`
recomputes all replicas from a supplied initial batch and compares the final
digest. `divergence` requires identical starting grids and agent positions.
Matching fields do not prove common ancestry.

Repeated seeds are retained as separate replicas in runs and summaries. The
paired bootstrap interval rejects repeated seeds because they are not
independent replications. The interval captures simulation-seed variation and
does not account for selection or empirical measurement error. This workflow
does not validate the model against independent real-world observations.
