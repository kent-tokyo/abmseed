"""Export comparison pairs to CSV without rounding values or converting seed IDs.

Read the JSON result of compare_records from stdin. Missing neighbor shares and
paired differences are empty fields. Every row includes the model conditions.
"""
import csv
import json
import sys
from .digest import load_json


FIELDS = ("seed", "width", "height", "density", "baseline_threshold", "treatment_threshold", "steps",
          "baseline_share", "treatment_share", "delta", "baseline_moves", "treatment_moves",
          "baseline_unhappy", "treatment_unhappy", "population", "engine_version")


def write_comparison(comparison, output):
    rows = []
    for pair in comparison["pairs"]:
        left, right = pair["baseline"], pair["treatment"]
        if left["population"] != right["population"]:
            raise ValueError("paired populations differ")
        rows.append({"seed": pair["seed"], "width": comparison["width"], "height": comparison["height"],
                         "density": comparison["density"], "baseline_threshold": comparison["thresholds"][0],
                         "treatment_threshold": comparison["thresholds"][1], "steps": comparison["steps"],
                         "baseline_share": left["same_neighbor_share"], "treatment_share": right["same_neighbor_share"],
                         "delta": pair["delta"], "baseline_moves": left["moves"], "treatment_moves": right["moves"],
                         "baseline_unhappy": left["unhappy_count"], "treatment_unhappy": right["unhappy_count"],
                         "population": left["population"], "engine_version": comparison["version"]})
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    write_comparison(load_json(sys.stdin), sys.stdout)


if __name__ == "__main__":
    main()
