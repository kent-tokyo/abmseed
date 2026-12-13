# Publishing a new version

Use a new version and tag containing these workflows. Existing v0.1.0
artifacts predate the games package. Check ownership of all package names
and run scripts/check-package-versions.py before tagging. Restrict the
github-release, pypi, npm and crates environments to reviewed release tags.
Set PYPI_TOKEN and NPM_TOKEN in their respective registry environments.
The crates upload reads CARGO_REGISTRY_TOKEN from GitHub Actions secrets
at repository level or in the crates environment. An environment secret
takes precedence. Only the upload steps receive those credentials.

1. Collect the tag builds for macOS ARM64, Windows x64, the sdist and the
   npm archive. Create the GitHub release with these files and SHA256SUMS
   (sha256sum output with bare filenames). Review the tag and digests.
2. Dispatch **Build manylinux wheel** on that tag after creating the release.
   The manual tag run attaches its tested Linux x86_64 wheel and
   SHA256SUMS-linux. Existing assets are never overwritten.
3. Dispatch **Publish a tagged release** on the same tag once per registry.
   Verification alone is the default. To upload, disable verify_only.
   Python and npm uploads require matching release checksums. Checksums
   detect corruption but do not authenticate the publisher.
   Cargo publishes core, abmseed, models and games in dependency order.
4. Each dispatch runs an isolated install from the selected public registry.
   If indexing is delayed, repeat verification alone. After partial uploads,
   inspect the registry and publish only missing files or crates manually
   from the same verified tag before running verification again.

Neither a pull request nor a tag push publishes to a package registry.
