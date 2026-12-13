import math
import random
import unittest

from abmseed import diversity as d


class PythonDiversityTests(unittest.TestCase):
    def test_01_richness(self): self.assertEqual(d.richness([1, 0, 3]), 2)
    def test_02_relative_abundances(self): self.assertEqual(d.relative_abundances([1, 3, 0]), [.25, .75, 0])
    def test_03_shannon_entropy(self): self.assertAlmostEqual(d.shannon_entropy([1, 1]), math.log(2))
    def test_04_shannon_effective(self): self.assertEqual(d.shannon_effective([1, 1]), 2)
    def test_05_pielou_evenness(self): self.assertEqual(d.pielou_evenness([1, 1]), 1)
    def test_06_simpson_concentration(self): self.assertEqual(d.simpson_concentration([1, 3]), .625)
    def test_07_gini_simpson(self): self.assertEqual(d.gini_simpson([1, 3]), .375)
    def test_08_inverse_simpson(self): self.assertEqual(d.inverse_simpson([1, 3]), 1.6)
    def test_09_berger_parker(self): self.assertEqual(d.berger_parker([1, 3]), .75)
    def test_10_inverse_berger_parker(self): self.assertAlmostEqual(d.inverse_berger_parker([1, 3]), 4 / 3)

    def test_11_hill_number(self):
        self.assertEqual(d.hill_number([1, 1, 0], 0), 2)
        self.assertEqual(d.hill_number([1, 1], 1), 2)
        self.assertEqual(d.hill_number([1, 3], 2), 1.6)
        self.assertAlmostEqual(d.hill_number([1, 1], 3), 2)
        self.assertAlmostEqual(d.hill_number([1, 3], 1 + 2e-16), d.shannon_effective([1, 3]), places=13)

    def test_12_renyi_entropy(self):
        self.assertAlmostEqual(d.renyi_entropy([1, 1], 0), math.log(2))
        self.assertAlmostEqual(d.renyi_entropy([1, 1], 1), math.log(2))
        self.assertAlmostEqual(d.renyi_entropy([1, 1], 2), math.log(2))

    def test_13_tsallis_entropy(self):
        self.assertEqual(d.tsallis_entropy([1, 1], 0), 1)
        self.assertAlmostEqual(d.tsallis_entropy([1, 1], 1), math.log(2))
        self.assertEqual(d.tsallis_entropy([1, 1], 2), .5)

    def test_14_margalef(self): self.assertAlmostEqual(d.margalef_index([1, 1, 2]), 2 / math.log(4))
    def test_15_menhinick(self): self.assertEqual(d.menhinick_index([1, 1, 2]), 1.5)
    def test_16_unbiased_gini_simpson(self): self.assertAlmostEqual(d.unbiased_gini_simpson([1, 1, 2]), 5 / 6)

    def test_17_miller_madow(self):
        self.assertAlmostEqual(d.miller_madow_entropy([1, 1, 2]), d.shannon_entropy([1, 1, 2]) + .25)

    def test_18_chao1(self):
        self.assertEqual(d.chao1([1, 1, 2]), 5)
        self.assertEqual(d.chao1([1, 1, 3]), 4)
        self.assertIsNone(d.chao1([0, 0]))

    def test_19_shared_richness(self): self.assertEqual(d.shared_richness([1, 1, 0], [0, 1, 1]), 1)
    def test_20_jaccard(self): self.assertAlmostEqual(d.jaccard_similarity([1, 1, 0], [0, 1, 1]), 1 / 3)
    def test_21_sorensen(self): self.assertEqual(d.sorensen_similarity([1, 1, 0], [0, 1, 1]), .5)
    def test_22_bray_curtis(self): self.assertAlmostEqual(d.bray_curtis([1, 2], [2, 2]), 1 / 7)
    def test_23_hellinger(self): self.assertEqual(d.hellinger_distance([1, 0], [0, 1]), 1)
    def test_24_js_divergence(self): self.assertAlmostEqual(d.jensen_shannon_divergence([1, 0], [0, 1]), math.log(2))
    def test_25_js_distance(self): self.assertAlmostEqual(d.jensen_shannon_distance([1, 0], [0, 1]), math.sqrt(math.log(2)))

    def test_26_kullback_leibler(self):
        self.assertAlmostEqual(d.kullback_leibler([1, 0], [1, 1]), math.log(2))
        self.assertIsNone(d.kullback_leibler([1, 0], [0, 1]))

    def test_27_overlap(self): self.assertEqual(d.overlap_coefficient([1, 3], [1, 1]), .75)
    def test_28_cosine(self): self.assertAlmostEqual(d.cosine_similarity([1, 0], [1, 1]), 1 / math.sqrt(2))

    def test_29_aitchison(self):
        self.assertAlmostEqual(d.aitchison_distance([1, 2], [2, 1]), math.sqrt(2) * math.log(2))
        self.assertEqual(d.aitchison_distance([1, 2], [10, 20]), 0)
        with self.assertRaises(ValueError): d.aitchison_distance([0, 2], [1, 2])

    def test_empty_and_single_category(self):
        self.assertEqual(d.richness([0, 0]), 0)
        self.assertIsNone(d.relative_abundances([0, 0]))
        self.assertIsNone(d.shannon_entropy([0, 0]))
        self.assertIsNone(d.pielou_evenness([1, 0]))
        self.assertIsNone(d.margalef_index([1]))
        self.assertIsNone(d.unbiased_gini_simpson([1]))
        self.assertIsNone(d.jaccard_similarity([0], [0]))
        self.assertIsNone(d.sorensen_similarity([0], [0]))
        self.assertIsNone(d.bray_curtis([0], [0]))
        self.assertIsNone(d.cosine_similarity([0], [1]))
        self.assertIsNone(d.jensen_shannon_distance([0], [1]))

    def test_scale_and_symmetry_invariants(self):
        a, b = [1, 2, 3], [3, 1, 2]
        self.assertEqual(d.shannon_entropy(a), d.shannon_entropy([10, 20, 30]))
        for fn in [d.jaccard_similarity, d.sorensen_similarity, d.bray_curtis, d.hellinger_distance,
                   d.jensen_shannon_divergence, d.jensen_shannon_distance, d.overlap_coefficient,
                   d.cosine_similarity, d.aitchison_distance]:
            with self.subTest(fn=fn.__name__): self.assertEqual(fn(a, b), fn(b, a))
        self.assertAlmostEqual(d.aitchison_distance(a, b), d.aitchison_distance([10, 20, 30], [6, 2, 4]))

    def test_extreme_imbalance(self):
        expected = (1 + math.log(1e100)) * 1e-100
        self.assertAlmostEqual(d.shannon_entropy([1e100, 1]) / expected, 1, places=12)
        self.assertGreater(d.shannon_entropy([1e100, 1]), 0)
        self.assertEqual(d.relative_abundances([1e100, 5e-324])[1], None)
        self.assertTrue(math.isfinite(d.aitchison_distance([1e100, 5e-324], [5e-324, 1e100])))

    def test_inputs_not_modified(self):
        values = [3, 0, 1]
        d.shannon_entropy(values)
        self.assertEqual(values, [3, 0, 1])

    def test_invalid_inputs_and_limits(self):
        calls = [lambda: d.richness([]), lambda: d.richness([True]), lambda: d.richness([-1]),
                 lambda: d.richness([float('nan')]), lambda: d.richness([float('inf')]), lambda: d.richness([1e101]),
                 lambda: d.richness([1] * 10001), lambda: d.hill_number([1], -1), lambda: d.hill_number([1], 11),
                 lambda: d.chao1([1, 1.5]), lambda: d.chao1([10**12, 1]), lambda: d.miller_madow_entropy([.5, 1]),
                 lambda: d.bray_curtis([1], [1, 2]), lambda: d.jensen_shannon_distance([1], []),
                 lambda: d.aitchison_distance([1, 2], [1, 0])]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(ValueError): call()

    def test_optional_scipy_reference(self):
        try:
            from scipy import stats
            from scipy.spatial import distance
        except ImportError:
            self.skipTest('scipy is not installed')
        rng = random.Random(19)
        for _ in range(50):
            a = [rng.randrange(1, 30) for _ in range(8)]
            b = [rng.randrange(1, 30) for _ in range(8)]
            self.assertAlmostEqual(d.shannon_entropy(a), float(stats.entropy(a)), places=13)
            self.assertAlmostEqual(d.kullback_leibler(a, b), float(stats.entropy(a, b)), places=13)
            self.assertAlmostEqual(d.bray_curtis(a, b), float(distance.braycurtis(a, b)), places=13)
            self.assertAlmostEqual(d.jensen_shannon_distance(a, b), float(distance.jensenshannon(a, b)), places=13)


if __name__ == '__main__': unittest.main()
