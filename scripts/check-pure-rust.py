"""Fail if a library crate would compile or link code that is not Rust.

Covers normal and build dependencies, on every platform and with every feature.
The Python and Wasm bindings are left out: they have to call their host's API.
"""
import json
import subprocess

CRATES = {
    "abmseed", "abmseed-core", "abmseed-models", "abmseed-market",
    "abmseed-calibration", "abmseed-housing", "abmseed-games",
}
# Crates used by build scripts to compile, find or bind to native code.
NATIVE_BUILD = {"cc", "cmake", "bindgen", "pkg-config", "vcpkg", "cxx-build", "nasm-rs"}
# rayon-core sets `links` only to keep a single copy in the build; it links nothing.
LINKS_ALLOWED = {"rayon-core"}


def problems(metadata: dict) -> list[str]:
    packages = {p["id"]: p for p in metadata["packages"]}
    nodes = {n["id"]: n for n in metadata["resolve"]["nodes"]}
    members = set(metadata["workspace_members"])
    todo = [i for i in members if packages[i]["name"] in CRATES]
    missing = CRATES - {packages[i]["name"] for i in todo}
    found = [f"{name}: not in the workspace" for name in sorted(missing)]
    seen = set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        package = packages[current]
        name = package["name"]
        if name in NATIVE_BUILD:
            found.append(f"{name}: builds or locates native code")
        if package["links"] and name not in LINKS_ALLOWED:
            found.append(f"{name}: links the native library {package['links']!r}")
        todo += [
            dep["pkg"] for dep in nodes[current]["deps"]
            if any(kind["kind"] != "dev" for kind in dep["dep_kinds"])
        ]
    return found


if __name__ == "__main__":
    command = ["cargo", "metadata", "--format-version", "1", "--all-features", "--locked"]
    found = problems(json.loads(subprocess.check_output(command)))
    if found:
        raise SystemExit("Not pure Rust:\n" + "\n".join(found))
    print("Library crates and their dependencies are pure Rust")
