"""Measure the return of one complete comparison through the installed wheel."""
import csv
import sys
from time import perf_counter

import abmseed

seeds = list(range(100))
writer = csv.writer(sys.stdout)
writer.writerow(("sample", "seconds"))
for iteration in range(6):
    start = perf_counter()
    result = abmseed.compare(256, 256, 80, [30, 40], seeds, 100)
    elapsed = perf_counter() - start
    assert len(result["pairs"]) == result["valid"] == 100
    if iteration:
        writer.writerow((iteration, elapsed))
