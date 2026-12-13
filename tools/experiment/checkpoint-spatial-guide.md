# Spatial analysis of Schelling checkpoints

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.checkpoint_spatial` analyzes the digest-protected checkpoints described in [checkpoint-guide.md](checkpoint-guide.md). It restores each checkpoint through the installed engine before analyzing it. Grid coordinates start at the top left with x increasing to the right and y increasing downward. The model uses periodic boundaries and the eight adjacent Moore cells.

The Python API provides 20 operations:

1. `cell_grid`: return the attribute at each row and column.
2. `agents`: list stable IDs, attributes and coordinates.
3. `counts`: count vacant, group 1 and group 2 cells.
4. `density`: return occupied cells divided by all cells.
5. `neighbors`: list the eight periodic neighbors of a cell, including IDs where occupied.
6. `agent_neighborhoods`: report each agent's same-group, different-group, occupied and vacant neighbors, same-group share, and unhappy decision.
7. `isolated_agents`: list IDs with no occupied neighbors.
8. `unhappy_agents`: list IDs that fail the checkpoint's threshold.
9. `boundary_agents`: list IDs with at least one different-group neighbor.
10. `contact_counts`: count each undirected neighboring occupied-cell pair by group combination.
11. `group_components`: list connected components of each group.
12. `vacancy_components`: list connected components of vacant cells.
13. `row_profile`: count cell types in each row.
14. `column_profile`: count cell types in each column.
15. `region_counts`: count cell types in a rectangular region.
16. `region_agents`: list agents in a rectangular region.
17. `occupancy_mask`: return a Boolean grid of occupied cells.
18. `attribute_mask`: return a Boolean grid for a selected cell attribute.
19. `displacement`: compare stable IDs and final positions between two compatible checkpoints.
20. `cell_transitions`: count cell attribute transitions between two compatible checkpoints.

Components use eight-neighbor periodic connectivity and return sorted row-major cell indices. Contact counts count each distinct unordered pair once. A region is `[x0, y0, x1, y1]`, with inclusive lower and exclusive upper bounds; it must be nonempty and in bounds, and does not wrap. A same-group share is null for an isolated agent; isolated agents are not unhappy under the model's threshold rule.

Comparison operations require equal dimensions, tick, seed, population and per-ID attributes, as checked by `checkpoint_compare`. These conditions do not prove a shared ancestor. Displacement is the shortest toroidal Manhattan distance between the two final positions; it is not the actual distance travelled during simulation. Transition matrix rows are baseline attributes 0, 1, 2 and columns are treatment attributes 0, 1, 2.

All operations are also available as JSON CLI commands. Single-checkpoint commands read the checkpoint envelope directly:

```sh
python -m tools.experiment.checkpoint_spatial neighborhoods < checkpoint.json
python -m tools.experiment.checkpoint_spatial groups < checkpoint.json
# {"checkpoint": <envelope>, "rectangle": [0, 0, 10, 10]}
python -m tools.experiment.checkpoint_spatial region-counts < region.json
# {"checkpoint": <envelope>, "x": 0, "y": 0}
python -m tools.experiment.checkpoint_spatial neighbors < cell.json
# {"checkpoint": <envelope>, "attribute": 1}
python -m tools.experiment.checkpoint_spatial attribute-mask < mask.json
# {"baseline": <envelope>, "treatment": <envelope>}
python -m tools.experiment.checkpoint_spatial displacement < comparison.json
```

The remaining commands are `grid`, `agents`, `counts`, `density`, `isolated`, `unhappy`, `boundary`, `contacts`, `vacancies`, `rows`, `columns`, `region-agents`, `occupancy-mask`, and `transitions`. Each operation reconstructs the engine state and allocates Python data proportional to the grid or population. These outputs describe simulation state; they do not validate the model against observations.
