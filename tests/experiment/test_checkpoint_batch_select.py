import unittest
from tools.experiment import checkpoint_batch as cb


class BatchSelect(unittest.TestCase):
    def test_selection_order_and_source_mapping(self):
        b = cb.create(8, 8, 80, 30, [1, 2, 3])
        r = cb.select(b, [2, 0])
        self.assertEqual(r["source_digest"], b["digest"])
        self.assertEqual(r["source_indices"], [2, 0])
        self.assertEqual(
            [x["seed"] for x in cb.inspect(r["batch"])["entries"]], ["3", "1"]
        )
        for indices in ([], [0, 0], [-1], [3], [True]):
            with self.assertRaises(ValueError):
                cb.select(b, indices)

    def test_combine_order_and_compatibility(self):
        a = cb.create(8, 8, 80, 30, [1, 2])
        b = cb.create(8, 8, 80, 30, [3, 1])
        r = cb.combine([a, b])
        self.assertEqual([s["count"] for s in r["sources"]], [2, 2])
        self.assertEqual(
            [x["seed"] for x in cb.inspect(r["batch"])["entries"]], ["1", "2", "3", "1"]
        )
        with self.assertRaises(ValueError):
            cb.combine([])
        with self.assertRaisesRegex(ValueError, "threshold"):
            cb.combine([a, cb.fork(b, 40)])
        with self.assertRaisesRegex(ValueError, "tick"):
            cb.combine([a, cb.advance(b, 1)])
        with self.assertRaisesRegex(ValueError, "initial_density"):
            cb.combine([a, cb.create(8, 8, 70, 30, [4])])
        with self.assertRaisesRegex(ValueError, "initial_density"):
            cb.compare(a, cb.create(8, 8, 70, 30, [1, 2]))


class BatchPartition(unittest.TestCase):
    def test_extract_and_split(self):
        b = cb.create(8, 8, 80, 30, [1, 2, 3, 4, 5])
        e = cb.extract(b, 2)
        self.assertEqual(
            (e["index"], e["seed"], e["source_digest"]), (2, "3", b["digest"])
        )
        e["checkpoint"]["payload"]["checkpoint"]["seed"] = "99"
        self.assertEqual(cb.inspect(b)["entries"][2]["seed"], "3")
        for index in (-1, 5, True):
            with self.assertRaises(ValueError):
                cb.extract(b, index)
        parts = cb.split(b, 2)
        self.assertEqual(
            [p["source_indices"] for p in parts["parts"]], [[0, 1], [2, 3], [4]]
        )
        reconstructed = cb.combine([part["batch"] for part in parts["parts"]])["batch"]
        self.assertEqual(reconstructed, b)
        for size in (0, -1, True):
            with self.assertRaises(ValueError):
                cb.split(b, size)


if __name__ == "__main__":
    unittest.main()
