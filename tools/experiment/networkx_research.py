"""Optional NetworkX algorithms for validated abmseed network snapshots.

Results are ordered by original node ID. Input snapshots are never modified.
NetworkX is imported lazily; PageRank and HITS also need SciPy.
"""
import math
from . import network_snapshot as snapshots

MAX_NODES = 500
MAX_EDGES = 5000
MAX_EXPENSIVE_NODES = 100
MAX_CLIQUE_NODES = 30
MAX_CLIQUES = 10_000


def _nx():
    try:
        import networkx as nx
    except ImportError as exc:
        raise ImportError('Install networkx to use this research adapter') from exc
    return nx


def _graph(snapshot, *, directed=None, expensive=False):
    value = snapshots.inspect(snapshot)
    if directed is not None and value['directed'] != directed:
        raise ValueError('snapshot has the wrong graph direction')
    count = value['slots'] - len(value['removed'])
    if count == 0 or count > (MAX_EXPENSIVE_NODES if expensive else MAX_NODES) or len(value['edges']) > MAX_EDGES:
        raise ValueError('graph exceeds limits or has no live nodes')
    removed = set(value['removed'])
    live = [i for i in range(value['slots']) if i not in removed]
    nx = _nx()
    graph = nx.DiGraph() if value['directed'] else nx.Graph()
    graph.add_nodes_from(live)
    graph.add_edges_from(value['edges'])
    return nx, graph, value


def _scores(values):
    result = []
    for node in sorted(values):
        number = float(values[node])
        if not math.isfinite(number): raise ValueError('centrality is not finite')
        result.append({'node': int(node), 'value': number})
    return result


def _components(groups):
    return sorted([sorted(map(int, group)) for group in groups], key=lambda group: (group[0], len(group), group))


def _seed(seed):
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError('seed must be an unsigned 32-bit integer')
    return seed


def _has_edges(graph):
    if not graph.number_of_edges(): raise ValueError('algorithm requires at least one edge')


def pagerank(snapshot):
    nx, graph, _ = _graph(snapshot)
    return _scores(nx.pagerank(graph, alpha=.85, max_iter=1000, tol=1e-10))


def hits(snapshot):
    nx, graph, _ = _graph(snapshot)
    _has_edges(graph)
    starts = {node: 1.0/len(graph) for node in graph}
    hubs, authorities = nx.hits(graph, nstart=starts, max_iter=1000, tol=1e-10, normalized=True)
    return {'hubs': _scores(hubs), 'authorities': _scores(authorities)}


def eigenvector_centrality(snapshot):
    nx, graph, _ = _graph(snapshot)
    return _scores(nx.eigenvector_centrality(graph, max_iter=1000, tol=1e-10))


def katz_centrality(snapshot):
    """Katz centrality with alpha chosen from graph size for convergence."""
    nx, graph, _ = _graph(snapshot)
    return _scores(nx.katz_centrality(graph, alpha=0.5/max(1, len(graph)), beta=1.0, max_iter=1000, tol=1e-10))


def load_centrality(snapshot):
    nx, graph, _ = _graph(snapshot, expensive=True)
    return _scores(nx.load_centrality(graph, normalized=True))


def voterank(snapshot, count):
    nx, graph, _ = _graph(snapshot)
    if type(count) is not int or not 1 <= count <= len(graph): raise ValueError('invalid seed count')
    return [int(node) for node in nx.voterank(graph, number_of_nodes=count)]


def local_reaching(snapshot, node):
    nx, graph, _ = _graph(snapshot, directed=True)
    if type(node) is not int or node not in graph: raise ValueError('node is not live')
    if len(graph) < 2: raise ValueError('at least two live nodes required')
    return float(nx.local_reaching_centrality(graph, node))


def global_reaching(snapshot):
    nx, graph, _ = _graph(snapshot, directed=True, expensive=True)
    if len(graph) < 2: raise ValueError('at least two live nodes required')
    return float(nx.global_reaching_centrality(graph))


def k_truss(snapshot, k):
    nx, graph, value = _graph(snapshot, directed=False)
    if type(k) is not int or not 2 <= k <= len(graph)+1: raise ValueError('invalid truss threshold')
    result = nx.k_truss(graph, k)
    edges = [list(sorted(edge)) for edge in sorted(result.edges())]
    return snapshots.create(False, value['slots'], value['removed'], edges)


def maximal_cliques(snapshot):
    nx, graph, _ = _graph(snapshot, directed=False)
    if len(graph) > MAX_CLIQUE_NODES: raise ValueError('clique node limit exceeded')
    groups = []
    for clique in nx.find_cliques(graph):
        groups.append(clique)
        if len(groups) > MAX_CLIQUES: raise ValueError('clique output limit exceeded')
    return _components(groups)


def clique_memberships(snapshot):
    groups = maximal_cliques(snapshot)
    nx, graph, _ = _graph(snapshot, directed=False)
    counts = {node: 0 for node in graph}
    for group in groups:
        for node in group: counts[node] += 1
    return [{'node': int(node), 'count': counts[node]} for node in sorted(counts)]


def greedy_communities(snapshot):
    nx, graph, _ = _graph(snapshot, directed=False)
    _has_edges(graph)
    return _components(nx.community.greedy_modularity_communities(graph))


def label_propagation(snapshot, seed):
    nx, graph, _ = _graph(snapshot, directed=False)
    return _components(nx.community.asyn_lpa_communities(graph, seed=_seed(seed)))


def louvain(snapshot, seed):
    nx, graph, _ = _graph(snapshot, directed=False)
    _has_edges(graph)
    return _components(nx.community.louvain_communities(graph, seed=_seed(seed)))


def _connected(snapshot):
    nx, graph, value = _graph(snapshot, directed=False, expensive=True)
    if len(graph) < 2 or not nx.is_connected(graph):
        raise ValueError('at least two connected live nodes required')
    return nx, graph, value


def edge_connectivity(snapshot):
    nx, graph, _ = _connected(snapshot)
    return int(nx.edge_connectivity(graph))


def node_connectivity(snapshot):
    nx, graph, _ = _connected(snapshot)
    return int(nx.node_connectivity(graph))


def minimum_edge_cut(snapshot):
    nx, graph, _ = _connected(snapshot)
    return [list(pair) for pair in sorted(tuple(sorted(edge)) for edge in nx.minimum_edge_cut(graph))]


def minimum_node_cut(snapshot):
    nx, graph, _ = _connected(snapshot)
    return sorted(map(int, nx.minimum_node_cut(graph)))


def dominating_set(snapshot):
    """Return a greedy dominating set; minimality is not guaranteed."""
    nx, graph, _ = _graph(snapshot, directed=False)
    return sorted(map(int, nx.algorithms.approximation.min_weighted_dominating_set(graph)))


def biconnected_components(snapshot):
    nx, graph, _ = _graph(snapshot, directed=False)
    return _components(nx.biconnected_components(graph))
