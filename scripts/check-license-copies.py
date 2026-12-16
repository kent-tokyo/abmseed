"""Verify that package license texts match the repository license texts."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("abmseed", "abmseed-calibration", "abmseed-core", "abmseed-games", "abmseed-housing",
            "abmseed-market", "abmseed-models", "abmseed-py")
LICENSES = ("LICENSE-MIT", "LICENSE-APACHE")

def check(root: Path) -> list[str]:
    errors = []
    for name in LICENSES:
        canonical = root / name
        if not canonical.is_file():
            errors.append(f"missing {canonical}")
            continue
        content = canonical.read_bytes()
        for package in PACKAGES:
            copy = root / "crates" / package / name
            if not copy.is_file():
                errors.append(f"missing {copy}")
            elif copy.read_bytes() != content:
                errors.append(f"{copy} differs from {canonical}")
    return errors

if __name__ == "__main__":
    issues = check(ROOT)
    for issue in issues:
        print(issue, file=sys.stderr)
    if issues:
        sys.exit(1)
    print("Package license texts match repository licenses")
