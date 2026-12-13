# Multiobjective experiment analysis

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.multiobjective_analysis` compares already evaluated
candidates against several objectives. It supports both minimization and
maximization without reducing everything to one weighted score. It does not run
models or determine whether observed differences are statistically meaningful.

A specification contains a `model`, ordered `objectives` with a name and
`min` or `max` direction, and ordered `candidates` with an ID, a JSON parameters
object and one finite value for every objective. `create` validates and wraps
it with a SHA-256 digest; `inspect` checks the schema, canonical values and
digest. The digest is not a signature and does not prove the results or their
provenance. The caller must retain simulation conditions, uncertainty and source
records separately.

```python
from tools.experiment import multiobjective_analysis as mo

spec = {'model': 'study',
        'objectives': [{'name': 'error', 'direction': 'min'},
                       {'name': 'speed', 'direction': 'max'}],
        'candidates': [{'id': 'a', 'parameters': {'density': 40},
                        'values': {'error': 0.2, 'speed': 10}},
                       {'id': 'b', 'parameters': {'density': 50},
                        'values': {'error': 0.1, 'speed': 7}}]}
record = mo.create(spec)
print(mo.front(record))                # both involve a tradeoff
print(mo.feasible(record, {'error': {'max': 0.15}}))
```

The following individually callable operations are available in Python and
through the JSON CLI:

1. `create`, 2. `inspect`, 3. `candidates`, 4. `objectives`, 5. `candidate`.
6. `weakly_dominates` and 7. `dominates` compare two candidates.
8. `relation` classifies equality, dominance or tradeoff.
9. `tradeoffs` reports objective-wise changes and direction.
10. `front` returns non-dominated IDs; 11. `layers` returns all fronts.
12. `ranks`, 13. `dominators`, 14. `dominated`, 15. `dominance_counts`, and
16. `dominance_matrix` expose the corresponding relations.
17. `crowding` reports a crowding distance for a selected front.
18. `ranges`, 19. `ideal`, 20. `nadir`, and 21. `normalized` describe the
observed candidate ranges and the direction-adjusted unit interval.
22. `weighted_sum`, 23. `weighted_chebyshev`, and 24. `distance_to_ideal`
provide optional compromise rankings.
25. `lexicographic` ranks by an explicit objective order.
26. `feasible` applies explicit lower/upper bounds in the original units.
27. `best_by_objective` finds the best observed value and all tied IDs.
28. `hypervolume_2d` and 29. `hypervolume_contributions_2d` measure two-objective
area relative to a supplied reference point.
30. `select` makes a digest-protected subset; 31. `write_csv` exports values.

A candidate dominates another only if it is at least as good on every objective
and strictly better on at least one. Weak dominance includes equality; equal
candidates do not dominate one another and remain together on a front. Front
ranks start at zero. Ties preserve input order. Crowding sums normalized
neighbor gaps within a front; when an objective varies, all candidates tied at
its minimum or maximum are marked `boundary` and have null distance. Constant
objectives add no distance or boundary markers. This tie convention is explicit
and may differ from other NSGA-II implementations.

The reported ideal and nadir are the best and worst values **among the supplied
candidates**, not theoretical global bounds. Normalized objectives run from
zero (best) to one (worst); constant objectives become zero. Weighted rankings
use nonnegative weights normalized to sum to one. Scores can depend on the
candidate set because normalization uses observed ranges. A positive weight or
intermediate objective value that disappears during normalization is rejected,
as is a positive weighted contribution that underflows to zero; otherwise
ordinary floating-point rounding still applies. Weighted sums,
Chebyshev scores and distance-to-ideal are choice aids, not a unique objective
ranking. Specify weights and constraints before interpreting results.

Two-dimensional hypervolume is measured in the original objective units. The
reference must be no better than every candidate on each objective; in a
maximized dimension, for example, it must be at or below all candidate values.
Changing units or reference changes the area. Contributions remove one
candidate at a time while retaining all others, including dominated candidates;
duplicate points consequently have zero exclusive contribution. Exact binary
rational arithmetic preserves small areas before the final float conversion;
an unrepresentable nonzero area is rejected. Contributions are limited to 200
candidates.

Candidate values cannot be null, non-finite or larger than ±1e100; integers
must be exactly representable as f64. IDs and objective names follow the paired
metric-series identifier rules. The module permits up to 1,000 candidates,
16 objectives and 2,000,000 candidate-pair/objective operations. The dominance
matrix can be large. CLI commands use hyphens instead of underscores, for
example `python -m tools.experiment.multiobjective_analysis front` reads
`{"record": <record>}`. `create` takes `{"spec": <specification>}`; `csv`
takes `{"record": <record>}`. Tools run from the repository and are not part
of the installed wheel API.
