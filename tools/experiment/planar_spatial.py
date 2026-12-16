"""Bounded descriptive statistics for planar points and graph attributes.

Coordinates are Cartesian, not longitude/latitude. Point indices are stable
node IDs when a neighborhood graph is created.
"""
from decimal import Decimal, localcontext
import math

from . import network_snapshot as ns

_MAX_POINTS = 1000
_MAX_EDGES = 100_000
_LIMIT = 1e100


def _number(value, label):
    if type(value) not in (int, float):
        raise ValueError(f'invalid {label}')
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f'invalid {label}') from None
    if not math.isfinite(result) or abs(result) > _LIMIT or (type(value) is int and int(result) != value):
        raise ValueError(f'invalid {label}')
    return result


def _points(points):
    if not isinstance(points, list) or not 1 <= len(points) <= _MAX_POINTS:
        raise ValueError('expected 1 to 1000 points')
    result = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError('each point must have two coordinates')
        result.append((_number(p[0], 'x'), _number(p[1], 'y')))
    return result


def _radius(value):
    r = _number(value, 'radius')
    if r < 0:
        raise ValueError('radius must be nonnegative')
    return r


def _extent(extent):
    if not isinstance(extent, (list, tuple)) or len(extent) != 4:
        raise ValueError('extent must be [xmin, ymin, xmax, ymax]')
    x0, y0, x1, y1 = [_number(v, 'extent') for v in extent]
    if x1 <= x0 or y1 <= y0:
        raise ValueError('extent must have positive width and height')
    area = (x1 - x0) * (y1 - y0)
    if area == 0 or not math.isfinite(area):
        raise ValueError('extent area is not representable')
    return x0, y0, x1, y1


def _within(points, extent):
    x0, y0, x1, y1 = extent
    if any(not (x0 <= x <= x1 and y0 <= y <= y1) for x, y in points):
        raise ValueError('point outside extent')


def _pairs(points):
    return [(i, j, math.dist(points[i], points[j])) for i in range(len(points)) for j in range(i + 1, len(points))]


def bounds(points):
    pts = _points(points)
    return [min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts)]


def centroid(points):
    pts = _points(points)
    return [math.fsum(p[0] for p in pts) / len(pts), math.fsum(p[1] for p in pts) / len(pts)]


def weighted_centroid(points, weights):
    pts = _points(points)
    if not isinstance(weights, list) or len(weights) != len(pts):
        raise ValueError('one weight per point is required')
    w = [_number(v, 'weight') for v in weights]
    if any(v < 0 for v in w) or not any(v > 0 for v in w):
        raise ValueError('weights must be nonnegative and not all zero')
    scale = max(w)
    w = [v / scale for v in w]
    total = math.fsum(w)
    return [math.fsum(p[0] * v for p, v in zip(pts, w)) / total,
            math.fsum(p[1] * v for p, v in zip(pts, w)) / total]


def pairwise_distances(points):
    return [{'a': i, 'b': j, 'distance': d} for i, j, d in _pairs(_points(points))]


def distance_matrix(points):
    pts = _points(points)
    result = [[0.0] * len(pts) for _ in pts]
    for i, j, d in _pairs(pts):
        result[i][j] = result[j][i] = d
    return result


def nearest_neighbors(points):
    pts = _points(points)
    best = [None] * len(pts)
    for i, j, d in _pairs(pts):
        for a, b in ((i, j), (j, i)):
            if best[a] is None or (d, b) < best[a]:
                best[a] = (d, b)
    return [{'point': i, 'neighbor': None if v is None else v[1], 'distance': None if v is None else v[0]} for i, v in enumerate(best)]


def radius_pairs(points, radius):
    r = _radius(radius)
    return [{'a': i, 'b': j, 'distance': d} for i, j, d in _pairs(_points(points)) if d <= r]


def mean_nearest_distance(points):
    rows = nearest_neighbors(points)
    return None if rows[0]['distance'] is None else math.fsum(r['distance'] for r in rows) / len(rows)


