#!/bin/sh
set -eu

version=0.2.125
python3 - "$version" <<'PY'
import sys
import tomllib

with open("Cargo.lock", "rb") as lock:
    versions = {package["version"] for package in tomllib.load(lock)["package"]
                if package["name"] == "wasm-bindgen"}
if versions != {sys.argv[1]}:
    sys.exit(f"Update the CI wasm-bindgen CLI version and checksums to match Cargo.lock: {versions}")
PY

case "$(uname -s):$(uname -m)" in
    Linux:x86_64)
        target=x86_64-unknown-linux-musl
        checksum=21d81ef7414a0a585861a60ea4ae2b7970eccaed09d4a4e05f8bc4b159827dea
        ;;
    Darwin:arm64)
        target=aarch64-apple-darwin
        checksum=2b46fc01a6a2f5bcb24e5c5e92adf216a38ef4f57542b5291b44fa34f76ac6d2
        ;;
    Darwin:x86_64)
        target=x86_64-apple-darwin
        checksum=7e17f6656586a642d58cd77e63d696d8ef88df14ea4573c45af680111177e39b
        ;;
    *)
        printf 'No CI wasm-bindgen binary for %s %s\n' "$(uname -s)" "$(uname -m)" >&2
        exit 1
        ;;
esac

release="wasm-bindgen-$version-$target"
work_dir=$(mktemp -d "$RUNNER_TEMP/wasm-bindgen.XXXXXX")
trap 'rm -rf "$work_dir"' EXIT
archive="$work_dir/$release.tar.gz"
curl --fail --silent --show-error --location --retry 3 --output "$archive" \
    "https://github.com/wasm-bindgen/wasm-bindgen/releases/download/$version/$release.tar.gz"
printf '%s  %s\n' "$checksum" "$archive" | shasum -a 256 --check
tar -xzf "$archive" -C "$work_dir" "$release/wasm-bindgen"
install_dir="$RUNNER_TEMP/$release"
mkdir -p "$install_dir"
install -m 755 "$work_dir/$release/wasm-bindgen" "$install_dir/wasm-bindgen"
test "$("$install_dir/wasm-bindgen" --version)" = "wasm-bindgen $version"
printf '%s\n' "$install_dir" >> "$GITHUB_PATH"
