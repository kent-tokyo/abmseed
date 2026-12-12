# Reproducible Schelling experiments

These repository tools use the installed `abmseed` Python wheel and Python's
standard library. Run the commands from the repository root. The tools are
repository examples and are not installed as part of the wheel.

Create a record and replay it. The record retains a 64-bit seed as decimal text
and checks the engine version, algorithm and initial-grid fingerprint on replay.

```sh
python -m tools.experiment.record create --width 32 --height 32 --seed 17 --steps 30 > record.json
python -m tools.experiment.record replay < record.json > replay.json
```

Attach provenance when you know the source revision. The revision and dirty
flag are supplied by the caller. They are not verified against the installed
wheel. Preserve uncommitted changes separately when using `--dirty`.

```sh
python -m tools.experiment.provenance create --revision YOUR_FULL_GIT_OBJECT_ID < record.json > envelope.json
python -m tools.experiment.provenance replay < envelope.json > replay.json
```

Create records for explicit seeds, compare conditions, and select trials with
the largest absolute final difference. The interval in `comparison.json` is
provided by the engine's paired bootstrap, and missing shares are omitted from
that interval. Selection is exploratory and does not establish significance.

```sh
printf '[1,2,"18446744073709551615"]' | python -m tools.experiment.batch_records > records.jsonl
python -m tools.experiment.compare_records < records.jsonl > comparison.json
python -m tools.experiment.comparison_csv < comparison.json > comparison.csv
python -m tools.experiment.rank_pairs --limit 2 < comparison.json > selected.jsonl
python -m tools.experiment.batch_replay < selected.jsonl > replays.jsonl
```

Read one selected record to inspect decisions or a sampled time series. Decision
rows are ordered by tick and stable agent ID. Both commands validate the record
by replaying it before running the requested analysis, which doubles simulation
work. `batch_replay` writes incrementally and stops at the first bad line. Treat
its output as complete only when the command succeeds.

```sh
python -m tools.experiment.decision_trace < record.json > decisions.jsonl
python -m tools.experiment.paired_series --interval 5 < record.json > series.csv
```

A dirty source tree or a recorded revision alone cannot reconstruct source or
dependencies. Keep the wheel, source changes, input records and analysis code
with the outputs when another researcher must reproduce the experiment.

For parameter exploration, see [Latin hypercube calibration](latin-hypercube-guide.md).

For portable reports and replay checks, see [calibration bundles](bundle-guide.md).

For long runs and condition forks, see [checkpoint workflows](checkpoint-guide.md).
