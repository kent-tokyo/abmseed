"""Regression cases for the release API audit."""
from pathlib import Path
import runpy
import unittest

audit = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/check-binding-api.py"))
missing = audit["missing"]
baseline = audit["BASELINE"]


class BindingAudit(unittest.TestCase):
    def test_missing_from_both_bindings(self):
        both = baseline | {"Graph", "Graph.remove_node"}
        for gaps in missing(both, both).values():
            self.assertEqual(gaps, {"Graph.shortest_path", "Graph.connected_components"})

    def test_one_sided_and_intentional_exports(self):
        python = baseline | {"Crowd.from_data", "exchange_batch"}
        wasm = baseline | {"Flock.step_series"}
        self.assertEqual(missing(python, wasm), {
            "Python": {"Flock.step_series"}, "Wasm": {"exchange_batch"}
        })

    def test_removed_baseline(self):
        both = baseline - {"compare"}
        self.assertEqual(missing(both, both), {"Python": {"compare"}, "Wasm": {"compare"}})


if __name__ == "__main__":
    unittest.main()
