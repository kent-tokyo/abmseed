# Save and verify calibration results

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

These repository scripts require an installed `abmseed` wheel. Run them from
the repository root. The [calibration guide](latin-hypercube-guide.md) shows
how to produce `evaluation.json`. Retain the exact engine wheel, source and
Python environment separately when a third party needs to reproduce results.

Create an input JSON containing the evaluation, observed aggregate and ranking
limit. The bundle retains the evaluation, derived scores and ranking.

```python
import json
from pathlib import Path

evaluation = json.loads(Path('evaluation.json').read_text())
data = {'evaluation': evaluation, 'observed_share': 0.6, 'limit': 3}
Path('bundle-input.json').write_text(json.dumps(data))
```

```sh
python -m tools.experiment.bundle create < bundle-input.json > bundle.json
python -m tools.experiment.bundle_summary < bundle.json > summary.json
python -m tools.experiment.bundle_csv < bundle.json > candidates.csv
python -m tools.experiment.bundle_html < bundle.json > report.html
python -m tools.experiment.verify_bundle < bundle.json > verification.json
```

Inspection verifies the SHA-256 digest and recomputes the scores and ranking.
`verify_bundle` also reruns every distinct simulation on the installed engine.
The digest detects changes to the recorded JSON. It is not a signature, and a
matching engine version does not establish binary or source identity.

`report.html` is a self-contained offline report with a score table and the
complete JSON bundle. It does not include the simulation engine, replay the
model, or automatically detect edits made to the HTML. The input bundle is
checked when the report is generated. Keep `bundle.json` for later replay.

For holdout simulations, supply the original bundle and a nonempty array of
new, distinct seeds that do not overlap the training seeds. The resulting
bundle embeds both the original and the holdout results. Checking it repeats
all selected holdout simulations.

```python
import json
from pathlib import Path

bundle = json.loads(Path('bundle.json').read_text())
Path('holdout-input.json').write_text(json.dumps({'training_bundle': bundle, 'seeds': [4, 5, 6]}))
```

```sh
python -m tools.experiment.holdout_bundle create < holdout-input.json > holdout-bundle.json
python -m tools.experiment.holdout_bundle check < holdout-bundle.json > checked-holdout.json
```

`bundle_provenance attach` accepts a bundle, full Git object ID and a boolean
`dirty` flag. These are caller-supplied claims. Preserve uncommitted changes
separately. Independent simulation seeds test stochastic variation and do not
replace validation against independent observed data.
