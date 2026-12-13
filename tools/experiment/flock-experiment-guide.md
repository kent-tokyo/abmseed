# Replayable Flock experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.flock_experiment` records and analyzes the native deterministic Flock model. Each boid has a stable index, position and velocity in a two-dimensional periodic space. It requires an installed `abmseed` package.

The Python API provides these operations:

1. `initial`: create a flock checkpoint from a configuration and boids.
2. `capture`: wrap a native Flock checkpoint.
3. `restore`: validate and restore a checkpoint.
4. `fork`: change the complete configuration while retaining the state and tick.
5. `regular_schedule`: construct sample offsets including the final partial interval.
6. `run`: simulate at explicit increasing offsets.
7. `check`: rerun and validate an experiment.
8. `final_checkpoint`: retrieve a resumable final state.
9. `frames`: inspect all saved samples.
10. `snapshot`: inspect a sampled offset.
11. `polarization_series`: report native polarization over time.
12. `agent_trajectory`: inspect one boid's sampled states.
13. `neighbors`: list a boid's native interaction neighbors.
14. `neighbor_edges`: list undirected interaction edges.
15. `neighbor_counts`: report each boid's neighbor count.
16. `degree_histogram`: count boids by number of neighbors.
17. `components`: find connected components of the interaction network.
18. `isolated`: list boids with no neighbors.
19. `pair_distance`: compute the periodic minimum-image distance between two boids.
20. `nearest`: report the nearest other boid, breaking distance ties by ID.
21. `speeds`: report each boid's speed.
22. `headings`: report each nonstationary boid's heading in radians.
23. `displacement`: compare initial and final positions by minimum-image distance.
24. `compare`: compare two sampled runs from matching initial boids and dimensions.
25. `write_series`: export sample statistics as CSV.
26. `write_agents`: export sample positions and velocities as CSV.

Example input configuration:

```json
{
  "config": {"width": 10, "height": 10, "radius": 2, "separation": 1, "speed": 1, "dt": 0.1},
  "boids": [
    {"x": 0, "y": 0, "vx": 1, "vy": 0},
    {"x": 9, "y": 0, "vx": 1, "vy": 0}
  ]
}
```

```sh
python -m tools.experiment.flock_experiment initial < initial-request.json > initial.json
# {"steps": 100, "interval": 10}
python -m tools.experiment.flock_experiment schedule < schedule-request.json
# {"checkpoint": <checkpoint envelope>, "offsets": [0, 10, 20, 30]}
python -m tools.experiment.flock_experiment run < run-request.json > run.json
python -m tools.experiment.flock_experiment check < run.json > checked.json
python -m tools.experiment.flock_experiment polarization < run.json
python -m tools.experiment.flock_experiment agents-csv < run.json > positions.csv
# {"record": <experiment envelope>, "offset": 30}
python -m tools.experiment.flock_experiment components < sample-request.json
# {"checkpoint": <checkpoint envelope>, "config": <complete new configuration>}
python -m tools.experiment.flock_experiment fork < fork-request.json > fork.json
```

The other CLI commands are `final`, `frames`, `snapshot`, `agent`, `neighbors`, `edges`, `degrees`, `degree-histogram`, `isolated`, `distance`, `nearest`, `speeds`, `headings`, `displacement`, `compare`, and `series-csv`. See the CLI source for their JSON fields. Forked configurations must satisfy native model constraints; comparison additionally requires the same initial boids, tick, space dimensions and sample offsets. These matching fields do not prove common provenance.

Polarization is the native model's magnitude of summed unit velocity vectors divided by population, with stationary boids included in the denominator; the empty flock reports zero. Stationary headings and nearest neighbors of a single-boid flock are null. Minimum-image distance is the shortest periodic distance between two sampled positions, not actual path length. `neighbors` returns the native per-boid result. Floating-point rounding at an exact radius boundary can make that native relation asymmetric. Edges, degree counts, components and isolation use the undirected union: an edge exists if either boid reports the other as a neighbor.

Records include native checkpoints and use canonical decimal strings for ticks. SHA-256 detects changes but does not authenticate a file or prove the executable's origin. Each query replays the run, stores every boid at every sample and may repeatedly build native neighbor indices. Nearest-neighbor analysis compares all pairs. Use modest flock sizes and sample counts; outputs describe the simulation, not empirical validation.
