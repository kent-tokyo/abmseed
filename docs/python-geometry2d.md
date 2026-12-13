# Python planar geometry

`abmseed.geometry2d` provides 31 typed, standard-library helpers for Cartesian two-dimensional geometry. It ships in the Python wheel and does not change the native simulation engine. A point or vector is a two-element list or tuple of finite numbers in a common planar coordinate system.

```python
from abmseed import geometry2d as geometry

polygon = [(0, 0), (4, 0), (4, 3), (0, 3)]
print(geometry.polygon_area(polygon))
print(geometry.point_in_polygon((2, 1), polygon))
print(geometry.segment_intersection((0, 0), (4, 3), (0, 3), (4, 0)))
```

The operations are:

1. `add` — vector addition.
2. `subtract` — vector subtraction.
3. `scale` — multiply a vector by a scalar.
4. `dot` — dot product.
5. `cross` — scalar 2D cross product.
6. `magnitude` — Euclidean vector length.
7. `normalize` — unit vector.
8. `distance` — Euclidean distance between points.
9. `distance_squared` — squared Euclidean distance.
10. `manhattan_distance` — L1 distance.
11. `chebyshev_distance` — L-infinity distance.
12. `signed_angle` — signed angle from one vector to another in radians.
13. `angle_between` — unsigned angle in radians.
14. `translate` — translate a point by a vector.
15. `rotate` — rotate a point around an optional origin.
16. `interpolate` — interpolate between segment endpoints.
17. `orientation` — clockwise, collinear or counterclockwise orientation.
18. `project_to_segment` — closest point on a segment.
19. `point_segment_distance` — distance to that segment.
20. `segment_intersection` — classify an intersection as none, a point or an overlap.
21. `segments_intersect` — whether two segments share any point.
22. `polyline_length` — length of consecutive segments.
23. `polygon_perimeter` — closed ring length.
24. `polygon_signed_area` — oriented ring area.
25. `polygon_area` — absolute oriented ring area.
26. `polygon_centroid` — area-weighted centroid, when the oriented area is nonzero.
27. `point_in_polygon` — inside, boundary or outside using even–odd fill.
28. `bounding_box` — smallest axis-aligned box containing the supplied points.
29. `box_contains` — point inclusion in a closed box.
30. `box_intersection` — intersection of two closed boxes, including touching edges.
31. `boxes_intersect` — whether two closed boxes share any point.

`orientation` returns `1` for counterclockwise, `-1` for clockwise and `0` for collinear points. It, segment intersection and polygon boundary tests use exact rational representations of the supplied Python numbers, so no arbitrary epsilon is used. Float inputs are interpreted as their exact binary values; any rounding before the call is already part of the input. Segment endpoints count as intersections. A zero-length segment is treated as a point. Overlap endpoints are returned in lexicographic order. `segment_intersection` returns a dictionary with `kind` and either `point` or `overlap`; `segments_intersect` remains usable when an intersection coordinate cannot be represented as a float.

Polygon functions accept a list of 3–10,000 vertices and close the ring automatically. A repeated final vertex is permitted. Signed area is positive for counterclockwise rings; centroid returns `None` for zero oriented area. Area and centroid are intended for simple rings: self-intersections are not validated and their algebraic results need not equal the area of a filled region. Point inclusion uses the even–odd rule and explicitly reports `boundary`; holes and multipolygons are not represented.

Box bounds are `[xmin, ymin, xmax, ymax]`; degenerate boxes are allowed, and containment and intersection include boundaries. Interpolation requires a fraction in `[0, 1]`. A zero vector has no normalized direction or angle; a normalization or tiny angle whose nonzero component cannot be represented also returns `None`. Exactly opposite vectors have signed angle `+pi`. Rotation uses ordinary floating-point trigonometry and limits angles to ±1e6 radians.

Each input number must be a finite Python integer or float with magnitude at most 1e100; booleans are rejected. Polyline and polygon operations accept at most 10,000 vertices. Scalar results that overflow or have a nonzero value too small to represent as a float return `None`; a point-producing operation raises `ValueError` if a nonzero coordinate is not representable. Other returned coordinates are floats and may be rounded. Exact rational predicates and large polygons can be costly.

These are planar operations, not geodesic calculations or coordinate-reference-system transformations. Do not use longitude/latitude degrees as Euclidean distances without an appropriate projection. The module does not validate polygon topology, estimate measurement uncertainty or infer physical units.
