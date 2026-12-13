import unittest

from tools.experiment.checkpoint_steps import check_tick_advance, intervals, validate_sampling


class CheckpointStepsTests(unittest.TestCase):
    def test_intervals_include_only_the_final_partial_step(self):
        for steps, interval, expected in ((0, 1, []), (1, 5, [1]), (5, 5, [5]),
                                          (10, 5, [5, 5]), (12, 5, [5, 5, 2])):
            with self.subTest(steps=steps, interval=interval):
                validate_sampling(steps, interval)
                self.assertEqual(list(intervals(steps, interval)), expected)

    def test_sampling_limits_and_type_errors(self):
        validate_sampling(2**32 - 1, 2**32 - 1)
        for steps, interval, message in ((True, 1, 'integers'), (1, True, 'integers'),
                                         ('1', 1, 'integers'), (-1, 1, 'out of range'),
                                         (1, 0, 'out of range'), (2**32, 1, 'out of range'),
                                         (1, 2**32, 'out of range')):
            with self.subTest(steps=steps, interval=interval):
                with self.assertRaisesRegex(ValueError, message):
                    validate_sampling(steps, interval)

    def test_tick_overflow_boundary(self):
        check_tick_advance(2**64 - 1, 0)
        check_tick_advance(2**64 - 2, 1)
        with self.assertRaisesRegex(ValueError, 'tick would overflow'):
            check_tick_advance(2**64 - 1, 1)
