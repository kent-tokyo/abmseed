"""Regression tests for checkpoint identity and JSON artifact fidelity."""
import copy
import io
import tempfile
import unittest
from pathlib import Path
from tools.experiment import checkpoint_divergence, checkpoint_fork, checkpoint_storage, checkpoint_summary, digest
from tools.experiment.schelling_checkpoint import create, restore


def altered(field,value):
    state=create(16,16,80,30,75)
    state['payload']['checkpoint'][field]=value
    return digest.wrap(state['payload'])


class CheckpointValidation(unittest.TestCase):
    def test_01_seed_leading_zero(self):
        with self.assertRaises(ValueError): restore(altered('seed','075'))
    def test_02_seed_plus_prefix(self):
        with self.assertRaises(ValueError): restore(altered('seed','+75'))
    def test_03_tick_leading_zero(self):
        with self.assertRaises(ValueError): restore(altered('tick','00'))
    def test_04_tick_plus_prefix(self):
        with self.assertRaises(ValueError): restore(altered('tick','+0'))
    def test_05_unknown_checkpoint_field(self):
        state=create(8,8,80,30,1);state['payload']['checkpoint']['unexpected']='ignored'
        with self.assertRaises(ValueError): restore(digest.wrap(state['payload']))


class DigestValidation(unittest.TestCase):
    def test_06_integer_key(self):
        with self.assertRaises(ValueError): digest.wrap({1:'value'})
    def test_07_boolean_key(self):
        with self.assertRaises(ValueError): digest.wrap({True:'value'})
    def test_08_none_key(self):
        with self.assertRaises(ValueError): digest.wrap({None:'value'})
    def test_09_nested_nonstring_key(self):
        with self.assertRaises(ValueError): digest.wrap({'items':[{2:'value'}]})
    def test_10_tuple_value(self):
        with self.assertRaises(ValueError): digest.wrap({'items':(1,2)})
    def test_11_nested_tuple(self):
        with self.assertRaises(ValueError): digest.wrap({'items':[[('a',)]]})
    def test_12_root_positive_float_overflow(self):
        with self.assertRaises(ValueError): digest.load_json(io.StringIO('1e400'))
    def test_13_root_negative_float_overflow(self):
        with self.assertRaises(ValueError): digest.load_json(io.StringIO('-1e400'))
    def test_14_nested_positive_float_overflow(self):
        with self.assertRaises(ValueError): digest.load_json(io.StringIO('{"x":[1e400]}'))
    def test_15_nested_negative_float_overflow(self):
        with self.assertRaises(ValueError): digest.load_json(io.StringIO('{"x":[-1e400]}'))
    def test_16_wrap_does_not_alias_input(self):
        value={'nested':[1]};record=digest.wrap(value);value['nested'][0]=2
        self.assertEqual(digest.verify(record),{'nested':[1]})


class StorageAndPrecision(unittest.TestCase):
    def test_17_numeric_overwrite_flag(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';state=create(8,8,80,40,1);checkpoint_storage.save(p,state)
            with self.assertRaises(ValueError): checkpoint_storage.save(p,state,overwrite=1)
            self.assertEqual(checkpoint_storage.load(p),state)
    def test_18_string_overwrite_flag(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';state=create(8,8,80,40,1);checkpoint_storage.save(p,state)
            with self.assertRaises(ValueError): checkpoint_storage.save(p,state,overwrite='false')
            self.assertEqual(checkpoint_storage.load(p),state)
    def test_19_summary_retains_decimal_tick(self):
        state=altered('tick',str(2**53+1));result=checkpoint_summary.summarize(state)
        self.assertEqual(result['tick_decimal'],str(2**53+1))
    def test_20_divergence_retains_decimal_tick(self):
        state=altered('tick',str(2**53));branch=checkpoint_fork.fork(state,70)
        result=checkpoint_divergence.find(state,branch,1)
        self.assertIsNotNone(result['first_decision'])
        self.assertEqual(result['first_decision_tick_decimal'],str(2**53+1))
        if result['first_movement'] is not None:
            self.assertEqual(result['first_movement_tick_decimal'],str(2**53+1))


if __name__ == '__main__': unittest.main()
