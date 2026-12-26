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

## All guides

### Running custom models and records

- [Seeded agent attribute distributions](agent-distributions-guide.md)
- [Run bounded sequential experiments](anytime-experiment-guide.md)
- [Save and verify calibration results](bundle-guide.md)
- [Multi-seed checkpoint experiments](checkpoint-batch-guide.md)
- [Save, resume and compare Schelling experiments](checkpoint-guide.md)
- [Spatial analysis of Schelling checkpoints](checkpoint-spatial-guide.md)
- [Run a custom Python model](custom-model-batch-guide.md)
- [Checkpoint and branch a custom Python model](custom-model-checkpoint-guide.md)
- [Local experiment registry](experiment-registry-guide.md)
- [Portable experiment packages](reproducibility-package-guide.md)
- [Export experiment records to research tables](research-tables-guide.md)

### Built-in model experiments

- [Replayable Crowd experiments](crowd-experiment-guide.md)
- [Replayable Exchange experiments](exchange-experiment-guide.md)
- [Replayable Flock experiments](flock-experiment-guide.md)
- [Replayable market experiments](market-experiment-guide.md)
- [Replayable market sessions](market-session-guide.md)

### Calibration and validation

- [Approximate Bayesian computation with sequential Monte Carlo](abc-smc-guide.md)
- [Discrete Bayesian calibration](bayesian-calibration-guide.md)
- [Validating binary model outcomes](binary-validation-guide.md)
- [Compare observed and simulated continuous outcomes](continuous-validation-guide.md)
- [Fitting continuous distributions to observations](distribution-fit-guide.md)
- [Validate ensemble predictions](ensemble-validation-guide.md)
- [Fit metrics for observed and simulated data](fit-metrics-guide.md)
- [Validate a custom model against a time series](generic-rolling-validation-guide.md)
- [Paired holdout diagnostics](holdout-diagnostics-guide.md)
- [Latin hypercube calibration example](latin-hypercube-guide.md)
- [Audit observed data before calibration](observation-audit-guide.md)
- [Empirical observation datasets](observation-dataset-guide.md)
- [Calibrate against observed time series](observed-calibration-guide.md)
- [Paired holdout distribution diagnostics](paired-distribution-guide.md)
- [Chronological validation of observed time series](rolling-validation-guide.md)
- [SciPy calibration for custom models](scipy-calibration-guide.md)

### Sensitivity and uncertainty

- [Full-factorial parameter screening](factorial-screening-guide.md)
- [Morris screening for custom models](generic-morris-guide.md)
- [Sobol sensitivity for custom models](generic-sobol-guide.md)
- [Morris elementary-effects screening](morris-sensitivity-guide.md)
- [Variance-based sensitivity for Schelling experiments](sobol-sensitivity-guide.md)
- [Uncertainty analysis](uncertainty-analysis-guide.md)

### Networks

- [Directed network generators](directed-generators-guide.md)
- [Interventions on directed networks](directed-interventions-guide.md)
- [GeoJSON line networks](geo-network-guide.md)
- [Network snapshot analysis](network-analysis-guide.md)
- [Network topology generators](network-generators-guide.md)
- [Network interventions](network-interventions-guide.md)
- [Network distance, centrality, and partition metrics](network-metrics-guide.md)
- [Reproducible network SIR experiments](network-sir-guide.md)
- [Network snapshots and analysis](network-snapshot-guide.md)
- [NetworkX analysis of abmseed snapshots](networkx-research-guide.md)
- [Analyze changing networks over time](temporal-network-guide.md)
- [Generate undirected networks for experiments](undirected-generators-guide.md)

### Games

- [One-shot economic games](economic-games-guide.md)
- [Additional repeated-game strategies](iterated-strategies-extended-guide.md)
- [Deterministic repeated-game strategies](iterated-strategies-guide.md)
- [Two-player normal-form analysis](normal-form-guide.md)
- [Two-strategy replicator dynamics](replicator-two-strategy-guide.md)
- [Spatial evolutionary games on a lattice](spatial-fermi-guide.md)
- [Well-mixed evolutionary games with a Moran process](well-mixed-moran-guide.md)

### Analysis and reports

- [Compare experiment outcomes with effect sizes](effect-sizes-guide.md)
- [Offline fork replay HTML](fork-replay-html-guide.md)
- [Paired fork decision traces](fork-trace-analysis-guide.md)
- [Multiobjective experiment analysis](multiobjective-analysis-guide.md)
- [Paired metric time series](paired-metric-series-guide.md)
- [Offline paired experiment report](paired-report-html-guide.md)
- [Analyze planar point patterns](planar-spatial-guide.md)
- [Hypothesis tests for simulation experiments](scipy-hypothesis-guide.md)
- [Simulation time-series analysis](series-analysis-guide.md)
- [Wealth and poverty indicators](wealth-indicators-guide.md)
