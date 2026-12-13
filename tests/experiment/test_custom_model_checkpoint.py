import copy
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tools.experiment import custom_model_checkpoint as c
from tools.experiment.digest import wrap


class Model:
    def __init__(self, parameters, seed):
        self.gain = parameters['gain']
        self.state = {'value': 0, 'rng': seed}
        parameters['gain'] = -1
    def step(self):
        self.state['rng'] = (self.state['rng'] * 1103515245 + 12345) % (2**31)
        self.state['value'] += self.gain + self.state['rng'] % 2
    def metrics(self):
        return {'value': self.state['value'], 'nullable': None if self.state['value'] == 0 else self.state['value']}
    def dump_state(self):
        return copy.deepcopy(self.state)
    def load_state(self, state):
        self.state = copy.deepcopy(state)


def spec():
    return {'model':'model', 'revision':'v1', 'seed':17, 'parameters':{'gain':1}}


class CustomCheckpoint(unittest.TestCase):
    def test_resume_replay_and_detachment(self):
        start = c.create(Model, spec())
        first = c.advance(Model, start, 3)
        resumed = c.advance(Model, first, 4)
        direct = c.advance(Model, start, 7)
        self.assertEqual(resumed, direct)
        self.assertTrue(c.replay(Model, resumed))
        self.assertEqual(c.ticks(start), ['0'])
        self.assertEqual(c.ticks(resumed), [str(i) for i in range(8)])
        self.assertEqual(c.summary(resumed)['frames'], 8)
        self.assertEqual(c.metric_names(resumed), ['nullable','value'])
        self.assertEqual(c.frame_at(resumed, 3), c.current(first))
        self.assertEqual(len(c.states(resumed)), 8)
        self.assertEqual(len(c.series(resumed, 'value')), 8)
        self.assertEqual(len(c.changes(resumed, 'value')), 7)
        self.assertEqual(c.first_change(resumed, 'value')['tick'], '1')
        self.assertEqual(c.last_change(resumed, 'value')['tick'], '7')
        copy_frame = c.current(resumed); copy_frame['state']['value'] = 999
        self.assertNotEqual(c.current(resumed)['state']['value'], 999)
        self.assertEqual(c.inspect(start)['specification']['parameters'], {'gain':1})

    def test_fork_and_parameter_branch(self):
        original = c.advance(Model, c.create(Model, spec()), 6)
        fork = c.fork(original, 3)
        self.assertEqual(c.ticks(fork), ['3'])
        self.assertEqual(c.summary(fork)['parent'], {'digest': original['digest'], 'tick': '3'})
        continuation = c.advance(Model, fork, 3)
        self.assertTrue(c.replay(Model, continuation))
        self.assertIsNone(c.first_difference(original, continuation))
        self.assertTrue(c.compare(original, continuation)['state_equal'])
        branch = c.branch(Model, original, 3, {'gain':10})
        modified = c.advance(Model, branch, 3)
        self.assertTrue(c.replay(Model, modified))
        self.assertEqual(c.first_difference(original, modified)['tick'], '4')
        self.assertGreater(c.compare(original, modified)['metrics']['value']['difference'], 0)
        self.assertEqual(c.current(original)['tick'], '6')
        with self.assertRaises(ValueError): c.fork(original, 7)
        with self.assertRaises(ValueError): c.compare(original, fork)

    def test_bad_state_and_tampering(self):
        record = c.advance(Model, c.create(Model, spec()), 4)
        bad = copy.deepcopy(record)
        bad['payload']['frames'][1]['state']['value'] = 999
        with self.assertRaisesRegex(ValueError, 'digest'): c.inspect(bad)
        value = copy.deepcopy(record['payload'])
        value['frames'][1]['state']['value'] = 999
        forged = wrap(value)
        c.inspect(forged)  # integrity is not proof of correct execution
        with self.assertRaisesRegex(ValueError, 'replay'): c.replay(Model, forged)
        value = copy.deepcopy(record['payload']); value['frames'][1]['tick'] = '2'
        with self.assertRaises(ValueError): c.inspect(wrap(value))
        value = copy.deepcopy(record['payload']); value['python_version'] = '0.0'
        with self.assertRaisesRegex(ValueError, 'runtime'): c.advance(Model, wrap(value), 1)
        class Broken(Model):
            def load_state(self, state): self.state = {'value': 0, 'rng': 0}
        with self.assertRaisesRegex(ValueError, 'restoration'): c.advance(Broken, record, 1)
        for steps in (-1, True, 10001):
            with self.assertRaises(ValueError): c.advance(Model, record, steps)
        with self.assertRaises(ValueError): c.series(record, 'missing')

    def test_atomic_files(self):
        original = c.advance(Model, c.create(Model, spec()), 3)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'model.json')
            c.save(path, original)
            self.assertEqual(c.load(path), original)
            with self.assertRaises(FileExistsError): c.save(path, original)
            with self.assertRaises(ValueError): c.resume_file(Model, path, -1)
            self.assertEqual(c.load(path), original)
            resumed = c.resume_file(Model, path, 2)
            self.assertEqual(c.load(path), resumed)
            self.assertEqual(c.current(resumed)['tick'], '5')
            self.assertEqual(os.listdir(directory), ['model.json'])

    def test_cli_and_exports(self):
        record = c.advance(Model, c.create(Model, spec()), 3)
        output = io.StringIO(); c.write_csv(record, output)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output.getvalue())))), 8)
        output = io.StringIO(); c.write_jsonl(record, output)
        self.assertEqual(len([json.loads(line) for line in output.getvalue().splitlines()]), 4)
        args = {'frame_at': {'tick':1}, 'series': {'metric':'value'}, 'changes': {'metric':'value'},
                'first_change': {'metric':'value'}, 'last_change': {'metric':'value'}, 'fork': {'tick':1},
                'compare': {'left':record,'right':record}, 'first_difference': {'left':record,'right':record}}
        for name in c._NAMES:
            request = args.get(name, {}) if name in ('compare','first_difference') else {'record':record, **args.get(name,{})}
            with self.subTest(name=name):
                p = subprocess.run([sys.executable,'-m','tools.experiment.custom_model_checkpoint',name.replace('_','-')],
                                   input=json.dumps(request),text=True,capture_output=True,check=True)
                json.loads(p.stdout)
        for command in ('csv','jsonl'):
            subprocess.run([sys.executable,'-m','tools.experiment.custom_model_checkpoint',command],
                           input=json.dumps({'record':record}),text=True,capture_output=True,check=True)


if __name__ == '__main__':
    unittest.main()
