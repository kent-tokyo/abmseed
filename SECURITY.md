# Security policy

## Supported versions

Security fixes are released for the latest published version only.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through
[GitHub private vulnerability reporting](https://github.com/kent-tokyo/abmseed/security/advisories/new).
Include the affected package and version and steps to reproduce.

## What is in scope

abmseed runs locally and opens no network connections. Reports of interest
include crashes or unbounded resource use from untrusted input such as
checkpoints, records, configurations, CSV files or packages; script injection
in generated HTML reports; and weaknesses in the release pipeline.

The SHA-256 digests in research artifacts detect accidental changes. They are
not signatures and do not authenticate who produced a file.
