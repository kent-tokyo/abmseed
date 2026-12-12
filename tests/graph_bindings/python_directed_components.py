import abmseed

graph = abmseed.DirectedGraph()
assert graph.weakly_connected_components() == []
for _ in range(7): graph.add_node()
for edge in [(3, 0), (3, 2), (2, 0), (6, 4)]: graph.add_edge(*edge)
graph.remove_node(1)
assert graph.weakly_connected_components() == [[0, 2, 3], [4, 6], [5]]
graph.remove_node(3)
assert graph.weakly_connected_components() == [[0, 2], [4, 6], [5]]
graph.remove_edge(2, 0)
assert graph.weakly_connected_components() == [[0], [2], [4, 6], [5]]
