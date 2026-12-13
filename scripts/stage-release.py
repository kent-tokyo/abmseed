"""Select only versioned, checksum-verified assets for the chosen registry."""
import hashlib
from pathlib import Path
import shutil
import sys


def stage(registry, version):
    source = Path("dist")
    checks = {}
    manifests = ["SHA256SUMS"]
    if registry == "pypi":
        manifests.append("SHA256SUMS-linux")
    for manifest in manifests:
        for line in (source / manifest).read_text().splitlines():
            digest, name = line.split(maxsplit=1)
            name = name.removeprefix("*").removeprefix("./")
            if checks.setdefault(name, digest) != digest:
                raise ValueError(f"conflicting checksums for {name}")
    patterns = {
        "pypi": [f"abmseed-{version}-*{platform}.whl" for platform in
                 ("manylinux*x86_64", "macosx*arm64", "win_amd64")] +
                [f"abmseed-{version}.tar.gz"],
        "npm": [f"abmseed-wasm-{version}.tgz"],
    }
    output = Path("verified")
    output.mkdir()
    for pattern in patterns[registry]:
        matches = list(source.glob(pattern))
        if len(matches) != 1:
            raise ValueError(f"expected one asset matching {pattern}")
        asset = matches[0]
        if hashlib.sha256(asset.read_bytes()).hexdigest() != checks.get(asset.name):
            raise ValueError(f"missing or invalid checksum for {asset.name}")
        shutil.copyfile(asset, output / asset.name)


if __name__ == "__main__":
    stage(*sys.argv[1:])
