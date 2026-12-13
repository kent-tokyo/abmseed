# Offline fork replay HTML

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.fork_replay_html` turns a checked Schelling checkpoint fork into one self-contained HTML file. Python runs both simulations and embeds their frames; the browser displays those saved frames and does not run the engine. No network connection or additional package is required to open the result.

The generated replay provides:

1. A baseline grid.
2. A treatment grid shown beside it.
3. Synchronized playback of both grids.
4. A timeline slider.
5. Play and pause controls.
6. Four playback speeds.
7. Previous and next step controls.
8. Jump to the initial state.
9. Jump to the final state.
10. Jump to the first decision difference and select that agent.
11. Jump to the first resulting-position difference and select that agent.
12. Jump to the previous step with a decision difference.
13. Jump to the next step with a decision difference.
14. Highlight cells whose attributes differ.
15. Select an agent by clicking an occupied cell.
16. Select an agent by stable ID.
17. Show the selected agent's position in each condition.
18. Show the selected agent's neighbor counts and unhappy decisions.
19. Show proposed destinations and movement outcomes.
20. Show the tick, seed, thresholds and source fork digest.
21. Navigate steps with left/right arrow keys outside form controls.
22. Embed the original fork, all frames and both final checkpoints in the HTML.

Create the file from a `checkpoint_fork_record` envelope:

```sh
# {"fork_record": <fork envelope>, "steps": 20}
python -m tools.experiment.fork_replay_html < replay-request.json > replay.html
```

The Python functions `build(fork_record, steps)` and `render(fork_record, steps)` return the frame data and complete HTML respectively. The initial frame is step zero; later decision details describe the step that produced the visible frame. Decision difference compares all decision fields. Resulting-position difference compares each agent's final location after a step, even if both movement flags are equal. Yellow cells indicate a difference in cell attributes; agents can occupy different positions without changing those cell attributes. The selected agent is colored purple in both panels.

Absolute ticks are stored as decimal strings. The fork digest identifies the input fork record; it is not a signature and does not authenticate the HTML. The file does not verify its embedded content when opened. Verify the original fork and preserve the source data separately if provenance matters.

The generator stores both grids, positions and decision arrays for every step in memory and embeds them in the output. File size and rendering time grow with grid area, population and steps. Use short traces and moderate grid sizes; browser canvas size and memory limits vary. The visualization displays a simulation, not empirical validation.
