import copy
import hashlib
import json
import unittest

import abmseed
from abmseed.agents import AgentRegistry, compare_agents, first_divergence


def rehash(envelope):
    value = copy.deepcopy(envelope)
    data = json.dumps(value['payload'], sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    value['digest'] = hashlib.sha256(data).hexdigest()
    return value


class PythonAgentsTests(unittest.TestCase):
    def setUp(self):
        self.registry = AgentRegistry(seed=42)
        self.ids = self.registry.add_many([
            {'kind': 'Buyer', 'attributes': {'wealth': 10, 'traits': {'risk': .1}}},
            {'kind': 'Seller', 'attributes': {'wealth': 20}},
        ])

    def test_01_seed(self): self.assertEqual(self.registry.seed(), 42)
    def test_02_tick(self): self.assertEqual(self.registry.tick(), 0)
    def test_03_advance_tick(self): self.assertEqual(self.registry.advance_tick(3), 3)
    def test_04_add(self): self.assertEqual(self.registry.add('Buyer', {'wealth': 5}), 2)
    def test_05_add_many(self): self.assertEqual(self.ids, [0, 1])
    def test_06_remove(self):
        self.registry.remove(0)
        self.assertFalse(self.registry.exists(0))
        self.assertEqual(self.registry.add('Buyer', {}), 2)
    def test_07_remove_many(self):
        self.registry.remove_many([0, '1'])
        self.assertEqual(self.registry.count(), 0)
    def test_08_replace(self):
        self.registry.replace(0, {'wealth': 7})
        self.assertEqual(self.registry.get(0)['attributes'], {'wealth': 7})
    def test_09_patch(self):
        self.registry.patch(0, {'wealth': 11})
        self.assertEqual(self.registry.get(0)['attributes']['traits'], {'risk': .1})
        self.assertEqual(self.registry.get(0)['attributes']['wealth'], 11)
    def test_10_patch_many(self):
        self.registry.patch_many([{'id': 0, 'attributes': {'wealth': 1}}, {'id': 1, 'attributes': {'wealth': 2}}])
        self.assertEqual([r['attributes']['wealth'] for r in self.registry.records()], [1, 2])
    def test_11_unset(self):
        self.registry.unset(0, ['traits'])
        self.assertNotIn('traits', self.registry.get(0)['attributes'])
    def test_12_reclassify(self):
        self.registry.reclassify(0, 'Seller')
        self.assertEqual(self.registry.get(0)['kind'], 'Seller')
    def test_13_get_is_detached(self):
        value = self.registry.get(0); value['attributes']['traits']['risk'] = .9
        self.assertEqual(self.registry.get(0)['attributes']['traits']['risk'], .1)
    def test_14_exists(self):
        self.assertTrue(self.registry.exists('0'))
        self.assertFalse(self.registry.exists(100))
    def test_15_ids(self): self.assertEqual(self.registry.ids(), [0, 1])
    def test_16_records(self): self.assertEqual([r['id'] for r in self.registry.records()], [0, 1])
    def test_17_count(self): self.assertEqual(self.registry.count(), 2)
    def test_18_count_by_kind(self): self.assertEqual(self.registry.count_by_kind(), {'Buyer': 1, 'Seller': 1})
    def test_19_by_kind(self): self.assertEqual([r['id'] for r in self.registry.by_kind('Buyer')], [0])
    def test_20_filter_equal_is_type_sensitive(self):
        self.registry.add('Buyer', {'flag': True})
        self.registry.add('Buyer', {'flag': 1})
        self.assertEqual([r['id'] for r in self.registry.filter_equal('flag', True)], [2])
        self.assertEqual([r['id'] for r in self.registry.filter_equal('flag', 1)], [3])
    def test_21_record_decision(self):
        outcome = {'choice': 'buy', 'amount': 3}
        self.registry.record_decision(0, 'purchase', outcome)
        outcome['amount'] = 9
        self.assertEqual(self.registry.decisions(0)[0]['detail']['outcome']['amount'], 3)
    def test_22_events(self):
        self.assertEqual([e['action'] for e in self.registry.events()], ['birth', 'birth'])
        events = self.registry.events(); events[0]['detail']['hash'] = 'bad'
        self.assertNotEqual(self.registry.events()[0]['detail']['hash'], 'bad')
    def test_23_decisions_include_retired_agents(self):
        self.registry.record_decision(0, 'choice', 1)
        self.registry.remove(0)
        self.assertEqual(len(self.registry.decisions('0')), 1)
    def test_24_random_values_match_native_batch(self):
        self.registry.advance_tick(3)
        expected = abmseed.random_draws(42, 3, [0, 1], 9)
        self.assertEqual(self.registry.random_values(9), [{'id': 0, 'value': expected[0]}, {'id': 1, 'value': expected[1]}])
    def test_25_random_samples_match_native_batch(self):
        expected = abmseed.random_samples(42, 0, [0, 1], 3, 10)
        self.assertEqual(self.registry.random_samples(10, 3), [{'id': 0, 'value': expected[0]}, {'id': 1, 'value': expected[1]}])
    def test_26_random_order(self):
        draws = self.registry.random_values(7)
        expected = [r['id'] for r in sorted(draws, key=lambda r: (r['value'], r['id']))]
        self.assertEqual(self.registry.random_order(7), expected)
        self.assertEqual(self.registry.random_order(7), self.registry.random_order(7))
    def test_27_snapshot(self):
        envelope = self.registry.snapshot()
        self.assertEqual(envelope['payload']['agents'][0]['id'], '0')
        self.assertEqual(envelope['payload']['seed'], '42')
    def test_28_from_snapshot(self):
        self.registry.patch(0, {'wealth': 2})
        self.registry.reclassify(0, 'Seller')
        self.registry.record_decision(0, 'buy', {'amount': 1})
        self.registry.remove(1)
        self.registry.advance_tick()
        restored = AgentRegistry.from_snapshot(self.registry.snapshot())
        self.assertEqual(restored.snapshot(), self.registry.snapshot())
        self.assertEqual(restored.add('Buyer', {}), 2)
    def test_29_to_json(self): self.assertEqual(json.loads(self.registry.to_json()), self.registry.snapshot())
    def test_30_from_json(self): self.assertEqual(AgentRegistry.from_json(self.registry.to_json()).snapshot(), self.registry.snapshot())
    def test_31_fork(self):
        branch = self.registry.fork(seed=99)
        self.assertEqual(branch.seed(), 99)
        self.assertEqual(branch.records(), self.registry.records())
        branch.patch(0, {'wealth': 99})
        self.assertEqual(self.registry.get(0)['attributes']['wealth'], 10)
    def test_32_first_divergence(self):
        left, right = self.registry.fork(), self.registry.fork()
        self.assertIsNone(first_divergence(left, right))
        left.record_decision(0, 'choice', 'A')
        right.record_decision(0, 'choice', 'B')
        result = first_divergence(left, right)
        self.assertEqual(result['index'], 2)
        self.assertEqual(result['left']['id'], '0')
    def test_33_compare_agents(self):
        branch = self.registry.fork()
        branch.patch(0, {'wealth': 2}); branch.remove(1); branch.add('Buyer', {})
        self.assertEqual(compare_agents(self.registry, branch), {'removed': [1], 'added': [2], 'changed': [0]})

    def test_atomic_add_and_patch_and_remove_batches(self):
        before = self.registry.snapshot()
        with self.assertRaises(ValueError): self.registry.add_many([{'kind': 'Buyer', 'attributes': {}}, {'kind': 'bad name', 'attributes': {}}])
        self.assertEqual(self.registry.snapshot(), before)
        with self.assertRaises(ValueError): self.registry.patch_many([{'id': 0, 'attributes': {'wealth': 3}}, {'id': 99, 'attributes': {}}])
        self.assertEqual(self.registry.snapshot(), before)
        with self.assertRaises(ValueError): self.registry.remove_many([0, 99])
        self.assertEqual(self.registry.snapshot(), before)
        with self.assertRaises(ValueError): self.registry.patch_many([{'id': 0, 'attributes': {}}, {'id': '0', 'attributes': {}}])
        self.assertEqual(self.registry.snapshot(), before)

    def test_snapshot_integrity_and_lifecycle_checks(self):
        snapshot = self.registry.snapshot()
        invalid = copy.deepcopy(snapshot); invalid['payload']['agents'][0]['attributes']['wealth'] = 99
        with self.assertRaises(ValueError): AgentRegistry.from_snapshot(invalid)
        with self.assertRaises(ValueError): AgentRegistry.from_snapshot(rehash(invalid))
        invalid = copy.deepcopy(snapshot); invalid['payload']['events'][0]['id'] = '1'
        with self.assertRaises(ValueError): AgentRegistry.from_snapshot(rehash(invalid))
        invalid = copy.deepcopy(snapshot); invalid['payload']['events'][0]['tick'] = '1'
        with self.assertRaises(ValueError): AgentRegistry.from_snapshot(rehash(invalid))

    def test_invalid_json_and_structural_limits(self):
        cyclic = []; cyclic.append(cyclic)
        calls = [lambda: AgentRegistry(-1), lambda: AgentRegistry(True), lambda: AgentRegistry('01'),
                 lambda: self.registry.add('not valid', {}), lambda: self.registry.add('Buyer', {'x': float('nan')}),
                 lambda: self.registry.add('Buyer', {'x': 2**63}), lambda: self.registry.add('Buyer', {'x': cyclic}),
                 lambda: self.registry.add('Buyer', {'x': 'a' * 513}), lambda: self.registry.add('Buyer', {str(i): 'a' * 512 for i in range(9)}),
                 lambda: self.registry.remove_many([0, '0']), lambda: self.registry.unset(0, ['missing']),
                 lambda: self.registry.advance_tick(0), lambda: self.registry.random_samples(0),
                 lambda: self.registry.random_order(-1), lambda: self.registry.record_decision(0, 'bad label', None),
                 lambda: AgentRegistry.from_json('{"a":1,"a":2}'), lambda: AgentRegistry.from_json('{"value":NaN}')]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_native_random_with_u64_boundary(self):
        registry = AgentRegistry(2**64 - 1)
        registry.add('Agent', {})
        registry.advance_tick(2**64 - 1)
        self.assertEqual(registry.random_values(2**32 - 1)[0]['value'], abmseed.random_draw(2**64 - 1, 2**64 - 1, 0, 2**32 - 1))
        with self.assertRaises(ValueError): registry.advance_tick()
        self.assertEqual(AgentRegistry.from_json(registry.to_json()).tick(), 2**64 - 1)

    def test_empty_registry_roundtrip_and_random_batches(self):
        empty = AgentRegistry(7)
        self.assertEqual(empty.random_values(), [])
        self.assertEqual(empty.random_samples(3), [])
        self.assertEqual(empty.random_order(), [])
        self.assertEqual(AgentRegistry.from_json(empty.to_json()).snapshot(), empty.snapshot())

    def test_per_agent_draws_do_not_change_when_other_agents_are_added(self):
        before = self.registry.random_values(4)
        self.registry.add('Buyer', {'wealth': 5})
        after = self.registry.random_values(4)
        self.assertEqual(before, after[:2])

    def test_event_budget_is_checked_before_mutation(self):
        registry = AgentRegistry()
        registry.add('A', {})
        for _ in range(4999): registry.record_decision(0, 'choice', 1)
        before = registry.snapshot()
        with self.assertRaises(ValueError): registry.patch(0, {'x': 1})
        self.assertEqual(registry.snapshot(), before)


if __name__ == '__main__': unittest.main()
