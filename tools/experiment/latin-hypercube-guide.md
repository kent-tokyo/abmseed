# Latin hypercube calibration example

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

These repository scripts require an installed `abmseed` Python wheel and run
from the repository root. Their JSON files retain the sampler version, Python
implementation and version, simulation seeds, parameters, and engine version.
Keep those files and the exact wheel with the results.

Create a sample with one point per equal-probability stratum for each continuous
parameter. After floating-point scaling and integer rounding, multiple samples
can map to the same model parameters. The scheme does not cover all integer
combinations and does not by itself estimate interaction effects.

```sh
printf '%s' '{"samples":8,"seed":17,"dimensions":[{"name":"density","lower":60,"upper":90},{"name":"threshold","lower":20,"upper":60}]}' | python -m tools.experiment.latin_hypercube > design.json
```

The next input file combines that design with model dimensions, steps, and
explicit simulation seeds. Every candidate uses the same seeds. The model
parameters are rounded down. These seeds are independent of the design seed.

```python
import json
from pathlib import Path

design = json.loads(Path('design.json').read_text())
spec = {'design': design, 'width': 16, 'height': 16, 'steps': 10, 'seeds': [1, 2, 3]}
Path('evaluation-input.json').write_text(json.dumps(spec))
```

```sh
python -m tools.experiment.evaluate_design < evaluation-input.json > evaluation.json
```

Score the final mean same-neighbor share against a single observed aggregate.
Use a measured value with compatible meaning and conditions in a real study.
Undefined simulated shares produce null scores and are excluded from ranking.

```python
import json
from pathlib import Path

evaluation = json.loads(Path('evaluation.json').read_text())
Path('score-input.json').write_text(json.dumps({'evaluation': evaluation, 'observed_share': 0.6}))
```

```sh
python -m tools.experiment.calibration_score < score-input.json > scores.json
python -m tools.experiment.rank_calibration --limit 3 < scores.json > ranking.json
python -m tools.experiment.calibration_csv < scores.json > candidates.csv
python -m tools.experiment.rank_sensitivity < scores.json > sensitivity.json
```

The marginal Spearman correlations describe ranks in this particular design.
They do not measure interaction effects or establish causality. The candidate
scores and ranking are descriptive and do not establish a model's validity.

To evaluate selected parameters with new random seeds, provide the ranking,
the original evaluation and a distinct seed list that does not overlap the
training list. The resulting file can be scored using `calibration_score` with
the same observed value. This tests variation across simulation seeds, and is
not a holdout test against new empirical observations.

```python
import json
from pathlib import Path

spec = {'ranking': json.loads(Path('ranking.json').read_text()),
        'training': json.loads(Path('evaluation.json').read_text()),
        'seeds': [4, 5, 6]}
Path('holdout-input.json').write_text(json.dumps(spec))
```

```sh
python -m tools.experiment.holdout < holdout-input.json > holdout.json
```

`holdout_interval` computes a percentile bootstrap interval for the paired
share difference of two selected candidates on those seeds. Its input names
both candidate indices and gives a separate bootstrap seed, confidence level and
resample count. The interval does not account for selecting candidates on the
training data or for uncertainty in the observed aggregate.
