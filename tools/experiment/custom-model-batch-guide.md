# Run a custom Python model

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.custom_model_batch` runs trusted Python models across
conditions and simulation seeds, then exports results to the existing paired
metric-series analysis. It is a repository research tool, not a published wheel
API. The factory receives a copy of the candidate parameter dictionary and an
integer seed. It returns an object with `step()` and `metrics()` methods.
`step()` advances exactly one tick; `metrics()` returns the current metric
mapping. Tick zero is the state immediately after construction.

```python
import random
from tools.experiment import custom_model_batch as batch

class Counter:
    def __init__(self, parameters, seed):
        self.random = random.Random(seed)
        self.value = parameters['start']
    def step(self):
        self.value += self.random.choice([-1, 1])
    def metrics(self):
        return {'value': self.value}

spec = {'model': 'counter', 'revision': 'v1',
        'candidates': [{'id': 'low', 'parameters': {'start': 0}},
                       {'id': 'high', 'parameters': {'start': 3}}],
        'seeds': [1, 2, 3], 'ticks': [0, 5, 10]}
record = batch.run(Counter, spec)
assert batch.replay(Counter, record)
comparison = batch.to_paired(record, 'low', 'high')
```

Execution is serial and calls user Python code in the current process. The
factory owns seeding and any other random state; the tool passes the seed but
cannot guarantee the model uses it, prevents global-state interference, or
makes different conditions share comparable random draws. Callback exceptions
stop the batch and no partial record is returned. Model callbacks may perform
arbitrary work or side effects: never execute untrusted model code. Sampling
returns metrics at requested ticks and requires identical metric names across
all candidates, seeds and ticks. Values may be finite numbers within ±1e100 or
`None`. Integers must be exactly representable as f64. Candidate IDs, model,
revision and metric names use letters, numbers, `_`, `-`, and `.` with a
64-character maximum.

The output is a SHA-256-wrapped record containing parameters, seeds, ticks,
metrics and Python runtime version. `inspect` validates the record structure
and digest but does not re-execute a model or authenticate its producer.
`replay` re-executes a supplied factory and requires the same Python
implementation and version. `revision` is a caller-supplied identifier; it is
not proof of source identity. Preserve the model code, dependencies and engine
version separately. Replaying a model can repeat its side effects.

After a batch, the following operations are independently available as Python
functions or read-only JSON CLI commands:

1. `inspect` — validate and inspect a batch record.
2. `candidates` — list parameter conditions.
3. `seeds` — list simulation seeds.
4. `ticks` — list recorded ticks.
5. `metric_names` — list metric names.
6. `replicas` — retrieve one candidate's seed runs.
7. `sample` — retrieve one candidate, seed and tick.
8. `to_paired` — build a paired metric-series record for two conditions.
9. `observations` — flatten one candidate and metric by seed and tick.
10. `mean_series` — means at each tick.
11. `median_series` — medians at each tick.
12. `min_series` — minima at each tick.
13. `max_series` — maxima at each tick.
14. `stddev_series` — sample standard deviations.
15. `variance_series` — sample variances.
16. `standard_error_series` — standard errors of the mean.
17. `range_series` — maximum minus minimum.
18. `quantile_series` — linear-interpolated quantiles.
19. `missing_series` — counts of defined and missing replicas.
20. `final_values` — each seed's final value.
21. `rank_final` — rank conditions by final mean.
22. `compare_final` — per-seed treatment-minus-baseline final differences.
23. `write_csv` — export all metrics in long CSV format.
24. `write_jsonl` — export one candidate/seed/tick sample per JSON line.

Summaries exclude missing values and report valid and missing counts; standard
deviation, variance and standard error are undefined for fewer than two values.
Ranking places a condition with any missing final seed value after all complete
conditions; ties preserve candidate order. These are descriptive summaries,
not evidence of empirical validity or statistical significance.

The analysis CLI reads JSON requests with `record` and operation-specific
arguments, e.g. `python -m tools.experiment.custom_model_batch mean-series` with
`{"record": <record>, "candidate": "low", "metric": "value"}` on stdin.
`csv` and `jsonl` accept `{"record": <record>}`. The CLI never imports or runs
user factories; execution and replay are Python-only.

To limit batch size, at most 1,000 condition/seed runs, 1,000,000 total model
steps and 100,000 samples are accepted. These limits do not bound time or memory
inside user callbacks. For compute-intensive models use batched Rust operations;
per-tick Python calls carry overhead and are not a performance benchmark.
