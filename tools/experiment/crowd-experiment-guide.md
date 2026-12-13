# Replayable Crowd experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.crowd_experiment` records and analyzes the native deterministic Crowd model. It uses the supplied room, obstacles, pedestrian starts and routes. The native Crowd API does not expose checkpoints, so verification and every query rerun the scenario from its initial state. The tool requires an installed `abmseed` package and stores each pedestrian's state at every tick.

The API provides these operations:

1. `run`: execute and record a scenario.
2. `check`: replay and validate a record.
3. `frames`: inspect all recorded states.
4. `state_at`: inspect a tick.
5. `person_at`: inspect one person at a tick.
6. `trajectory`: follow one person over time.
7. `active_ids`: list people who have not exited.
8. `exited_ids`: list people who have exited.
9. `exit_times`: report individual exit ticks.
10. `first_exit`: find the first exit, breaking ties by lowest ID.
11. `last_exit`: find the latest observed exit, breaking ties by lowest ID.
12. `completion_tick`: find the first tick with no active people.
13. `counts`: report active, exited and blocked counts over time.
14. `exit_incidence`: report new exits per tick.
15. `blocked_series`: report the native count blocked in each step.
16. `peak_blocked`: find the first tick with the maximum blocked count.
17. `progress`: inspect waypoint progress.
18. `distance_to_exit`: report straight-line distance to each final waypoint.
19. `path_lengths`: sum each person's recorded step-by-step travel distances.
20. `minimum_clearance`: report the smallest surface-to-surface distance between active people at a tick.
21. `density_series`: report active people divided by gross room area.
22. `completion_series`: report the fraction exited at each tick.
23. `summary`: report final counts, completion tick and peak blocking.
24. `compare`: compare two scenarios with matching initial people and time scale.
25. `write_counts`: export counts as CSV.
26. `write_positions`: export positions and waypoint states as CSV.
27. `write_exits`: export exit times as CSV.

An input scenario contains a configuration, an ordered list of people, and a number of steps:

```json
{
  "config": {"size": [10, 10], "radius": 0.25, "speed": 1, "dt": 1, "obstacles": []},
  "people": [{"start": [1, 1], "route": [[4, 1]]}],
  "steps": 5
}
```

```sh
python -m tools.experiment.crowd_experiment run < scenario.json > run.json
python -m tools.experiment.crowd_experiment check < run.json > checked.json
python -m tools.experiment.crowd_experiment summary < run.json
python -m tools.experiment.crowd_experiment positions-csv < run.json > positions.csv
# {"record": <run envelope>, "person": 0}
python -m tools.experiment.crowd_experiment trajectory < person-request.json
# {"record": <run envelope>, "tick": 2}
python -m tools.experiment.crowd_experiment clearance < tick-request.json
# {"baseline": <run envelope>, "treatment": <run envelope>}
python -m tools.experiment.crowd_experiment compare < comparison.json
```

Other CLI commands are `frames`, `state`, `person`, `active`, `exited`, `exit-times`, `first-exit`, `last-exit`, `completion-tick`, `counts`, `incidence`, `blocked`, `peak-blocked`, `progress`, `distance-to-exit`, `path-lengths`, `density`, `completion`, `counts-csv`, and `exits-csv`. See the CLI source for JSON input fields. Each record includes the normalized initial scenario and native engine version. SHA-256 detects changes but does not authenticate the record or prove executable provenance.

Distances to exits are straight-line distances, not remaining route lengths. Clearance is evaluated only at saved tick positions, excludes people who already exited and is null with fewer than two active people. Density uses the entire rectangular room area; it does not subtract obstacles or pedestrian footprints. Path length sums consecutive recorded positions, including zero-distance blocked steps. Empty populations have a completion tick of zero and a null completion fraction.

Comparison matches step count, room size, radius, time step and ordered starting positions. Routes, obstacles and speed may differ. Matching fields do not prove shared provenance, and differences are descriptive rather than evidence of real-world evacuation performance. Full histories occupy memory proportional to people times steps; replay cost grows with simulation size. Use bounded scenarios.
