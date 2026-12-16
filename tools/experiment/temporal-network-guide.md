# Analyze changing networks over time

`tools.experiment.temporal_network` adds time-aware analysis to the existing `network_snapshot` envelopes. It is a repository experiment tool, not part of the published wheel. Frames contain strictly increasing, nonnegative integer ticks and snapshots with a consistent directedness. The snapshots are checked for their existing engine version and SHA-256 integrity. The enclosing timeline has its own digest; these digests detect changes but are not signatures and do not authenticate provenance.

```python
from tools.experiment import network_snapshot as graph
from tools.experiment import temporal_network as temporal

first = graph.create(False, 4, [], [[0, 1]])
second = graph.create(False, 4, [], [[1, 2]])
third = graph.create(False, 4, [], [[2, 3]])
timeline = temporal.create([
    {'tick': 0, 'snapshot': first},
    {'tick': 2, 'snapshot': second},
    {'tick': 5, 'snapshot': third},
])
print(temporal.changes(timeline))
print(temporal.earliest_arrivals(timeline, source=0))
print(temporal.foremost_path(timeline, source=0, target=3))
print(temporal.summaries_csv(timeline))
```

The analysis includes tick lookup and inclusive windows; additions and removals of nodes and edges; retained counts, Jaccard overlap, retention and turnover for both nodes and edges; comparison of nonadjacent frames; union and intersection snapshots; node and edge counts, isolated nodes and density per frame; directed in/out degree history; edge presence and endpoint availability history; edge first/last observation and persistence relative to all or eligible frames; earliest arrivals and foremost paths; and CSV exports for summaries, changes, persistence and arrivals. Empty-set Jaccard is defined as one; retention with an empty starting set and density for fewer than two nodes are undefined (`None`, or an empty CSV cell). A node is considered the same individual across frames when its numeric ID is the same; the caller must maintain that identity convention.

Temporal paths allow waiting only while the current node is live at every observed frame. At each frame, at most one edge can be traversed, using the previous reachability state; directed edges can only be traversed in their direction. The source must be live in the first frame at or after the requested start tick. Its arrival is recorded at that frame's tick. Paths that arrive at the same earliest tick are selected deterministically by sorted edge order. A node observed absent and later live again cannot carry a waiting path across that absence, though it can be reached again. Previously recorded earliest arrivals remain historical results. No interpolation or events between frames are inferred.

A union snapshot ignores time order and can contain paths that were never temporally feasible. Persistence is a fraction of observed frames, not elapsed time or evidence of continuous presence between samples. Node absence may mean removal or simply missing observation depending on the source; the algorithm treats it as absence. Ticks need not be equally spaced. Snapshots may use different slot counts and removed IDs; union and intersection preserve the shared numeric ID space without renumbering.

A timeline accepts at most 500 frames, 10,000 slots per snapshot, 100,000 slots summed across frames and 100,000 edges summed across frames. Analysis operates in memory and may be costly near these limits. Retain data provenance and the sampling method separately; results describe supplied snapshots, not the unobserved network.
