# Python agent registry and decision records

`abmseed.agents.AgentRegistry` is a bounded convenience layer for small custom Python models with heterogeneous agent kinds, stable IDs and explicit lifecycle or decision records. It ships inside the Python wheel. It does not call model callbacks or advance a simulation automatically.

```python
from abmseed.agents import AgentRegistry, compare_agents, first_divergence

agents = AgentRegistry(seed=42)
buyer, seller = agents.add_many([
    {'kind': 'Buyer', 'attributes': {'wealth': 10}},
    {'kind': 'Seller', 'attributes': {'wealth': 20}},
])
agents.record_decision(buyer, 'purchase', {'price': 3})
agents.patch(buyer, {'wealth': 7})
agents.advance_tick()
branch = agents.fork(seed=43)
branch.record_decision(buyer, 'purchase', {'price': 4})
print(compare_agents(agents, branch))
print(first_divergence(agents, branch))
print(branch.random_order(stream=0))
checkpoint = branch.to_json()
restored = AgentRegistry.from_json(checkpoint)
```

The API provides 33 operations:

1. `seed` — retrieve the registry seed.
2. `tick` — retrieve the current tick.
3. `advance_tick` — explicitly advance the tick.
4. `add` — create an agent.
5. `add_many` — validate and create a batch of agents.
6. `remove` — retire an active agent.
7. `remove_many` — validate and retire a batch.
8. `replace` — replace an agent's attributes.
9. `patch` — shallow-update an agent's attributes.
10. `patch_many` — validate and update a batch.
11. `unset` — remove named attributes.
12. `reclassify` — change an agent's kind.
13. `get` — retrieve a detached agent record.
14. `exists` — check whether an ID is active.
15. `ids` — list active IDs in ascending order.
16. `records` — retrieve detached active records.
17. `count` — count active agents.
18. `count_by_kind` — count active agents by kind.
19. `by_kind` — retrieve agents of one kind.
20. `filter_equal` — filter by a type-sensitive JSON attribute value.
21. `record_decision` — append an explicitly supplied decision outcome.
22. `events` — retrieve lifecycle and decision events, optionally by action.
23. `decisions` — retrieve decision events, including for retired IDs.
24. `random_values` — use one native batch call for per-agent random u64 values.
25. `random_samples` — use one native batch call for bounded per-agent samples.
26. `random_order` — sort active IDs by native keyed draws, breaking ties by ID.
27. `snapshot` — create a digest-protected registry snapshot.
28. `from_snapshot` — validate and restore a snapshot.
29. `to_json` — serialize a snapshot.
30. `from_json` — validate and restore serialized JSON.
31. `fork` — copy current state and optionally change the seed.
32. `first_divergence` — find the first differing event by sequence.
33. `compare_agents` — list added, removed and changed active IDs.

IDs are monotonically allocated u32 integers starting at zero and are never reused within a registry, including after removal. Tick and seed are u64 integers; stream and random-sample bound are u32, with a positive bound. Snapshot IDs, ticks and seeds are decimal strings for safe JSON interchange. `add_many`, `remove_many` and `patch_many` validate the complete batch before applying it; duplicate IDs are rejected. Patches replace top-level keys only. Getters, event accessors, snapshots and forks return copies, so editing them does not mutate the original registry.

Kinds and decision labels start with an ASCII letter and contain only letters, digits and underscores. Attributes are JSON objects with bounded nested JSON values: signed 64-bit integers, finite floats of magnitude at most 1e100, booleans, strings, nulls, lists and objects. Attribute objects are at most 4,096 encoded bytes; decision outcomes are at most 2,048. The registry permits at most 1,000 active agents and 5,000 events. JSON nesting, collection sizes and snapshot size are also bounded. It is not intended to replace the native engine for large populations.

Birth, update, reclassification and removal events store a SHA-256 hash of the relevant attributes, not the historical attribute values. Decision events retain the explicitly supplied label and outcome. Snapshot restoration checks digest, event sequence, tick order, ID allocation, lifecycle transitions and the final live attributes against their hashes. The digest detects accidental changes; it is not a signature and cannot authenticate provenance or reconstruct past attribute values. Preserve model code, engine version, experiment conditions and any sensitive data policy separately.

`first_divergence` compares event sequences, including tick, ID, action and recorded detail. It does not prove causality, compare unrecorded decisions, or report a tick difference if no event differs. `compare_agents` compares active state only. Both assume IDs in the two registries refer to the same individuals; unrelated registries can allocate the same ID independently.

Random draws use the installed native `random_draws` and `random_samples` functions with `(seed, tick, agent ID, stream)`. Tick changes only when `advance_tick` is called. Reusing a seed in a fork couples draws for matching IDs and streams; it does not by itself establish independence, identical model logic or cross-version reproducibility. Save the engine version separately. The registry and its event log are mutable and are not thread-safe.
