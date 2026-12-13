# Run bounded sequential experiments

`tools.experiment.anytime_experiment` runs a precommitted sequence of bounded simulation trials and evaluates confidence bounds at scheduled sample counts. It supports a single scenario or paired A/B scenarios using the same seed for each pair. It is a repository experiment tool, not part of the published Python wheel.

```python
from tools.experiment import anytime_experiment as experiment

plan = experiment.create_plan({
    'model': 'example',
    'parameters_a': {'intervention': False},
    'parameters_b': {'intervention': True},  # use None for a single scenario
    'seeds': list(range(1, 501)),
    'lower': 0, 'upper': 1,
    'alpha': 0.05,
    'min_samples': 100, 'batch_size': 50,
    'stop_rule': 'exclude_zero', 'target_half_width': None,
})

def simulate(parameters, seed):
    # Replace with a model run producing a value in [lower, upper].
    return 1.0 if parameters['intervention'] else 0.0

checkpoint = experiment.create_checkpoint(plan)
while experiment.report(checkpoint)['status'] == 'running':
    checkpoint = experiment.advance(checkpoint, simulate, max_additional=100)
print(experiment.report(checkpoint))
print(experiment.looks_csv(checkpoint))
assert experiment.replay(checkpoint, simulate)
```

Each sample calls `simulate(parameters, seed)`; parameter objects are copied before each call. Paired mode calls A and then B with the same seed and analyzes `B - A`. Declared bounds apply to **both** outcomes; the paired difference is bounded by `[lower - upper, upper - lower]`. Seeds are explicit, distinct u64 values, retained as decimal strings. Sharing a seed enables paired designs only if the simulator itself uses its randomness appropriately; it does not automatically couple individual random decisions.

Planned looks begin at `min_samples`, continue by `batch_size`, and include the final budget if it is not already a scheduled look. The two-sided confidence bound at look `j` uses Hoeffding's inequality with `alpha_j = alpha / (j * (j + 1))`. The total allocation across all possible looks is at most `alpha`, so the union bound yields simultaneous coverage at the scheduled looks under the stated assumptions. Bounds are intersected with the declared outcome range. They may be conservative, especially for paired differences. Results are not confidence intervals for unscheduled intermediate sample counts.

Stop rules are `budget`, `precision` (interval half-width at most `target_half_width`), `exclude_zero` (paired interval strictly above or below zero), and `either` (precision takes precedence if both occur together). Stopping is checked only at scheduled looks. The result includes completed looks, current sample count, next scheduled look and the stop reason. `advance` runs at most 1,000 additional samples per call and can pause between looks; a stopped checkpoint is unchanged by further advances. The same plan and simulator can be resumed or replayed, and samples and looks can be exported as CSV. Treat the `seed` column as text when importing CSV into spreadsheet software, which may round large integers.

**Statistical assumptions matter:** the trial outcomes (or paired differences) must be independent across trials, share a common expected value, and obey the declared bounds. Distinct or preselected seed numbers alone do not establish independence, identical distributions, representativeness, or randomness. The stated guarantee is per precommitted experiment; searching over models, changing bounds or stopping rules after inspecting results, and multiple comparisons require separate treatment. A confidence interval for a simulation mean does not establish agreement with real-world data or causality.

Checkpoints contain the full plan, ordered seed-level results, and a SHA-256 integrity envelope. Inspection validates the schedule and detects continuation past a stop. The digest is not a signature, and neither the model identifier nor replay proves source or binary provenance. Replay reruns the recorded samples using the caller's current simulator and compares values exactly; it can be expensive and may differ across environments. Preserve model code, data, dependency versions and provenance separately. Invalid or out-of-bound results raise an error without returning a partial update. Plans accept up to 5,000 seeds and 1,000 scheduled looks.
