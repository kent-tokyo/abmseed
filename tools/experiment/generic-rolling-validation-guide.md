# Validate a custom model against a time series

`generic_rolling_validation` is a repository experiment tool, not an API shipped in the Python wheel. It evaluates candidate parameters against observed measurements using expanding training windows and later validation windows. This example needs only the Python standard library.

```python
from tools.experiment import generic_rolling_validation as validation

class Model:
    def __init__(self, parameters, seed):
        self.rate = parameters['rate']
        self.level = 0

    def step(self):
        self.level += self.rate

    def metrics(self):
        return {'level': self.level}

spec = {
    'model': 'example', 'revision': 'v1',
    'candidates': [
        {'id': 'slow', 'parameters': {'rate': 1}},
        {'id': 'fast', 'parameters': {'rate': 2}},
    ],
    'observations': [
        {'tick': tick, 'metric': 'level', 'value': 2 * tick}
        for tick in range(6)
    ],
    'initial_train': 2, 'horizon': 2, 'step': 2,
    'train_seeds': [1, 2], 'validation_seeds': [3, 4],
}
plan = validation.create_plan(spec)
record = validation.run(plan, Model)
print(validation.selections(record))
print(validation.overall_score(record))
print(validation.validation_csv(record))
assert validation.replay(record, Model)
```

The factory receives a fresh copy of each candidate's JSON parameters and an integer seed. A new model starts at tick zero, `step()` advances exactly one tick, and `metrics()` returns a dictionary. Metrics at tick zero are read before any steps. Every observation has a tick, metric, finite value and optional positive weight. Tick/metric pairs must be unique. Candidate and metric identifiers are restricted to ASCII letters, digits and underscores, starting with a letter.

`initial_train`, `horizon` and `step` count distinct observed ticks, not elapsed clock time. `step` must be at least `horizon`, so validation windows cannot overlap. Later training windows include earlier validation observations once they are historical; use a separate final test set if an untouched final assessment is required. Each fold runs all candidates on training seeds, selects the lowest weighted mean absolute error (ties use candidate order), then evaluates only that candidate using disjoint validation seeds. The mean prediction requires every seed to return a finite value. A `None` from any replica marks the observation missing; incomplete candidates cannot win, and incomplete validation scores are `None`, not silently calculated from a subset. Metrics absent from the dictionary are errors.

The artifact retains the plan, split ticks, parameters, observations, seeds, runtime and replica predictions. `inspect_plan` and `inspect_run` validate structure and the selection. The SHA-256 envelope detects accidental changes, but is not a signature: it does not establish authenticity. Record the dataset provenance, units, model source and dependency versions separately; the supplied `revision` is a user label, not automatic source verification. Replay reruns the supplied factory on the same Python implementation and version, and compares the resulting artifact. It cannot establish scientific validity or reproducibility on another platform.

Useful views include `plan_folds`, `plan_observations`, `plan_candidates`, `folds`, `fold`, `selections`, `training_predictions`, `validation_predictions`, `training_scores`, `validation_scores`, `overall_score`, `metric_scores`, `missing_predictions`, `largest_residuals`, `compare_candidates`, `training_csv`, `validation_csv`, `fold_scores_csv`, and `describe`. Candidate comparisons use training errors and are descriptive, not causal effects or statistical significance tests. CSV exporters return strings; missing numeric values are empty cells. Results are detached copies. The plan limits the number of inputs, model steps and retained samples before invoking the factory; factories are trusted code and can still perform arbitrary work.
