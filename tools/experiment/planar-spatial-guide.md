# Analyze planar point patterns

`tools.experiment.planar_spatial` supplies 24 descriptive functions for Cartesian point data and spatial graph attributes. It is a repository experiment tool, not part of the published wheel. Coordinates must use the same planar coordinate system and units. Longitude/latitude degrees are not Cartesian distances; project geographic data appropriately before using these functions.

```python
from tools.experiment import planar_spatial as spatial

points = [[0, 0], [3, 0], [0, 4]]
print(spatial.centroid(points))
print(spatial.nearest_neighbors(points))
graph = spatial.radius_graph(points, radius=4)
print(spatial.morans_i(graph, [1, 2, 4]))
print(spatial.quadrat_counts(points, [0, 0, 3, 4], columns=3, rows=2))
```

The 24 operations are:

1. `bounds` — point bounding box.
2. `centroid` — arithmetic mean coordinate.
3. `weighted_centroid` — mean coordinate with nonnegative weights.
4. `pairwise_distances` — each unordered point pair and its distance.
5. `distance_matrix` — symmetric pairwise distance matrix.
6. `nearest_neighbors` — nearest other point per point, breaking ties by index.
7. `radius_pairs` — unordered pairs at or within a given radius.
8. `mean_nearest_distance` — mean nearest-other-point distance.
9. `mean_pair_distance` — mean unordered-pair distance.
10. `min_pair_distance` — minimum unordered-pair distance.
11. `max_pair_distance` — maximum unordered-pair distance.
12. `bounding_box_area` — area of the point bounding box.
13. `radius_graph` — undirected graph of pairs within a radius.
14. `knn_graph` — undirected union or mutual k-nearest-neighbor graph.
15. `quadrat_counts` — counts per rectangular cell.
16. `quadrat_density` — cell counts divided by cell area.
17. `quadrat_dispersion` — population variance of counts divided by mean count.
18. `g_function` — empirical fraction of points with a nearest neighbor within a radius.
19. `f_function` — empirical fraction of supplied query locations within a radius of a point.
20. `ripley_k` — uncorrected finite-sample K estimate in a supplied rectangle.
21. `ripley_l` — square root of (K / pi).
22. `distance_histogram` — unordered-pair distance counts with underflow and overflow.
23. `morans_i` — global Moran's I for attributes on an undirected snapshot.
24. `gearys_c` — global Geary's C for attributes on an undirected snapshot.

Input point indices become stable graph node IDs. Duplicate coordinates are allowed and can be neighbors at zero distance. A point is never its own neighbor. k-nearest ties use the lowest node ID. The union graph includes an edge if either endpoint selected the other; the mutual graph requires both selections. Generated graphs are ordinary digest-protected `network_snapshot` envelopes.

Quadrat extents are `[xmin, ymin, xmax, ymax]` with positive area. Rows run from minimum to maximum y, and columns from minimum to maximum x. An interior boundary belongs to the cell above or to its right; the maximum boundary belongs to the final cell. All points must lie within the supplied extent. Quadrat dispersion uses population variance, not the sample variance used in some dispersion tests. Histograms use left-closed, right-open bins, except that the last bin includes its upper edge.

The K estimator is `area * ordered_pairs / (n * (n - 1))`, with self-pairs excluded and both directions counted. It applies **no edge correction** and can be biased near boundaries; L is `sqrt(K / pi)`, without subtracting the radius. G and F are empirical fractions, not fitted distributions or significance tests. F uses exactly the caller's query locations. Spatial sampling, edge effects, coordinate projection, null hypotheses and uncertainty must be addressed separately.

Moran's I and Geary's C use binary undirected adjacency or optional row-standardized weights. Values are aligned with allocated node slots; removed nodes must have `None`, and active isolates contribute to the global mean and variance but no neighbor weight. Both statistics return `None` for a constant attribute, fewer than two active nodes, or no edges. No p-value or inference is provided. Decimal intermediates reduce cancellation in the attribute statistics; input floats may already have lost precision.

Inputs are limited to 1,000 points, graphs to 100,000 edges, and coordinate magnitudes to 1e100. Pairwise operations use quadratic time and memory; use modest inputs. Degenerate extents, invalid values and unrepresentable areas or densities raise errors. Mean/minimum/maximum pair distance and G return `None` when there is only one point. Snapshot digests detect accidental changes; they are not signatures or evidence of data provenance.
