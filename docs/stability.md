# Compatibility and versioning

abmseed is before 1.0. This page says what you can rely on now.

## Versions

- A patch release (0.x.y to 0.x.y+1) fixes bugs. A fix can change a result that was wrong.
- A minor release (0.x to 0.x+1) can change or remove APIs. Behavior changes are listed in the [release notes](https://github.com/kent-tokyo/abmseed/releases).
- Pin the exact version for work you need to reproduce, for example `abmseed==0.8.0`.

The public API is the documented names of the Python package, the public items of the published Rust crates, and the exports of `abmseed-wasm`. Names starting with `_` are internal.

## Random numbers

Draws are a function of seed, step, agent ID and stream (keyed SplitMix64, recorded as `splitmix64-keyed-v1`). We do not change that function under the same identifier. A change to how a model uses its draws can still change that model's results, and is listed in the release notes.

Results from floating-point models can differ between platforms in the last digits; the [verification catalog](verification-catalog.md) lists what is checked bit for bit.

## Saved records

Experiment records carry a `format_version`, the engine version and the random and update rule identifiers. `replay_record` accepts a record only with the same engine version, so keep that version installed to replay it. Result tables written by `abmseed.table` carry their own schema version.

## How to cite

Use the metadata in [CITATION.cff](../CITATION.cff) (on GitHub: "Cite this repository") and name the version you ran.
