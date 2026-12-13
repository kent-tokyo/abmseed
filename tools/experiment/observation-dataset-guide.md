# Empirical observation datasets

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.observation_dataset` prepares observations for model
calibration without choosing a model or a loss function. Each dataset contains
metadata (`name`, `source`, `description`) and rows with exactly:

- `id`: unique observation identifier.
- `tick`: unsigned 64-bit time index.
- `metric`: metric name.
- `value`: finite numeric observation.
- `weight`: positive finite numeric weight.
- `unit`: unit string, which may be empty.

IDs, names and metric names use the same identifier rules as paired metric
series. Numbers are represented as f64, bounded to ±1e100; integers must be
exactly representable. Ticks are stored as canonical decimal strings so their
u64 value survives JSON interchange. Rows are sorted by tick, metric and ID;
multiple observations at the same tick are permitted if their IDs differ.
Missing observations should be omitted; they are not silently filled.

The module provides these operations:

1. `create` and 2. `inspect` create and validate a dataset.
3. `read_csv` imports rows; 4. `write_csv` and 5. `write_jsonl` export them.
6. `rows`, 7. `metrics`, 8. `units` and 9. `ticks` retrieve dataset contents.
10. `select_metrics`, 11. `select_units`, 12. `select_ids` and 13. `exclude_ids` select rows.
14. `select_time` selects an inclusive tick interval.
15. `select_value_range` selects an inclusive numeric range.
16. `rename_metric` renames a metric without merging it into an existing name.
17. `convert_unit` applies an explicit affine conversion to one metric.
18. `scale_weights` scales all weights; 19. `normalize_weights` makes them sum to one.
20. `shift_ticks` shifts the time axis while checking u64 bounds.
21. `sample` draws a seeded sample without replacement.
22. `split_time` separates training and validation at a cutoff.
23. `rolling_folds` creates expanding training sets and nonoverlapping validation windows.
24. `merge` combines datasets with distinct observation IDs.
25. `align_predictions` matches predictions to observations by ID.
26. `describe` summarizes counts and ranges by metric **and unit**.

Each derived dataset records the parent digest, operation and parameters. A
seeded sample also records the Python implementation and version. The SHA-256
digest detects modification; it is not a signature, does not verify the source
URL or the data, and does not embed parent records. Save the raw data and
parents separately. The module never downloads a source. CSV parsing converts
numbers to f64 and can round decimal values; preserve the source file if exact
decimal representation matters. CSV and JSONL exports contain rows only, so
retain the dataset record for metadata and lineage. CSV consumers such as
spreadsheets may interpret text fields as formulas; treat untrusted CSV
accordingly.

```python
from tools.experiment import observation_dataset as obs

metadata = {'name': 'example', 'source': 'local measurement', 'description': ''}
record = obs.create(metadata, [
    {'id': 'a', 'tick': 1, 'metric': 'temperature', 'value': 20,
     'weight': 1, 'unit': 'C'},
    {'id': 'b', 'tick': 2, 'metric': 'temperature', 'value': 21,
     'weight': 1, 'unit': 'C'},
])
train_test = obs.split_time(record, cutoff=1)
paired = obs.align_predictions(record, [{'id': 'a', 'value': 19.8},
                                        {'id': 'b', 'value': 21.2}])
```

`select_time` includes both endpoints. `split_time` puts ticks `<= cutoff` in
training and later ticks in validation. Each rolling validation window is
`[start, end)`; its training set contains only earlier ticks. Windows must be
ordered and nonoverlapping, with nonempty training and validation sets. These
rules prevent future ticks entering that fold's training set, but do not remove
other dependencies or prove observations are independent. Sampling across time
can leak future information and is not a substitute for temporal validation.

`convert_unit` requires every row of the selected metric to have the specified
source unit, then applies `value * scale + offset`; it does not infer conversion
factors. The source and target units are labels, so the caller is responsible
for physical correctness. Filter to compatible metrics and units before applying
numeric range filters or fit measures. Weight normalization is global and
rejects an underflowed zero instead of silently discarding a row.

`align_predictions` rejects duplicate and unknown prediction IDs. By default,
every observation must have a finite prediction. With `allow_missing=True`,
unmatched or explicitly null predictions appear as null. The output includes
observation, prediction, tick, metric, unit and weight; it does not calculate a
fit or establish that predictions are valid. Distinct groups should be scored
separately when metrics or units differ.

The CSV header must be exactly `id,tick,metric,value,weight,unit`. CLI commands
use hyphens for underscores, read JSON requests from stdin, and write JSON;
`csv` and `jsonl` write their respective row formats. `read-csv` accepts a JSON
object with `metadata` and a `csv` text string. Datasets are capped at 100,000
rows and rolling-fold work at 1,000,000 row-window visits. The tools run from
the repository and are not part of the installed wheel API.
