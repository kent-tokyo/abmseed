"""Test license-copy validation without changing the working tree."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

script = Path(__file__).resolve().parents[1] / "scripts/check-license-copies.py"
spec = importlib.util.spec_from_file_location("license_check", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class LicenseCopiesTest(unittest.TestCase):
    def test_missing_and_changed_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in module.LICENSES:
                (root / name).write_text(name)
                for package in module.PACKAGES:
                    destination = root / "crates" / package / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_text(name)
            self.assertEqual(module.check(root), [])
            (root / "crates/abmseed/LICENSE-MIT").write_text("different")
            (root / "crates/abmseed-py/LICENSE-APACHE").unlink()
            errors = module.check(root)
            self.assertEqual(len(errors), 2)
            self.assertTrue(any("differs" in error for error in errors))
            self.assertTrue(any("missing" in error for error in errors))

if __name__ == "__main__":
    unittest.main()
