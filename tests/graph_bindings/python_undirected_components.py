import abmseed

graph = abmseed.Graph()
assert graph.connected_components() == []
for _ in range(7):
    graph.add_node()
for edge in [(0, 3), (3, 2), (2, 0), (4, 6)]:
    graph.add_edge(*edge)
assert graph.remove_node(1)
assert graph.connected_components() == [[0, 2, 3], [4, 6], [5]]
graph.remove_node(3)
assert graph.connected_components() == [[0, 2], [4, 6], [5]]
graph.remove_edge(0, 2)
assert graph.connected_components() == [[0], [2], [4, 6], [5]]
