# Local experiment registry

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.experiment_registry` stores immutable, content-addressed experiment records in a local SQLite database. A record can contain parameters, scalar metrics, tags, provenance fields and JSON artifacts such as checkpoint envelopes. Each record and each artifact has a SHA-256 digest. The registry does not require a server or additional Python dependencies.

The workflow provides:

1. Initialize a dedicated SQLite registry.
2. Add an immutable record with a content-derived ID.
3. Record a model name and engine version.
4. Record an explicit UTC creation timestamp.
5. Record a full Git revision and dirty flag.
6. Mark a record completed or failed.
7. Attach distinct searchable tags.
8. Record JSON parameters.
9. Record finite scalar metrics.
10. Attach named JSON artifacts with individual digests.
11. Link a record to an existing parent.
12. Retrieve a record or an artifact by digest.
13. Filter by model.
14. Filter by tag.
15. Filter by status.
16. Filter by a half-open timestamp range.
17. Filter by a metric's inclusive bounds.
18. Inspect ancestor lineage and descendants.
19. Compare parameter and metric changes between two records.
20. Summarize a scalar metric across records.
21. List known models and tags.
22. Export a digest-protected portable registry archive.
23. Import an archive transactionally, respecting parent order.
24. Audit database integrity, record/artifact digests and lineage.
25. Export a record inventory as CSV.

Example input for the `add` command:

```json
{
  "model": "schelling",
  "engine_version": "0.1.0",
  "created_at": "2026-01-01T00:00:00Z",
  "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "dirty": false,
  "status": "completed",
  "tags": ["trial", "baseline"],
  "parameters": {"density": 80, "threshold": 30},
  "metrics": {"final_share": 0.67},
  "artifacts": {"checkpoint": {"example": "replace with checkpoint envelope"}},
  "parent": null,
  "notes": "Initial run"
}
```

`revision` may be null or a full lowercase 40- or 64-hex-digit Git object ID. `parent` may be null or an existing 64-digit record digest. Timestamps must be UTC `YYYY-MM-DDTHH:MM:SSZ`; they are supplied by the caller, not generated or verified against a clock. Model, version, tag, metric and artifact names use 1–64 ASCII letters, digits, dots, underscores or hyphens, beginning with a letter or digit. Metrics must be finite numbers. Artifacts are JSON values; registration verifies their registry digest, not model-specific semantics.

```sh
python -m tools.experiment.experiment_registry init research.sqlite
python -m tools.experiment.experiment_registry add research.sqlite < record.json > added.json
# {"model": "schelling", "tag": "baseline"}
python -m tools.experiment.experiment_registry list research.sqlite < filter.json
# {"digest": "<record digest>"}
python -m tools.experiment.experiment_registry lineage research.sqlite < id.json
python -m tools.experiment.experiment_registry audit research.sqlite
python -m tools.experiment.experiment_registry export research.sqlite > registry.json
python -m tools.experiment.experiment_registry import another.sqlite < registry.json
python -m tools.experiment.experiment_registry csv research.sqlite > inventory.csv
```

Other commands are `get`, `artifact`, `descendants`, `compare`, `metric-summary`, `tags`, and `models`; see the CLI source for their JSON input fields. List filters can be combined. Time range `start` is inclusive and `end` exclusive; metric bounds are inclusive. `metric_summary` is an unweighted arithmetic summary, not an uncertainty estimate.

Registration and import use SQLite transactions, and SQLite serializes concurrent writers. Imports validate all records and their parent graph before insertion; already present identical records are skipped. The registry refuses unrelated databases and unexpected schema objects. Records are immutable through this API; create a new child record for a changed experiment. Backup the SQLite database and its journal files consistently when another process may be writing.

A digest detects modification of a retained record but cannot prove who created it, that the claimed Git revision or dirty flag is true, that an artifact's model-specific contents are valid, or that a record has not been deleted from the database. Registry archives contain complete records and artifacts and may contain private data. Queries currently scan and verify records in memory, and exports contain the complete registry; use a suitably bounded dataset.
