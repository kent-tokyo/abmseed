# Python parameter designs

`abmseed.design` provides bounded, typed Python helpers for constructing experiment parameters. It ships inside the Python wheel and uses the standard library. Import it directly; its functions do not run a simulation or alter the native engine.

```python
from abmseed import design

bounds = {'density': (40, 80), 'threshold': (20, 60)}
rows = design.latin_hypercube(bounds, count=20, seed=42)
runs = design.with_seeds(rows, seeds=[1, 2, 3])
for run in runs:
    print(run['parameters'], run['seed'])
```

The 23 helpers are:

1. `linear_axis` — evenly spaced numeric values, including both endpoints.
2. `geometric_axis` — positive values spaced evenly in logarithmic scale.
3. `log_axis` — powers of a specified positive base.
4. `integer_axis` — an inclusive, directed integer sequence.
5. `categorical_axis` — validate and copy distinct JSON scalar categories.
6. `cartesian_grid` — every combination of named axis values.
7. `zipped_design` — pair values at the same index across axes.
8. `one_at_a_time` — baseline plus each individual factor change.
9. `two_level_factorial` — every lower/upper-bound combination.
10. `center_point` — midpoint for each numeric bound.
11. `axial_points` — lower and upper levels of each factor, with others centered.
12. `face_centered_composite` — factorial corners, axial points and one center.
13. `box_behnken` — each pair at lower/upper levels, other factors centered, plus one center.
14. `simplex_lattice` — mixture proportions on a fixed lattice summing approximately to one.
15. `uniform_design` — independent uniform draws within each numeric bound.
16. `log_uniform_design` — draws uniform in log space between positive bounds.
17. `integer_random_design` — integer draws including both bounds.
18. `categorical_random_design` — draws from named categorical axes.
19. `latin_hypercube` — one randomly placed point per stratum in each dimension.
20. `antithetic_uniform` — adjacent uniformly sampled and complementary points.
21. `holdout_indices` — disjoint shuffled train and validation indices.
22. `kfold_indices` — balanced shuffled folds, each observation validated once.
23. `with_seeds` — pair every parameter row with each explicit seed.

Axis and bounds dictionaries preserve insertion order; Cartesian combinations vary the last axis fastest. Categorical axes accept finite JSON scalars (`None`, booleans, strings, signed 64-bit integers and bounded floats) and reject duplicates of the same type. A one-at-a-time baseline must match both the type and value of an axis entry. Numeric bounds must be finite and strictly increasing; center-based designs reject bounds whose midpoint cannot be represented strictly between endpoints. `integer_axis` includes the stop only when the step lands on it. If `linear_axis` or `geometric_axis` has a count of one, it returns the start.

Box–Behnken requires at least three factors and includes one center point; face-centered composite requires at least two and also includes one center. They do not insert replicated center runs or randomize run order. Simplex proportions are floats, so their sums are subject to rounding. Latin hypercube checks that floating-point rounding has not moved a sample out of its assigned stratum and raises an error if the bounds do not have sufficient resolution.

Random helpers require a u64 seed as an integer or canonical decimal string. They use Python `random.Random`; save the Python version, seed, bounds and axis order to reproduce a design. Floating-point rounding can affect the exact endpoints of samples. `with_seeds` returns seeds as decimal strings so full u64 values survive JSON and JavaScript interchange. Reusing the same seeds across conditions enables a paired design only if the model's random streams make that comparison meaningful; it does not itself guarantee independent trials or individual-level coupling.

The holdout and k-fold helpers randomly partition indices; they do not account for time order, groups, repeated individuals or spatial dependence. Select a split appropriate for the study. Statistical validity, experimental independence and parameter units remain the researcher's responsibility.

Helpers accept up to 20 named dimensions and 10,000 output rows, with a 200,000-cell work budget. Limits are checked rather than silently truncating results. Numeric inputs must be finite and have magnitude at most 1e100; integers used as floating-point bounds must be exactly representable. No generated design is automatically saved or accompanied by an environment/provenance record.
