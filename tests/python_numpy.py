"""Check optional NumPy integration against the installed wheel."""
import numpy as np
import abmseed

town = abmseed.Schelling.from_cells(3, 4, [1, 2, 0] * 4, 40, 17)
array = town.snapshot_numpy()
assert array.shape == (4, 3)
assert array.dtype == np.uint8
assert not array.flags.writeable
assert array.tobytes() == town.snapshot()
saved = array.copy()
town.step(3)
assert np.array_equal(array, saved)
assert town.snapshot_numpy().tobytes() == town.snapshot()
