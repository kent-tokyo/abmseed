import copy
import csv
import io
import json
import unittest

from tools.experiment import network_snapshot as ns
from tools.experiment import temporal_network as t
from tools.experiment.digest import wrap


def snap(edges=(), *, directed=False, slots=4, removed=()):
    return ns.create(directed, slots, list(removed), [list(e) for e in edges])


def timeline():
    return t.create([{'tick': 0, 'snapshot': snap([(0, 1)])},
                     {'tick': 2, 'snapshot': snap([(1, 2)])},
                     {'tick': 5, 'snapshot': snap([(2, 3)])}])


class TemporalNetworkTests(unittest.TestCase):
    def setUp(self):
        self.timeline = timeline()

    def test_ordered_ticks_and_frames(self):
        self.assertEqual(t.ticks(self.timeline), [0, 2, 5])
        self.assertEqual(ns.inspect(t.frame(self.timeline, 2))['edges'], [[1, 2]])
        with self.assertRaises(ValueError): t.frame(self.timeline, 1)

    def test_window_inclusive(self):
        self.assertEqual(t.ticks(t.window(self.timeline, 1, 5)), [2, 5])
        with self.assertRaises(ValueError): t.window(self.timeline, 3, 4)
        with self.assertRaises(ValueError): t.window(self.timeline, 5, 2)

    def test_edge_additions_removals(self):
        changes = t.changes(self.timeline)
        self.assertEqual(changes[0]['edges_added'], [[1, 2]])
        self.assertEqual(changes[0]['edges_removed'], [[0, 1]])
        self.assertEqual(changes[0]['edge_turnover'], 2)
        self.assertEqual(changes[0]['edge_retention'], 0)
        self.assertEqual(changes[0]['edge_jaccard'], 0)

    def test_node_change_and_retention(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)])},
                       {'tick': 3, 'snapshot': snap([], removed=(0,))}])
        change = t.changes(tl)[0]
        self.assertEqual(change['nodes_removed'], [0])
        self.assertEqual(change['nodes_added'], [])
        self.assertEqual(change['nodes_retained'], 3)
        self.assertEqual(change['node_retention'], .75)
        self.assertEqual(change['node_jaccard'], .75)
        self.assertEqual(change['node_turnover'], 1)

    def test_empty_jaccard_and_retention(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([], slots=0)}, {'tick': 1, 'snapshot': snap([], slots=0)}])
        result = t.changes(tl)[0]
        self.assertEqual(result['node_jaccard'], 1)
        self.assertEqual(result['edge_jaccard'], 1)
        self.assertIsNone(result['node_retention'])
        self.assertIsNone(result['edge_retention'])

    def test_compare_nonadjacent_frames(self):
        self.assertEqual(t.compare(self.timeline, 0, 5)['edges_added'], [[2, 3]])
        with self.assertRaises(ValueError): t.compare(self.timeline, 5, 0)
        with self.assertRaises(ValueError): t.compare(self.timeline, 0, 4)

    def test_union_and_intersection(self):
        self.assertEqual(ns.inspect(t.union_snapshot(self.timeline))['edges'], [[0, 1], [1, 2], [2, 3]])
        self.assertEqual(ns.inspect(t.intersection_snapshot(self.timeline))['edges'], [])

    def test_aggregate_nodes_with_removal_and_growth(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)], slots=3)},
                       {'tick': 1, 'snapshot': snap([(1, 3)], slots=4, removed=(0,))}])
        self.assertEqual(ns.inspect(t.union_snapshot(tl))['removed'], [])
        self.assertEqual(ns.inspect(t.intersection_snapshot(tl))['removed'], [0, 3])

    def test_summaries_density_and_isolates(self):
        row = t.summaries(self.timeline)[0]
        self.assertEqual(row, {'tick': 0, 'nodes': 4, 'edges': 1, 'isolates': 2, 'density': 1 / 6})
        tl = t.create([{'tick': 0, 'snapshot': snap([], slots=1)}])
        self.assertIsNone(t.summaries(tl)[0]['density'])

    def test_node_degree_history_undirected(self):
        history = t.node_history(self.timeline, 1)
        self.assertEqual([r['out_degree'] for r in history], [1, 1, 0])
        self.assertEqual([r['in_degree'] for r in history], [1, 1, 0])

    def test_node_degree_history_directed(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1), (1, 2)], directed=True)}])
        row = t.node_history(tl, 1)[0]
        self.assertEqual((row['in_degree'], row['out_degree']), (1, 1))

    def test_absent_node_degree(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([], removed=(1,))}])
        row = t.node_history(tl, 1)[0]
        self.assertFalse(row['present'])
        self.assertIsNone(row['in_degree'])
        self.assertIsNone(row['out_degree'])

    def test_edge_history_canonical_undirected(self):
        self.assertEqual([x['present'] for x in t.edge_history(self.timeline, 1, 0)], [True, False, False])
        self.assertTrue(all(x['endpoints_present'] for x in t.edge_history(self.timeline, 1, 0)))

    def test_directed_edge_orientation(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)], directed=True)}])
        self.assertTrue(t.edge_history(tl, 0, 1)[0]['present'])
        self.assertFalse(t.edge_history(tl, 1, 0)[0]['present'])

    def test_edge_persistence(self):
        rows = t.edge_persistence(self.timeline)
        self.assertEqual(rows[0], {'source': 0, 'target': 1, 'frames_present': 1, 'frames_eligible': 3,
                                   'fraction_all_frames': 1 / 3, 'fraction_eligible_frames': 1 / 3,
                                   'first_tick': 0, 'last_tick': 0})

    def test_edge_persistence_with_absent_endpoints(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)])},
                       {'tick': 1, 'snapshot': snap([], removed=(0,))}])
        row = t.edge_persistence(tl)[0]
        self.assertEqual(row['fraction_eligible_frames'], 1)
        self.assertEqual(row['fraction_all_frames'], .5)

    def test_earliest_arrivals_and_foremost_path(self):
        self.assertEqual(t.earliest_arrivals(self.timeline, 0), [{'node': 0, 'tick': 0}, {'node': 1, 'tick': 0}, {'node': 2, 'tick': 2}, {'node': 3, 'tick': 5}])
        self.assertEqual(t.foremost_path(self.timeline, 0, 3), {'tick': 5, 'path': [
            {'tick': 0, 'source': 0, 'target': 1}, {'tick': 2, 'source': 1, 'target': 2}, {'tick': 5, 'source': 2, 'target': 3}]})

    def test_one_edge_per_tick(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1), (1, 2)])}])
        self.assertIsNone(t.foremost_path(tl, 0, 2))
        self.assertEqual(t.foremost_path(tl, 0, 0), {'tick': 0, 'path': []})

    def test_temporal_paths_are_directional_and_time_ordered(self):
        self.assertIsNone(t.foremost_path(self.timeline, 3, 0))
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)], directed=True)}])
        self.assertIsNone(t.foremost_path(tl, 1, 0))

    def test_waiting_cannot_cross_absence(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1)])},
                       {'tick': 1, 'snapshot': snap([], removed=(1,))},
                       {'tick': 2, 'snapshot': snap([(1, 2)])}])
        self.assertIsNone(t.foremost_path(tl, 0, 2))
        self.assertEqual(t.foremost_path(tl, 0, 1)['tick'], 0)

    def test_start_tick_and_absent_source(self):
        self.assertEqual(t.earliest_arrivals(self.timeline, 1, start=1)[0], {'node': 1, 'tick': 2})
        with self.assertRaises(ValueError): t.earliest_arrivals(self.timeline, 1, start=6)
        tl = t.create([{'tick': 0, 'snapshot': snap([], removed=(0,))}])
        with self.assertRaises(ValueError): t.earliest_arrivals(tl, 0)

    def test_deterministic_tie_break(self):
        tl = t.create([{'tick': 0, 'snapshot': snap([(0, 1), (0, 2)])},
                       {'tick': 1, 'snapshot': snap([(1, 3), (2, 3)])}])
        self.assertEqual(t.foremost_path(tl, 0, 3)['path'][-1]['source'], 1)

    def test_digest_tampering_and_detached_results(self):
        changed = copy.deepcopy(self.timeline)
        changed['payload']['frames'][0]['tick'] = 1
        with self.assertRaises(ValueError): t.inspect(changed)
        output = t.inspect(self.timeline)
        output['frames'].clear()
        self.assertEqual(t.ticks(self.timeline), [0, 2, 5])
        self.assertEqual(t.ticks(json.loads(json.dumps(self.timeline))), [0, 2, 5])

    def test_validation_and_resource_limits(self):
        with self.assertRaises(ValueError): t.create([])
        with self.assertRaises(ValueError): t.create([{'tick': 1, 'snapshot': snap()}, {'tick': 1, 'snapshot': snap()}])
        with self.assertRaises(ValueError): t.create([{'tick': True, 'snapshot': snap()}])
        with self.assertRaises(ValueError): t.create([{'tick': 0, 'snapshot': snap()}, {'tick': 1, 'snapshot': snap(directed=True)}])
        huge = snap(slots=10001)
        with self.assertRaises(ValueError): t.create([{'tick': 0, 'snapshot': huge}])
        frame = {'tick': 0, 'snapshot': snap()}
        with self.assertRaises(ValueError): t.create([frame] * 501)
        payload = t.inspect(self.timeline)
        payload['frames'][1]['tick'] = 0
        with self.assertRaises(ValueError): t.inspect(wrap(payload))

    def test_research_csv_exports(self):
        changes = list(csv.DictReader(io.StringIO(t.changes_csv(self.timeline))))
        persistence = list(csv.DictReader(io.StringIO(t.persistence_csv(self.timeline))))
        arrivals = list(csv.DictReader(io.StringIO(t.arrivals_csv(self.timeline, 0))))
        self.assertEqual(changes[0]['edge_turnover'], '2')
        self.assertEqual(persistence[0]['frames_eligible'], '3')
        self.assertEqual(arrivals[-1], {'node': '3', 'tick': '5'})

    def test_summary_csv(self):
        rows = list(csv.DictReader(io.StringIO(t.summaries_csv(self.timeline))))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['tick'], '0')
        self.assertEqual(rows[0]['edges'], '1')


if __name__ == '__main__': unittest.main()
