import math
import unittest
from tools.experiment.binary_validation import report, threshold


class BinaryValidationTest(unittest.TestCase):
    def test_hand_calculated_confusion_matrix(self):
        a = [1] * 12 + [0] * 8
        b = [1] * 9 + [0] * 3 + [1] * 2 + [0] * 6
        r = report(a, b)
        self.assertEqual([r[k] for k in ('tp', 'tn', 'fp', 'fn')], [9, 6, 2, 3])
        self.assertAlmostEqual(r['accuracy'], 15 / 20)
        self.assertAlmostEqual(r['error_rate'], 5 / 20)
        self.assertAlmostEqual(r['recall'], 9 / 12)
        self.assertAlmostEqual(r['specificity'], 6 / 8)
        self.assertAlmostEqual(r['precision'], 9 / 11)
        self.assertAlmostEqual(r['negative_predictive_value'], 6 / 9)
        self.assertAlmostEqual(r['false_positive_rate'], 2 / 8)
        self.assertAlmostEqual(r['false_negative_rate'], 3 / 12)
        self.assertAlmostEqual(r['false_discovery_rate'], 2 / 11)
        self.assertAlmostEqual(r['false_omission_rate'], 3 / 9)
        self.assertAlmostEqual(r['prevalence'], 12 / 20)
        self.assertAlmostEqual(r['predicted_positive_rate'], 11 / 20)
        self.assertAlmostEqual(r['f1'], 18 / 23)
        self.assertAlmostEqual(r['f2'], 45 / 59)
        self.assertAlmostEqual(r['f_half'], 45 / 56)
        self.assertAlmostEqual(r['jaccard'], 9 / 14)
        self.assertAlmostEqual(r['balanced_accuracy'], .75)
        self.assertAlmostEqual(r['matthews_correlation'], 48 / math.sqrt(11 * 12 * 8 * 9))
        self.assertAlmostEqual(r['informedness'], .5)
        self.assertAlmostEqual(r['markedness'], 9 / 11 + 6 / 9 - 1)
        self.assertAlmostEqual(r['positive_likelihood_ratio'], 3)
        self.assertAlmostEqual(r['negative_likelihood_ratio'], 1 / 3)

    def test_undefined_and_relabeling(self):
        r = report([1, 1], [1, 1])
        for key in ('specificity', 'negative_predictive_value', 'balanced_accuracy', 'matthews_correlation', 'positive_likelihood_ratio'):
            self.assertIsNone(r[key], key)
        a, b = [1, 1, 0, 0], [1, 0, 1, 0]
        one = report(a, b)
        two = report([1-x for x in a], [1-x for x in b])
        self.assertEqual(one['accuracy'], two['accuracy'])
        self.assertEqual(one['recall'], two['specificity'])
        self.assertEqual(one['matthews_correlation'], two['matthews_correlation'])

    def test_threshold_and_invalid(self):
        self.assertEqual(threshold([0, .5, 1]), [False, True, True])
        for invalid in ([1, None], [0, 2], [0, .1], [0, '1']):
            with self.assertRaises(ValueError): report(invalid, [0, 1])
        for value in (float('nan'), -1, 2, True):
            with self.assertRaises(ValueError): threshold([value])
        with self.assertRaises(ValueError): report([], [])
        with self.assertRaises(ValueError): report([0], [0, 1])
        with self.assertRaises(ValueError): threshold([0], float('inf'))
