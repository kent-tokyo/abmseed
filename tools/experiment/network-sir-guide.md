# Reproducible network SIR experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.network_sir` provides a small synchronous susceptible–infectious–removed model on a checked undirected network snapshot. It is a Python experiment example using `abmseed`'s deterministic keyed random sampler; it does not assert empirical validity or model-specific disease parameters.

Each live node has state `S`, `I`, or `R`. Removed graph IDs are not agents. At the start of each step, scheduled vaccination moves susceptible nodes to `R`; requests for nodes already infectious or removed have no effect. Each remaining susceptible node has one transmission trial for each neighbor infectious at the start of the step. Infectious nodes then undergo a recovery trial. Newly infected nodes cannot transmit or recover until the next step. Initial vaccination also starts nodes in `R`.

Transmission and recovery probabilities are integers in parts per million, from 0 to 1,000,000 inclusive. Each transmission draw is keyed by `(seed, previous_tick, susceptible_id, source_id)` and each recovery draw by `(seed, previous_tick, infectious_id, 0)`. Node IDs and tick order make results independent of graph edge input order. If multiple neighbors transmit successfully in the same step, the smallest source ID is recorded; this deterministic attribution can bias source counts and does not identify a real transmission path. Recovery and transmission trials occur for disjoint node states within a step; the same key can occur across counterfactual runs when a node's state differs.

An input specification is:

```json
{
  "graph": "<replace with an undirected network snapshot envelope>",
  "seed": 17,
  "steps": 10,
  "transmission_ppm": 150000,
  "recovery_ppm": 100000,
  "infected": [0],
  "initial_vaccinated": [],
  "vaccinations": [{"tick": 3, "nodes": [1, 2]}]
}
```

The workflow supports these operations:

1. Run a synchronous network SIR simulation.
2. Replay and validate a digest-protected run.
3. Inspect all saved frames.
4. Inspect the state at a tick.
5. Report susceptible, infectious and removed counts.
6. List new infection events and attributed sources.
7. List recovery events.
8. List successful scheduled vaccinations.
9. Report infection incidence by tick.
10. Report infectious prevalence by tick.
11. Report cumulative infections, including initially infected nodes.
12. Follow one node's state over time.
13. Report the full infection lineage, including initial cases.
14. Count attributed infections by source node.
15. Report final counts, peak infectious count and its first tick.
16. Report the first tick with no infectious nodes.
17. Report infection fraction and vaccination counts.
18. Run a batch over distinct seeds.
19. Replay and validate a batch.
20. Summarize batch runs.
21. Compare matching seeds across intervention or probability scenarios.
22. Export counts as CSV.
23. Export infection lineage as CSV.
24. Export each live node's state over time as CSV.

CLI examples:

```sh
python -m tools.experiment.network_sir run < scenario.json > run.json
python -m tools.experiment.network_sir check < run.json > checked.json
python -m tools.experiment.network_sir summary < run.json
python -m tools.experiment.network_sir lineage < run.json
python -m tools.experiment.network_sir counts-csv < run.json > counts.csv
# {"record": <run envelope>, "node": 0}
python -m tools.experiment.network_sir node < node-request.json
# {"template": <scenario without seed>, "seeds": [17, 18, 19]}
python -m tools.experiment.network_sir batch < batch-request.json > batch.json
# {"baseline": <batch envelope>, "treatment": <batch envelope>}
python -m tools.experiment.network_sir compare < comparison.json
```

Other commands are `frames`, `state`, `counts`, `infections`, `recoveries`, `vaccinations`, `incidence`, `prevalence`, `cumulative`, `offspring`, `check-batch`, `batch-summary`, `infections-csv`, and `states-csv`. A batch comparison requires equal graph, seed order, steps, initial infected list and initial vaccinated list; it may vary probabilities and scheduled vaccination. Paired differences are descriptive, not significance tests.

A digest detects changes but is not a signature or proof of executable provenance. Every query replays the run or batch before returning results. The implementation stores every node state at every tick and evaluates contacts in Python, so runtime and memory grow with the graph, steps, edges and seeds. Use modest graphs and experiment sizes.
