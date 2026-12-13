# Discrete Bayesian calibration

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.bayesian_calibration` searches a finite grid of Schelling density and threshold candidates against one observed final same-neighbor share. It uses a fixed-hyperparameter Gaussian process and expected improvement to select unevaluated candidates. It requires an installed `abmseed` package and no additional Python packages.

The workflow supports:

1. Explicit density candidates.
2. Explicit threshold candidates.
3. A finite Cartesian candidate grid.
4. User-selected initial candidate points.
5. A bounded evaluation budget.
6. Configurable lattice dimensions and simulation steps.
7. A measured target share.
8. Distinct simulation seeds shared by candidates.
9. Individual seed responses.
10. Mean absolute error across seed responses.
11. Explicit handling of undefined responses.
12. Deterministic fallback when no defined score exists.
13. A configurable Gaussian-process length scale.
14. Configurable diagonal noise variance.
15. A configurable exploration offset.
16. Posterior mean and latent standard deviation.
17. Expected-improvement candidate selection.
18. Stable candidate-order tie breaking.
19. Duplicate-evaluation prevention.
20. Full evaluation and proposal history.
21. Best-candidate and ranking queries.
22. Posterior predictions for grid points.
23. Replay-and-extend to a larger budget.
24. Reevaluation of the selected candidate on disjoint simulation seeds.
25. CSV exports of history and per-seed responses.
26. Digest-protected records and replay verification.

Example input:

```json
{
  "axes": {"density": [60, 70, 80, 90], "threshold": [20, 40, 60]},
  "config": {"width": 32, "height": 32, "steps": 30, "seeds": [1, 2, 3]},
  "target": 0.65,
  "initial": [{"density": 60, "threshold": 20}, {"density": 90, "threshold": 60}],
  "budget": 8,
  "length_scale": 0.3,
  "noise": 0.000001,
  "exploration": 0.01
}
```

Axis values are distinct integer percentages, and their order determines tie breaking. The grid is limited to 1,024 candidates and the budget to 40 evaluations to bound the cost of the dense Gaussian-process calculation. Initial points must be distinct grid points and fit within the budget. An empty initial list is allowed: the first candidate in grid order is tried until a defined score exists.

The score is the mean across simulation seeds of the absolute difference between each simulated final share and the single target. If any seed's share is undefined, the candidate is marked undefined and is not used to fit the process. It still consumes one evaluation. If all evaluated scores are undefined, the next unevaluated candidate is chosen in grid order.

The Gaussian process uses a unit-variance radial basis kernel on density and threshold divided by 100. `length_scale` is in [0.0001, 10], diagonal noise variance in [1e-12, 1], and the expected-improvement exploration offset in [0, 1]. The prior mean is the arithmetic mean of defined observed scores. Hyperparameters are fixed by the caller, not estimated from data. Posterior standard deviation describes this assumed surrogate model; it is not a calibrated confidence interval for real-world outcomes. Expected improvement is calculated for minimization; see the [scikit-optimize expected-improvement reference](https://scikit-optimize.github.io/stable/modules/generated/skopt.acquisition.gaussian_ei.html).

```sh
python -m tools.experiment.bayesian_calibration run < request.json > run.json
python -m tools.experiment.bayesian_calibration check < run.json > checked.json
python -m tools.experiment.bayesian_calibration best < run.json
python -m tools.experiment.bayesian_calibration ranking < run.json
python -m tools.experiment.bayesian_calibration history-csv < run.json > history.csv
python -m tools.experiment.bayesian_calibration seeds-csv < run.json > seeds.csv
# {"record": <run envelope>, "point": {"density": 70, "threshold": 40}}
python -m tools.experiment.bayesian_calibration predict < prediction-request.json
# {"record": <run envelope>, "budget": 12}
python -m tools.experiment.bayesian_calibration extend < extension-request.json > extension.json
python -m tools.experiment.bayesian_calibration check-extension < extension.json
# {"record": <run envelope>, "seeds": [4, 5, 6]}
python -m tools.experiment.bayesian_calibration holdout < holdout-request.json > holdout.json
python -m tools.experiment.bayesian_calibration check-holdout < holdout.json
```

The other commands are `history` and `undefined`. Extension replays the original search and all simulations before extending it; it is not a computational checkpoint. Holdout reevaluates the chosen candidate against the **same** target with disjoint simulation seeds. It assesses sensitivity to simulation randomness, not generalization to independent measurements. The workflow is exploratory: the best observed candidate need not be the grid optimum, and no advantage over exhaustive search is guaranteed.

The original target and all evaluated responses are included in the record. Every query replays the search and simulations; the Gaussian-process work grows cubically with evaluated points and scans all remaining candidates. Floating-point results can vary across platforms even with the same version. SHA-256 detects changes but does not authenticate data or prove binary provenance.
