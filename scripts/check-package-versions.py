"""Check that Rust, Python, npm, and release tags use the workspace version."""
import json
import os
from pathlib import Path
import sys
import tomllib

root = Path(__file__).resolve().parent.parent

def load_toml(path: str) -> dict:
    with (root / path).open("rb") as file:
        return tomllib.load(file)

def main() -> int:
    workspace = load_toml("Cargo.toml")["workspace"]
    version = workspace["package"]["version"]
    npm = json.loads((root / "crates/abmseed-wasm/package.json").read_text())
    python = load_toml("crates/abmseed-py/pyproject.toml")["project"]
    errors = []
    for name in ("abmseed-core", "abmseed-games", "abmseed", "abmseed-models", "abmseed-market",
                 "abmseed-calibration", "abmseed-housing"):
        if workspace["dependencies"][name].get("version") != version:
            errors.append(f"{name} dependency version must match workspace {version!r}")
    if npm.get("version") != version:
        errors.append(f"npm version {npm.get('version')!r} differs from workspace {version!r}")
    if "version" not in python.get("dynamic", []) or "version" in python:
        errors.append("Python version must be supplied dynamically by the Rust package")
    for path in ("crates/abmseed-py/Cargo.toml", "crates/abmseed-wasm/Cargo.toml"):
        if load_toml(path)["package"].get("version") != {"workspace": True}:
            errors.append(f"{path} must inherit the workspace version")
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        tag = os.environ.get("GITHUB_REF_NAME", "")
        if tag != f"v{version}":
            errors.append(f"tag {tag!r} must match v{version}")
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"Package versions agree: {version}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
