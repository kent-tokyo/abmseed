import abmseed

graph = abmseed.DirectedGraph()
for _ in range(5): graph.add_node()
for edge in [(0, 2), (2, 3), (0, 1), (1, 3)]: graph.add_edge(*edge)
assert graph.shortest_path(0, 3) == [0, 1, 3]
assert graph.shortest_path(3, 0) is None
assert graph.shortest_path(0, 0) == [0]
assert graph.remove_node(1)
assert graph.shortest_path(0, 3) == [0, 2, 3]
try: graph.shortest_path(1, 3)
except ValueError: pass
else: raise AssertionError('removed endpoint was accepted')
