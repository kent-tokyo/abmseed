import abmseed

graph = abmseed.Graph()
for i in range(5):
    assert graph.add_node() == i
for edge in [(0, 2), (2, 3), (0, 1), (1, 3)]:
    graph.add_edge(*edge)
assert graph.shortest_path(0, 3) == [0, 1, 3]
assert graph.shortest_path(0, 0) == [0]
assert graph.shortest_path(0, 4) is None
assert graph.remove_node(1)
assert not graph.remove_node(1)
assert graph.shortest_path(0, 3) == [0, 2, 3]
assert graph.add_node() == 5
try:
    graph.shortest_path(0, 1)
except ValueError:
    pass
else:
    raise AssertionError('removed endpoint was accepted')
