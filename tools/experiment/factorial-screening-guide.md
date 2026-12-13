# Full-factorial parameter screening

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.factorial_screening` evaluates every combination of explicitly selected Schelling density and threshold levels using common simulation seeds. It requires an installed `abmseed` package. It complements the random-design workflows by retaining the complete discrete grid.

The workflow supports:

1. Explicit density levels.
2. Explicit threshold levels.
3. Full Cartesian-product generation.
4. Preservation of the supplied axis order.
5. Digest-protected, replay-checked designs.
6. Configurable grid dimensions and model steps.
7. Same-neighbor share as the response.
8. Unhappy count as the response.
9. Population as the response.
10. Final-step moves as the response.
11. Distinct seeds shared across all parameter combinations.
12. Individual seed predictions and ensemble means.
13. Null values for combinations with undefined responses.
14. Ordered response matrices and individual cell lookup.
15. Overall and density/threshold marginal means.
16. Two-factor interaction residuals.
17. Ascending or descending candidate ranking with stable ties.
18. Per-seed paired contrasts between selected cells.
19. Paired-bootstrap percentile intervals for a contrast.
20. Reevaluation on disjoint simulation seeds.
21. Digest-protected runs and replay verification.
22. CSV export of seed-level results.
23. CSV export of interaction residuals.
24. CSV export of marginal means.

Example design input:

```json
{"density": [60, 70, 80], "threshold": [20, 40, 60]}
```

Model configuration:

```json
{"width": 32, "height": 32, "steps": 30, "metric": "same_neighbor_share", "seeds": [1, 2, 3]}
```

```sh
python -m tools.experiment.factorial_screening design < axes.json > design.json
python -m tools.experiment.factorial_screening check-design < design.json
# {"design": <design envelope>, "config": <model configuration>}
python -m tools.experiment.factorial_screening run < run-request.json > run.json
python -m tools.experiment.factorial_screening check < run.json > checked.json
python -m tools.experiment.factorial_screening matrix < run.json
python -m tools.experiment.factorial_screening interactions < run.json
python -m tools.experiment.factorial_screening results-csv < run.json > results.csv
# {"record": <run envelope>, "parameter": "density"}
python -m tools.experiment.factorial_screening marginal < marginal-request.json
# {"record": <run envelope>, "baseline": {"density": 60, "threshold": 20}, "treatment": {"density": 80, "threshold": 60}}
python -m tools.experiment.factorial_screening contrast < contrast-request.json
# Add "seed", "resamples" and "confidence" to that contrast request.
python -m tools.experiment.factorial_screening bootstrap < bootstrap-request.json
# {"record": <run envelope>, "seeds": [4, 5, 6]}
python -m tools.experiment.factorial_screening reevaluate < reevaluation-request.json > reevaluation.json
python -m tools.experiment.factorial_screening check-reevaluation < reevaluation.json
```

Other commands are `rows`, `cell`, `grand-mean`, `rank`, `missing`, `interactions-csv`, and `marginal-csv`. See the CLI source for their fields. Axis values are unique integer percentages. Ties in ranking retain the specified Cartesian-product order.

Each cell mean averages its seed-level responses. If any seed's response is undefined, the cell mean is null. A marginal mean is null unless every contributing cell is defined; the grand mean and all interaction residuals are null unless the entire grid is defined. For a complete grid, the interaction residual is `cell mean - density marginal - threshold marginal + grand mean`. Levels receive equal weight, regardless of their numerical spacing. These are descriptive contrasts for the selected levels, not an ANOVA significance test or a general effect over unsampled levels.

A cell contrast reports treatment minus baseline for matched seeds. Bootstrap resamples complete paired differences and needs at least two complete pairs; its percentile interval assumes the chosen seed-level pairs support that interpretation. It is not adjusted for selecting a contrast after inspecting results or for multiple comparisons. Reevaluation with disjoint simulation seeds assesses simulation variability, not generalization to independent observations.

Each query replays the full grid. Before any repeated runs, simulation count is `number of density levels * number of threshold levels * number of seeds`; output retains each seed-level response. Runtime and memory grow accordingly. Digests detect changes but do not authenticate the source or binary.
