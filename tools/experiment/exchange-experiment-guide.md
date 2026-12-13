# Replayable Exchange experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.exchange_experiment` records and analyzes sampled states of the native Exchange model. Each agent starts with balance 10; on each step, an agent whose balance is at least the configured minimum gives one unit to another agent. The engine updates all balances together and preserves total wealth. This tool requires an installed `abmseed` package.

The Python API provides these operations:

1. `initial`: create a checked initial checkpoint.
2. `capture`: wrap a native Exchange checkpoint in a digest envelope.
3. `restore`: validate and restore a checkpoint.
4. `fork`: change the minimum while retaining balances, seed and tick.
5. `regular_schedule`: create a sampled schedule including the final partial interval.
6. `run`: simulate at explicit increasing offsets, starting at zero.
7. `check`: rerun and validate the recorded experiment.
8. `final_checkpoint`: retrieve a resumable final state.
9. `frames`: inspect all sampled states.
10. `snapshot`: inspect one sampled offset.
11. `gini_series`: report inequality over time.
12. `empty_series`: report the number of zero balances over time.
13. `agent_trajectory`: follow a stable agent ID across samples.
14. `histogram`: count agents at each balance.
15. `ranks`: rank balances with tied values receiving average ranks.
16. `quantile`: calculate a linearly interpolated balance quantile.
17. `lorenz_curve`: return cumulative population and wealth shares.
18. `top_share`: report the share of wealth held by the richest k agents.
19. `bottom_share`: report the share held by the poorest k agents.
20. `below`: list IDs with balances below a specified limit.
21. `net_changes`: report each agent's initial-to-final net balance change.
22. `compare`: compare paired sampled experiments started from matching state, seed and tick.
23. `write_series`: export sampled statistics as CSV.
24. `write_agents`: export sampled agent balances as CSV.

A checkpoint stores the complete native state in a SHA-256 envelope. Minimum, seed and tick are canonical decimal u64 strings. The run validates the engine version, canonical fields, unique increasing u32 offsets and tick overflow; it also checks total wealth and empty counts at each sample. The digest detects changes but is not a signature or proof of binary provenance.

CLI examples:

```sh
# {"population": 100, "minimum": 1, "seed": 17}
python -m tools.experiment.exchange_experiment initial < initial-request.json > initial.json
# {"steps": 100, "interval": 10}
python -m tools.experiment.exchange_experiment schedule < schedule-request.json
# {"checkpoint": <checkpoint envelope>, "offsets": [0, 10, 20, 30]}
python -m tools.experiment.exchange_experiment run < run-request.json > run.json
python -m tools.experiment.exchange_experiment check < run.json > checked.json
python -m tools.experiment.exchange_experiment gini < run.json
python -m tools.experiment.exchange_experiment agents-csv < run.json > agents.csv
# {"record": <experiment envelope>, "offset": 30}
python -m tools.experiment.exchange_experiment lorenz < snapshot-request.json
# {"checkpoint": <checkpoint envelope>, "minimum": 5}
python -m tools.experiment.exchange_experiment fork < fork-request.json > fork.json
```

The other commands are `final`, `frames`, `snapshot`, `empty`, `agent`, `histogram`, `ranks`, `quantile`, `top-share`, `bottom-share`, `below`, `net-changes`, `compare`, and `series-csv`. See the CLI source for their JSON fields. Comparison requires matching initial balances, seed, tick and offsets; the minimum may differ. Those matching fields do not prove common provenance. Agent changes are net differences between snapshots, not actual transaction paths.

For Lorenz and share calculations all wealth is included; a tie at a top/bottom cutoff does not affect the sum because tied balances are equal. The percentile uses linear interpolation at `(n - 1) * p`. These descriptive outputs are not empirical validation or inference. Every query replays the experiment, and each sample stores every agent balance; memory and replay time grow with population, steps and sample count.
