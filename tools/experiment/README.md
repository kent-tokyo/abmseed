# Experiment tools

These repository tools use the installed `abmseed` Python wheel and Python's
standard library. Run the commands from the repository root. The tools are
repository examples and are not installed as part of the wheel.

Follow the [Python setup](../../README.md#python) first. Keep the virtual
environment active. The examples below write files in the current directory.
Use a fresh checkout or change the output names to preserve previous runs.

## Replay a Schelling experiment

Create a record and replay it. The record retains a 64-bit seed as decimal text
and checks the engine version, algorithm and initial-grid fingerprint on replay.

```sh
python -m tools.experiment.record create --width 32 --height 32 --seed 17 --steps 30 > record.json
python -m tools.experiment.record replay < record.json > replay.json
```

## Record the source revision

Attach provenance when you know the source revision. The command below assumes the wheel was built from a clean checkout at HEAD. The revision and dirty
flag are supplied by the caller. They are not verified against the installed
wheel. Preserve uncommitted changes separately when using `--dirty`.

```sh
python -m tools.experiment.provenance create --revision "$(git rev-parse HEAD)" < record.json > envelope.json
python -m tools.experiment.provenance replay < envelope.json > replay.json
```

## Compare several seeds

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

## Inspect one run

Read the original `record.json` to inspect decisions or a sampled time series. Decision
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

## Choose a guide

A record specifies how to repeat a run from the beginning. A checkpoint
captures state at a particular tick. To change a parameter halfway through
a run, save a checkpoint and fork it. To compare two conditions from tick
zero, keep the seed fixed and change the parameter in the initial conditions.

### Resume and branch simulations

- [Save, resume and compare Schelling experiments](checkpoint-guide.md)
- [Multi-seed checkpoint experiments](checkpoint-batch-guide.md)
- [Spatial analysis of Schelling checkpoints](checkpoint-spatial-guide.md)
- [Paired fork decision traces](fork-trace-analysis-guide.md)
- [Offline fork replay HTML](fork-replay-html-guide.md)

### Run other models

- [Replayable Exchange experiments](exchange-experiment-guide.md)
- [Wealth and poverty indicators](wealth-indicators-guide.md)
- [Replayable market experiments](market-experiment-guide.md)
- [Replayable market sessions](market-session-guide.md)
- [Replayable Flock experiments](flock-experiment-guide.md)
- [Replayable Crowd experiments](crowd-experiment-guide.md)
- [Run a custom Python model](custom-model-batch-guide.md)
- [Checkpoint and branch a custom Python model](custom-model-checkpoint-guide.md)

### Build and analyze networks

- [Network topology generators](network-generators-guide.md)
- [GeoJSON line networks](geo-network-guide.md)
- [Save graph topology and export nodes and edges](network-snapshot-guide.md)
- [Transform graphs and analyze paths, clusters and bridges](network-analysis-guide.md)
- [Network distance, centrality, and partition metrics](network-metrics-guide.md)
- [Network interventions](network-interventions-guide.md)
- [Reproducible network SIR experiments](network-sir-guide.md)

### Design experiments and measure sensitivity

- [Full-factorial parameter screening](factorial-screening-guide.md)
- [Latin hypercube calibration example](latin-hypercube-guide.md)
- [Morris elementary-effects screening](morris-sensitivity-guide.md)
- [Variance-based sensitivity for Schelling experiments](sobol-sensitivity-guide.md)
- [Multiobjective experiment analysis](multiobjective-analysis-guide.md)

### Fit models and validate predictions

- [Empirical observation datasets](observation-dataset-guide.md)
- [Fit metrics for observed and simulated data](fit-metrics-guide.md)
- [Calibrate against observed time series](observed-calibration-guide.md)
- [Discrete Bayesian calibration](bayesian-calibration-guide.md)
- [Chronological validation of observed time series](rolling-validation-guide.md)
- [Paired holdout diagnostics](holdout-diagnostics-guide.md)
- [Paired holdout distribution diagnostics](paired-distribution-guide.md)

### Analyze and report results

- [Simulation time-series analysis](series-analysis-guide.md)
- [Paired metric time series](paired-metric-series-guide.md)
- [Offline paired experiment report](paired-report-html-guide.md)
- [Uncertainty analysis](uncertainty-analysis-guide.md)

### Archive and verify experiments

- [Save and verify calibration results](bundle-guide.md)
- [Local experiment registry](experiment-registry-guide.md)
- [Portable experiment packages](reproducibility-package-guide.md)
