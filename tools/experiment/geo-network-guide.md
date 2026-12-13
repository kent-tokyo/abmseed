# GeoJSON line networks

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.geo_network` converts a limited GeoJSON FeatureCollection of
LineStrings into an abmseed network, then provides distance and route analysis.
It is a repository experiment tool, not part of the installed Python wheel API.

Input coordinates are `[longitude, latitude]` in decimal degrees on WGS84.
Each feature must have a unique string `id`, `type: "Feature"`, a LineString
geometry and `properties` as an object or null. Feature IDs follow the paired
metric-series identifier rules. Only two-dimensional LineStrings are supported;
points, polygons, multi-geometries, extra GeoJSON fields and projected
coordinate reference systems are rejected. Each line needs at least two points
and every consecutive segment must have nonzero spherical length. Latitude
must lie in [-90, 90], longitude in [-180, 180], and all coordinates must be
finite. Integer coordinates must be exactly representable as f64.

```python
from tools.experiment import geo_network as geo

roads = {'type': 'FeatureCollection', 'features': [
    {'type': 'Feature', 'id': 'road-a', 'properties': {'name': 'A'},
     'geometry': {'type': 'LineString', 'coordinates': [[0, 0], [1, 0], [1, 1]]}},
]}
network = geo.create(roads, directed=False)
print(geo.shortest_path(network, source=0, target=2))
model_graph = geo.graph_snapshot(network)
```

Node IDs are assigned by sorting exact longitude/latitude pairs; feature order
does not affect them. Equal coordinate pairs connect. Lines that cross without
an explicit shared coordinate **do not** connect. `180` and `-180` longitude
are geographically equivalent for distance but are distinct coordinate keys,
so they do not join unless the input uses the same pair. In a directed graph,
each segment follows the coordinate order; an undirected graph ignores that
order. Repeated segments collapse into one network edge with sorted source
feature IDs. Feature length includes repeated traversals; network total length
counts each distinct edge once. No road direction, speed, turn restriction,
access rule, bridge, tunnel, address or intersection is inferred.

The network is digest-protected and retains the normalized source GeoJSON,
derived nodes, edges and runtime versions. `inspect` verifies the digest and
reconstructs the network using the recorded abmseed version and Python
implementation/version. A digest detects changes, not authorship; metadata does
not prove the input map is correct. Preserve the original source and its
license separately. Sharing a record shares its feature properties and
coordinates, which may include sensitive location data.

The Python and JSON CLI APIs provide these operations:

1. `create` and 2. `inspect` build and verify a network.
3. `nodes`, 4. `edges`, 5. `geojson`, 6. `feature_ids`, 7. `node`, and
8. `feature` inspect source and topology.
9. `graph_snapshot` exports a checked native-compatible graph snapshot.
10. `bounds`, 11. `counts`, 12. `total_length`, and 13. `length_summary`
report network properties.
14. `neighbors`, 15. `degrees`, and 16. `edge` inspect connectivity.
17. `nearest_nodes` and 18. `nearest_node` find nodes by geographic distance.
19. `shortest_path`, 20. `shortest_distance`, 21. `route_geojson`,
22. `distances_from`, and 23. `reachable_within` use edge lengths for routing.
24. `select_bbox` selects nodes in an ordered non-wrapping bounding box.
25. `isolated_nodes`, 26. `weak_components`, 27. `strong_components`, and
28. `density` summarize graph structure.
29. `feature_length` and 30. `feature_segments` inspect a source feature.
31. `haversine` and 32. `initial_bearing` operate on coordinate pairs.
33. `write_nodes_csv` and 34. `write_edges_csv` export topology.

Distances use the Haversine formula on a sphere of radius 6,371,008.8 m and
choose the shorter longitude arc across the antimeridian. These are spherical
approximations, not WGS84 ellipsoidal geodesics, surveyed road lengths, travel
times or routing costs. A single GeoJSON segment is treated as a shortest
spherical arc for its length; intermediate points change the resulting length.
Bearing is measured clockwise from north and is null for coincident or exactly
antipodal points. Coordinate equality and floating-point results are exact to
the supplied f64 values; no tolerance-based snapping is performed.

Dijkstra routing sums the deduplicated segment lengths and respects direction.
Unreachable destinations return null. A same-node path has zero distance; its
GeoJSON export repeats the coordinate to form a two-position LineString.
Reachability distance is inclusive. Ties are resolved deterministically by
node IDs and discovery order; a route is not guaranteed to be the unique or
lexicographically smallest shortest path. Bounds are the minimum and maximum
raw longitudes and do not describe a minimal antimeridian-wrapping box;
`select_bbox` rejects a wrapping query. Split such a query into two boxes.

The input is limited to 1,000 features, 5,000 unique nodes, 20,000 segments,
and 5 MB of canonical source JSON. These limits are safeguards, not performance
guarantees. Routing and topology queries reconstruct and verify the source on
each call. CLI operation names replace underscores with hyphens and read a
JSON object matching the Python arguments, e.g. `python -m
 tools.experiment.geo_network shortest-path` accepts `{"record": <record>,
"source": 0, "target": 2}`. CSV export commands are `nodes-csv` and
`edges-csv`; `haversine` and `initial-bearing` accept `a` and `b` coordinates.