def mean_pair_distance(points):
    rows = _pairs(_points(points))
    return None if not rows else math.fsum(row[2] for row in rows) / len(rows)


def min_pair_distance(points):
    rows = _pairs(_points(points))
    return None if not rows else min(row[2] for row in rows)


def max_pair_distance(points):
    rows = _pairs(_points(points))
    return None if not rows else max(row[2] for row in rows)


def bounding_box_area(points):
    x0, y0, x1, y1 = bounds(points)
    area = (x1 - x0) * (y1 - y0)
    if area == 0 and x1 > x0 and y1 > y0:
        raise ValueError('bounding box area is not representable')
    return area


def radius_graph(points, radius):
    pts = _points(points)
    r = _radius(radius)
    links = [[i, j] for i, j, d in _pairs(pts) if d <= r]
    if len(links) > _MAX_EDGES:
        raise ValueError('edge budget exceeded')
    return ns.create(False, len(pts), [], links)


def knn_graph(points, k, *, mode='union'):
    pts = _points(points)
    if type(k) is not int or not 1 <= k < len(pts):
        raise ValueError('k must be between 1 and n-1')
    if mode not in ('union', 'mutual'):
        raise ValueError('mode must be union or mutual')
    if len(pts) * k > 2 * _MAX_EDGES:
        raise ValueError('neighbor work budget exceeded')
    neighbors = [[] for _ in pts]
    for i, j, d in _pairs(pts):
        neighbors[i].append((d, j))
        neighbors[j].append((d, i))
    chosen = [set(j for _, j in sorted(row)[:k]) for row in neighbors]
    edges = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            a, b = j in chosen[i], i in chosen[j]
            if (a or b) if mode == 'union' else (a and b):
                edges.append([i, j])
                if len(edges) > _MAX_EDGES:
                    raise ValueError('edge budget exceeded')
    return ns.create(False, len(pts), [], edges)


def quadrat_counts(points, extent, columns, rows):
    pts, box = _points(points), _extent(extent)
    if type(columns) is not int or type(rows) is not int or not 1 <= columns <= 100 or not 1 <= rows <= 100:
        raise ValueError('invalid quadrat dimensions')
    _within(pts, box)
    x0, y0, x1, y1 = box
    result = [[0] * columns for _ in range(rows)]
    for x, y in pts:
        i = min(columns - 1, int((x - x0) / (x1 - x0) * columns))
        j = min(rows - 1, int((y - y0) / (y1 - y0) * rows))
        result[j][i] += 1
    return result


def quadrat_density(points, extent, columns, rows):
    counts = quadrat_counts(points, extent, columns, rows)
    x0, y0, x1, y1 = _extent(extent)
    area = ((x1 - x0) * (y1 - y0)) / (columns * rows)
    if not area:
        raise ValueError('cell area is not representable')
    result = [[count / area for count in row] for row in counts]
    if any(not math.isfinite(x) for row in result for x in row):
        raise ValueError('density is not representable')
    return result


def quadrat_dispersion(points, extent, columns, rows):
    counts = [x for row in quadrat_counts(points, extent, columns, rows) for x in row]
    mean = math.fsum(counts) / len(counts)
    return math.fsum((x - mean) ** 2 for x in counts) / len(counts) / mean


def g_function(points, radius):
    r = _radius(radius)
    rows = nearest_neighbors(points)
    if rows[0]['distance'] is None:
        return None
    return sum(row['distance'] <= r for row in rows) / len(rows)


def f_function(points, queries, radius):
    pts, q = _points(points), _points(queries)
    r = _radius(radius)
    return sum(min(math.dist(p, x) for p in pts) <= r for x in q) / len(q)


def ripley_k(points, extent, radius):
    """Uncorrected finite-sample K estimate, with n*(n-1) denominator."""
    pts, box, r = _points(points), _extent(extent), _radius(radius)
    _within(pts, box)
    n = len(pts)
    if n < 2:
        return None
    count = sum(d <= r for _, _, d in _pairs(pts))
    area = (box[2] - box[0]) * (box[3] - box[1])
    result = area * (2 * count / (n * (n - 1)))
    if count and result == 0:
        raise ValueError('K estimate is not representable')
    return result


