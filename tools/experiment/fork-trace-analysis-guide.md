# Paired fork decision traces

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.fork_trace_analysis` records and analyzes decisions made after a checked threshold fork. It uses the checkpoint fork format from `checkpoint_fork_record`. The installed `abmseed` engine must match the checkpoint. The trace includes every agent's decision for every tick and both final checkpoints; its digest detects changes but does not authenticate its origin.

The Python API and CLI offer the following operations:

1. `create`: trace both sides of a fork and save a digest-protected record.
2. `check`: recompute the entire trace and final states with the installed engine.
3. `differences`: return all differing paired decisions.
4. `agent_timeline` (`agent`): show one stable agent's decisions over time.
5. `tick_decisions` (`tick`): show all paired decisions at one tick.
6. `first_decision`: locate the first difference in any decision field.
7. `first_movement`: locate the first difference in resulting agent positions.
8. `happiness_differences`: filter by unhappy status.
9. `proposal_differences`: filter by proposed target.
10. `movement_differences`: filter by whether a proposal succeeded.
11. `position_differences`: filter by the position before the tick.
12. `same_count_differences`: filter by same-group neighbor count.
13. `occupied_count_differences`: filter by occupied-neighbor count.
14. `agent_summary`: count differences, moves and unhappy decisions per agent.
15. `tick_summary`: count differences, moves and unhappy decisions per tick.
16. `collisions`: identify targets with multiple competing proposals.
17. `origin_heatmap`: count decision origins by cell.
18. `proposal_heatmap`: count proposed targets by cell.
19. `arrival_heatmap`: count successful target arrivals by cell.
20. `final_states`: return both resumable final checkpoints.
21. `write_csv`: export paired decisions in tick and stable-ID order.

For each frame, the tick is the absolute tick *after* its recorded decisions are applied. Ticks are decimal strings to preserve full u64 precision. Origins, targets and heatmap cells are row-major indices; a null target means no proposal. An unsuccessful proposal has `moved: false`. The first movement difference compares resulting positions, so it may arise even if both sides report the same move flag. Collision counts include all proposals to the target, not only the winning proposal.

Example CLI workflow:

```sh
# {"fork_record": <fork envelope>, "steps": 20}
python -m tools.experiment.fork_trace_analysis create < trace-request.json > trace.json
python -m tools.experiment.fork_trace_analysis check < trace.json > checked.json
python -m tools.experiment.fork_trace_analysis first-decision < trace.json
python -m tools.experiment.fork_trace_analysis tick-summary < trace.json
python -m tools.experiment.fork_trace_analysis csv < trace.json > decisions.csv
# {"trace": <trace envelope>, "agent_id": 0}
python -m tools.experiment.fork_trace_analysis agent < agent-request.json
# {"trace": <trace envelope>, "tick": "21"}
python -m tools.experiment.fork_trace_analysis tick < tick-request.json
# {"trace": <trace envelope>, "side": "baseline"}
python -m tools.experiment.fork_trace_analysis arrival-heatmap < heatmap-request.json
```

Other command names use hyphens: `differences`, `first-movement`, `happiness-differences`, `proposal-differences`, `movement-differences`, `position-differences`, `same-differences`, `occupied-differences`, `agent-summary`, `collisions`, `origin-heatmap`, `proposal-heatmap`, and `final`.

Every query replays and verifies the complete trace before returning data, and trace creation stores all agent decisions in memory. Time and storage grow with steps times population. Use short runs or selected forks for investigation; this is not a streaming interface. Replay establishes agreement with the installed engine, not source provenance or real-world validity.
