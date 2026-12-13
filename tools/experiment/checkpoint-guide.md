# Save, resume and compare Schelling experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

These repository tools use the installed `abmseed` Python wheel. Run commands
from the repository root and retain the exact wheel and source with results.

Create a checkpoint, then advance it in atomic chunks to an absolute tick.
The output file is updated only after each completed chunk. If execution is
interrupted, rerun the command and it starts from the last saved checkpoint.

```sh
python -m tools.experiment.checkpoint_cli create run.json --width 32 --height 32 --density 80 --threshold 30 --seed 17
python -m tools.experiment.checkpoint_resume run.json --target 100 --interval 10
```

The storage operation writes a temporary file in the destination directory,
flushes it and atomically replaces the destination. It does not serialize
concurrent writers or guarantee directory metadata survives a power failure.
Use one writer per checkpoint. To create a new file, existing destinations are
refused. The `advance` command supports explicit `--overwrite` when replacing.

Create a second condition from a saved state. The fork keeps the grid, tick,
seed and agent IDs while changing the threshold for subsequent steps. The last
step's move count describes the state before the fork until the next step.

```sh
python -m tools.experiment.checkpoint_fork_cli run.json treatment.json --threshold 45
python -m tools.experiment.checkpoint_resume treatment.json --target 120 --interval 10
```

`checkpoint_summary` reads a checkpoint JSON from standard input. The
`checkpoint_snapshot_csv` command writes stable agent IDs, attributes and
coordinates. The `checkpoint_compare` and `checkpoint_agents` commands read a
JSON object with `baseline` and `treatment` checkpoint envelopes. Comparison
requires equal tick, dimensions and seed and checks matching agent attributes.
Those matches do not prove that two files share an ancestor.

`checkpoint_fork_record create` reads an object with `checkpoint` and
`threshold` and produces a digest-protected fork record. Pass that record and
`steps` to `checkpoint_fork_replay create` to retain first decision and movement
differences and final states. Its `check` command reruns the simulations.
`checkpoint_report` accepts the same input and generates a static offline HTML
report with the full record and outcomes. It does not contain the engine or
verify later edits in a browser.

SHA-256 digests detect changes to saved JSON but do not authenticate an author,
prove binary identity or establish that the model fits empirical observations.