def ripley_l(points, extent, radius):
    value = ripley_k(points, extent, radius)
    return None if value is None else math.sqrt(value / math.pi)


def distance_histogram(points, bins):
    if not isinstance(bins, list) or len(bins) < 2 or len(bins) > 101:
        raise ValueError('expected 2 to 101 bin edges')
    edges = [_number(x, 'bin edge') for x in bins]
    if any(x < 0 for x in edges) or any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError('bin edges must be nonnegative and increasing')
    counts = [0] * (len(edges) - 1)
    under = over = 0
    for _, _, d in _pairs(_points(points)):
        if d < edges[0]:
            under += 1
        elif d > edges[-1]:
            over += 1
        else:
            for i in range(len(counts)):
                if d < edges[i + 1] or i == len(counts) - 1:
                    counts[i] += 1
                    break
    return {'edges': edges, 'counts': counts, 'underflow': under, 'overflow': over}


def _graph_values(snapshot, values, row_standardized):
    if type(row_standardized) is not bool:
        raise ValueError('row_standardized must be boolean')
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('payload'), dict):
        raise ValueError('invalid snapshot')
    raw = snapshot['payload']
    if type(raw.get('slots')) is not int or not 0 <= raw['slots'] <= _MAX_POINTS or not isinstance(raw.get('edges'), list) or len(raw['edges']) > _MAX_EDGES:
        raise ValueError('graph exceeds resource limits')
    graph = ns.inspect(snapshot)
    if graph['directed']:
        raise ValueError('undirected graph required')
    if not isinstance(values, list) or len(values) != graph['slots']:
        raise ValueError('one value per allocated slot required')
    removed = set(graph['removed'])
    active = [i for i in range(graph['slots']) if i not in removed]
    clean = {}
    for i in range(graph['slots']):
        if i in removed:
            if values[i] is not None:
                raise ValueError('removed slot value must be None')
        else:
            clean[i] = Decimal.from_float(_number(values[i], 'value'))
    adjacency = {i: [] for i in active}
    for a, b in graph['edges']:
        adjacency[a].append(b); adjacency[b].append(a)
    return active, clean, adjacency


def _output(value):
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and (result != 0 or value == 0) else None


def morans_i(snapshot, values, *, row_standardized=False):
    active, vals, adjacency = _graph_values(snapshot, values, row_standardized)
    if len(active) < 2:
        return None
    with localcontext() as ctx:
        ctx.prec = 450
        mean = sum(vals.values(), Decimal(0)) / len(active)
        centered = {i: vals[i] - mean for i in active}
        denominator = sum((centered[i] ** 2 for i in active), Decimal(0))
        numerator = weight_sum = Decimal(0)
        for i in active:
            weight = Decimal(1) / len(adjacency[i]) if row_standardized and adjacency[i] else Decimal(1)
            for j in adjacency[i]:
                weight_sum += weight
                numerator += weight * centered[i] * centered[j]
        return None if not denominator or not weight_sum else _output(Decimal(len(active)) * numerator / (weight_sum * denominator))


def gearys_c(snapshot, values, *, row_standardized=False):
    active, vals, adjacency = _graph_values(snapshot, values, row_standardized)
    if len(active) < 2:
        return None
    with localcontext() as ctx:
        ctx.prec = 450
        mean = sum(vals.values(), Decimal(0)) / len(active)
        denominator = sum(((vals[i] - mean) ** 2 for i in active), Decimal(0))
        numerator = weight_sum = Decimal(0)
        for i in active:
            weight = Decimal(1) / len(adjacency[i]) if row_standardized and adjacency[i] else Decimal(1)
            for j in adjacency[i]:
                weight_sum += weight
                numerator += weight * (vals[i] - vals[j]) ** 2
        return None if not denominator or not weight_sum else _output(Decimal(len(active) - 1) * numerator / (2 * weight_sum * denominator))
