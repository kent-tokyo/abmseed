import json
from pathlib import Path
import abmseed

for case in json.loads(Path('tests/graph_bindings/cases.json').read_text()):
    graph = abmseed.DirectedGraph() if case['directed'] else abmseed.Graph()
    for _ in range(case['nodes']): graph.add_node()
    for edge in case['edges']: graph.add_edge(*edge)
    for node in case['remove']: assert graph.remove_node(node)
    for start, end, path in case['paths']:
        assert graph.shortest_path(start, end) == path
    components = graph.weakly_connected_components() if case['directed'] else graph.connected_components()
    assert components == case['components']
print('Python graph vectors passed')
