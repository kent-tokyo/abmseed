# Releasing abmseed

A release starts from a version tag. Every package uses the workspace version in `Cargo.toml`.

1. Update `workspace.package.version`, the `workspace.dependencies` versions, and `crates/abmseed-wasm/package.json`, then run `cargo update --workspace` and `python scripts/check-package-versions.py`.
2. Merge the change to `main`, then push a tag such as `v0.1.1` from that commit.

The [Release workflow](../.github/workflows/release.yml) then:

- builds and checks the macOS arm64, manylinux x86_64, and Windows x64 wheels, the Python source archive, the npm package, and the standalone demo,
- creates the GitHub release with `SHA256SUMS`,
- publishes to PyPI by dispatching [`pypi.yml`](../.github/workflows/pypi.yml), which verifies the release checksums first, and waits for that run so that a failed upload fails the Release run (re-running the failed jobs dispatches it again),
- publishes `abmseed-core`, `abmseed-models`, `abmseed-market`, `abmseed-calibration`, `abmseed-housing`, and `abmseed` to crates.io (in dependency order) and `abmseed-wasm` to npm, skipping versions that already exist,
- redeploys the [documentation pages](https://kent-tokyo.github.io/abmseed/docs/overview/) with [`pages.yml`](../.github/workflows/pages.yml), which shows the new release at `docs/<page>/` and `main` at `docs/latest/<page>/`,
- installs every package from its public registry with [`verify-published.yml`](../.github/workflows/verify-published.yml) and compares results with the tagged Rust source.

`verify-published.yml` also runs weekly against the latest release and can be started by hand for any version. To retry a failed release, re-run the failed jobs, or start the Release workflow by hand with the existing tag. A retry never replaces an asset that is already attached to the GitHub release; it rewrites `SHA256SUMS` from the attached assets and uploads to PyPI only the files that are missing there. [`formal/tla/Release.tla`](../formal/tla/Release.tla) checks these retry rules.

## One-time registry setup

All three registries use Trusted Publishing, so the repository stores no long-lived tokens.

| Registry | Package | Workflow | Environment |
| --- | --- | --- | --- |
| PyPI | `abmseed` | `pypi.yml` | `pypi` |
| crates.io | `abmseed-core`, `abmseed-models`, `abmseed-market`, `abmseed-calibration`, `abmseed-housing`, `abmseed` | `release.yml` | (none) |
| npm | `abmseed-wasm` | `release.yml` | (none) |

npm only allows Trusted Publishing for a package that already exists. `abmseed-wasm` is already published, so the workflow reads no npm token; delete an `NPM_TOKEN` repository secret if one is still set.

Workflows pin every third-party action to a commit SHA, with the version in a comment. Dependabot proposes updates monthly.

crates.io likewise only accepts Trusted Publishing for a crate that already exists. Publish a new crate's first version with `cargo publish -p <crate>` from the release tag using an owner's API token, add the Trusted Publisher (`kent-tokyo/abmseed`, `release.yml`) in the crate's settings, then re-run the failed `crates` job. CI runs `cargo package` for every published crate, so packaging problems show up before the tag.
