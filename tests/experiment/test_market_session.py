import copy
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

import abmseed
from tools.experiment import market_session as s
from tools.experiment.digest import wrap


class MarketSessions(unittest.TestCase):
    def test_native_replay_with_dynamic_actions(self):
        for seed in range(5):
            native = abmseed.Market(5, 2, seed)
            record = s.create(5, 2, seed)
            for _ in range(7):
                expected = native.next_event()
                record = s.next_event(record)
                actual = s.events(record)[-1]
                self.assertEqual(actual['time'], expected['time'])
                self.assertEqual(actual['buyer'], expected['event'].get('Buy'))
            now = int(native.run_events(0)['time'])
            native.restock(now + 1, 4)
            record = s.restock(record, now + 1, 4)
            self.assertEqual(native.leave(2), True)
            record = s.leave(record, 2)
            for _ in range(15):
                expected = native.next_event()
                record = s.next_event(record)
                actual = s.events(record)[-1]
                self.assertEqual(actual['time'], expected['time'])
                self.assertEqual(actual['buyer'], expected['event'].get('Buy'))
                self.assertEqual(actual['quantity'], expected['event'].get('Restock'))
            self.assertEqual(s.inspect(record)['final'], {k: str(v) for k, v in native.run_events(0).items()})
            final = s.inspect(record)['final']
            self.assertEqual(int(final['stock']) + int(final['sold']), 2 + int(final['supplied']))

    def test_restock_priority_and_filtering(self):
        probe = abmseed.Market(1, 0, 4)
        time = probe.next_event()['time']
        x = s.advance(s.restock(s.create(1, 0, 4), time, 2), 2)
        rows = s.events(x)
        self.assertEqual([r['type'] for r in rows], ['restock', 'buy'])
        self.assertEqual(len(s.select(x, event_type='restock')), 1)
        self.assertEqual(len(s.select(x, outcome='sold', buyer=0)), 1)
        self.assertEqual(s.summary(x)['fulfillment_rate'], 1)
        self.assertEqual(s.series(x, 'stock')[-1]['value'], '1')
        self.assertEqual(s.series(x, 'supplied')[-1]['value'], '2')
        self.assertEqual(s.series(x, 'sold')[-1]['value'], '1')
        self.assertEqual(s.series(x, 'missed')[-1]['value'], '0')
        self.assertEqual(s.gaps(x)[1]['gap'], '0')
        self.assertEqual(len(list(csv.DictReader(io.StringIO(s.events_csv(x))))), 2)

    def test_branches_empty_and_departures(self):
        root = s.advance(s.create(2, 0, 9), 2)
        original = copy.deepcopy(root)
        left = s.advance(root, 5)
        right = s.advance(s.restock(root, s.inspect(root)['final']['time'], 5), 5)
        self.assertEqual(root, original)
        comparison = s.compare(left, right)
        self.assertEqual(comparison['common_actions'], 1)
        self.assertGreater(int(comparison['right_minus_left']['sold']), 0)
        zero = s.advance(s.create(0, 0, 0), 3)
        self.assertEqual(s.actions(zero)[-1]['stop_reason'], 'exhausted')
        self.assertIsNone(s.summary(zero)['fulfillment_rate'])
        self.assertEqual(s.actions(s.advance(zero, 0))[-1]['stop_reason'], 'limit')
        a = s.leave(s.create(1, 0, 0), 0)
        self.assertTrue(s.actions(a)[-1]['cancelled'])
        self.assertFalse(s.actions(s.leave(a, 0))[-1]['cancelled'])
        with self.assertRaises(ValueError):
            s.compare(left, s.create(1, 0, 0))

    def test_tampering_and_invalid_inputs(self):
        x = s.advance(s.create(2, 1, 10), 4)
        broken = copy.deepcopy(x)
        broken['payload']['final']['stock'] = '999'
        with self.assertRaises(ValueError):
            s.inspect(broken)
        broken = copy.deepcopy(x['payload'])
        broken['actions'][0]['events'][0]['outcome'] = 'changed'
        with self.assertRaises(ValueError):
            s.inspect(wrap(broken))
        for seed in (True, -1, '01', 2**64):
            with self.assertRaises(ValueError):
                s.create(1, 0, seed)
        with self.assertRaises(ValueError):
            s.advance(x, True)
        with self.assertRaises((ValueError, OverflowError)):
            s.restock(x, 0, 1)
        self.assertEqual(len(s.events(x)), 4)

    def test_large_time_and_files(self):
        x = s.advance(s.restock(s.create(0, 0, 0), str(2**64 - 1), 2), 1)
        self.assertEqual(s.events(x)[0]['time'], str(2**64 - 1))
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'session.json')
            s.save(path, x)
            self.assertEqual(s.load(path), x)
            with self.assertRaises(FileExistsError):
                s.save(path, x)
            self.assertEqual(s.load(path), x)
            with self.assertRaises(ValueError):
                s.resume_file(path, -1)
            self.assertEqual(s.load(path), x)
            updated = s.resume_file(path, 1)
            self.assertEqual(s.load(path), updated)
            self.assertEqual(s.actions(updated)[-1]['stop_reason'], 'exhausted')
            self.assertEqual(os.listdir(directory), ['session.json'])

    def test_command_line_operations(self):
        def call(command, value):
            result = subprocess.run([sys.executable, '-m', 'tools.experiment.market_session', command],
                                    input=json.dumps(value), text=True, capture_output=True, check=True)
            return result.stdout if command == 'events-csv' else json.loads(result.stdout)
        x = call('create', {'buyers': 2, 'initial_stock': 0, 'seed': 3})
        x = call('restock', {'record': x, 'time': 0, 'quantity': 3})
        x = call('next', x)
        x = call('leave', {'record': x, 'buyer': 1})
        x = call('advance', {'record': x, 'limit': 3})
        for command in ('inspect', 'actions', 'events', 'buys', 'restocks', 'sold', 'missed',
                        'timeline', 'stock', 'supply', 'sales', 'missed-series', 'gaps', 'summary', 'events-csv'):
            self.assertIsNotNone(call(command, x), command)
        self.assertEqual(call('compare', {'left': x, 'right': x})['common_actions'], 4)
        self.assertIsInstance(call('buyer', {'record': x, 'buyer': 0}), list)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'x.json')
            call('save', {'path': path, 'record': x})
            self.assertEqual(call('load', {'path': path}), x)
            resumed = call('resume-file', {'path': path, 'limit': 0})
            self.assertEqual(call('load', {'path': path}), resumed)


if __name__ == '__main__':
    unittest.main()
