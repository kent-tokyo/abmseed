# Graph traversal in Python and WebAssembly

Both bindings expose stable node IDs. Deleting a node removes its incident
edges without renumbering remaining nodes. Shortest paths use the fewest edges
and break ties by ascending neighbor ID. A disconnected pair returns `None` in
Python and `undefined` in WebAssembly. An invalid endpoint raises an error.

```python
import abmseed

graph = abmseed.Graph()
for _ in range(4):
    graph.add_node()
for a, b in [(0, 1), (1, 2)]:
    graph.add_edge(a, b)
assert graph.shortest_path(0, 2) == [0, 1, 2]
assert graph.connected_components() == [[0, 1, 2], [3]]
graph.remove_node(1)
assert graph.shortest_path(0, 2) is None
```

`DirectedGraph.shortest_path` follows edge direction. Its
`weakly_connected_components()` method ignores direction, so nodes may share a
weak component without paths in both directions. Components and their members
are sorted by node ID, with isolated nodes included and removed nodes omitted.

The JavaScript graph methods return `Uint32Array` paths and JSON strings for
nested components. Parse the component string before inspecting it.

```javascript
const graph = new DirectedGraph();
for (let i = 0; i < 3; i++) graph.add_node();
graph.add_edge(0, 1);
const path = Array.from(graph.shortest_path(0, 1)); // [0, 1]
const components = JSON.parse(graph.weakly_connected_components()); // [[0, 1], [2]]
graph.free();
```

The JavaScript example assumes the Wasm module has already been initialized and
`DirectedGraph` imported from the generated module. Free graph objects when they
are no longer needed.

Python type stubs describe graph traversal results when the typed package is installed.
