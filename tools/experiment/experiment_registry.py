"""Local SQLite registry for immutable, digest-protected experiment records.

Records and their JSON artifacts are content-addressed. A digest detects
modification but is not a signature or proof of source provenance.
"""

import copy
import csv
import datetime
import io
import heapq
import json
import math
import re
import sqlite3
import sys
from collections import deque

from .record_version import is_version_one
from .digest import canonical, load_json, verify, wrap

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_HASH = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_APPLICATION_ID = 0x41424D53
_FIELDS = {
    "model",
    "engine_version",
    "created_at",
    "revision",
    "dirty",
    "status",
    "tags",
    "parameters",
    "metrics",
    "artifacts",
    "parent",
    "notes",
}


def _name(value, field):
    if type(value) is not str or not _NAME.fullmatch(value):
        raise ValueError(f"invalid {field}")
    return value


def _metric(value):
    if type(value) not in (int, float):
        raise ValueError("metric must be finite")
    try:
        value = float(value)
    except OverflowError:
        raise ValueError("metric must be finite") from None
    if not math.isfinite(value):
        raise ValueError("metric must be finite")
    return value


def _timestamp(value):
    if type(value) is not str:
        raise ValueError("timestamp must be UTC text")
    try:
        parsed = datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError("timestamp must be YYYY-MM-DDTHH:MM:SSZ") from None
    if parsed.isoformat(timespec="seconds") + "Z" != value:
        raise ValueError("timestamp must be canonical UTC text")
    return value


def _payload(spec, artifacts_wrapped=False):
    if not isinstance(spec, dict) or set(spec) != _FIELDS:
        raise ValueError("invalid record fields")
    model = _name(spec["model"], "model")
    version = _name(spec["engine_version"], "engine version")
    timestamp = _timestamp(spec["created_at"])
    revision = spec["revision"]
    parent = spec["parent"]
    if revision is not None and (
        type(revision) is not str or not _REVISION.fullmatch(revision)
    ):
        raise ValueError("revision must be a full lowercase Git object ID")
    if parent is not None and (type(parent) is not str or not _HASH.fullmatch(parent)):
        raise ValueError("parent must be a record digest")
    if type(spec["dirty"]) is not bool:
        raise ValueError("dirty must be boolean")
    if spec["status"] not in ("completed", "failed") or type(spec["status"]) is not str:
        raise ValueError("invalid status")
    tags = spec["tags"]
    if not isinstance(tags, list):
        raise ValueError("tags must be an array")
    tags = [_name(tag, "tag") for tag in tags]
    if len(set(tags)) != len(tags):
        raise ValueError("tags must be distinct")
    params = spec["parameters"]
    metrics = spec["metrics"]
    artifacts = spec["artifacts"]
    if (
        not isinstance(params, dict)
        or not isinstance(metrics, dict)
        or not isinstance(artifacts, dict)
    ):
        raise ValueError("parameters, metrics and artifacts must be objects")
    canonical(params)
    clean_metrics = {_name(k, "metric name"): _metric(v) for k, v in metrics.items()}
    clean_artifacts = {}
    for name, artifact in artifacts.items():
        _name(name, "artifact name")
        clean_artifacts[name] = (
            wrap(verify(artifact)) if artifacts_wrapped else wrap(artifact)
        )
    if type(spec["notes"]) is not str:
        raise ValueError("notes must be text")
    return {
        "model": model,
        "engine_version": version,
        "created_at": timestamp,
        "revision": revision,
        "dirty": spec["dirty"],
        "status": spec["status"],
        "tags": sorted(tags),
        "parameters": copy.deepcopy(params),
        "metrics": clean_metrics,
        "artifacts": clean_artifacts,
        "parent": parent,
        "notes": spec["notes"],
    }


def make_record(spec):
    return wrap(_payload(spec))


def validate_record(record):
    value = verify(record)
    normalized = _payload(value, artifacts_wrapped=True)
    if canonical(value) != canonical(normalized):
        raise ValueError("noncanonical experiment record")
    return value


def open_registry(path):
    connection = sqlite3.connect(path, timeout=30, isolation_level=None)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        application_id = connection.execute("PRAGMA application_id").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if version == 0 and application_id == 0 and not tables:
            connection.execute(
                "CREATE TABLE records (id TEXT NOT NULL PRIMARY KEY, parent TEXT REFERENCES records(id), data TEXT NOT NULL)"
            )
            connection.execute("PRAGMA user_version=1")
            connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
        elif version != 1 or application_id != _APPLICATION_ID or tables != {"records"}:
            raise ValueError("unsupported or nonempty registry database")
        extra_objects = connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('trigger', 'view')"
        ).fetchall()
        if extra_objects:
            raise ValueError("unsupported registry triggers or views")
        columns = [
            (row[1], row[2], row[3], row[5])
            for row in connection.execute("PRAGMA table_info(records)")
        ]
        if columns != [
            ("id", "TEXT", 1, 1),
            ("parent", "TEXT", 0, 0),
            ("data", "TEXT", 1, 0),
        ]:
            raise ValueError("invalid registry schema")
        foreign_keys = connection.execute("PRAGMA foreign_key_list(records)").fetchall()
        if len(foreign_keys) != 1 or foreign_keys[0][2:5] != (
            "records",
            "parent",
            "id",
        ):
            raise ValueError("invalid registry foreign key")
        connection.execute("COMMIT")
        return connection
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        connection.close()
        raise


def _decode(ident, parent, text):
    record = load_json(io.StringIO(text))
    payload = validate_record(record)
    if ident != record["digest"] or parent != payload["parent"]:
        raise ValueError("registry row differs from record")
    return record


def _all(connection):
    records = [
        _decode(*row)
        for row in connection.execute("SELECT id,parent,data FROM records")
    ]
    return sorted(records, key=lambda r: (r["payload"]["created_at"], r["digest"]))


def get(connection, ident):
    if type(ident) is not str or not _HASH.fullmatch(ident):
        raise ValueError("invalid record digest")
    row = connection.execute(
        "SELECT id,parent,data FROM records WHERE id=?", (ident,)
    ).fetchone()
    if row is None:
        raise ValueError("record not found")
    return _decode(*row)


def add(connection, spec):
    record = make_record(spec)
    ident = record["digest"]
    parent = record["payload"]["parent"]
    connection.execute("BEGIN IMMEDIATE")
    try:
        if parent is not None:
            get(connection, parent)
        connection.execute(
            "INSERT INTO records(id,parent,data) VALUES(?,?,?)",
            (ident, parent, canonical(record).decode("utf-8")),
        )
        connection.execute("COMMIT")
    except sqlite3.IntegrityError as exc:
        connection.execute("ROLLBACK")
        raise ValueError("record already exists or parent is missing") from exc
    except Exception:
        connection.execute("ROLLBACK")
        raise
    return record


def list_records(
    connection,
    *,
    model=None,
    tag=None,
    status=None,
    start=None,
    end=None,
    metric=None,
    minimum=None,
    maximum=None,
):
    if model is not None:
        _name(model, "model")
    if tag is not None:
        _name(tag, "tag")
    if status is not None and status not in ("completed", "failed"):
        raise ValueError("invalid status")
    if start is not None:
        _timestamp(start)
    if end is not None:
        _timestamp(end)
    if start is not None and end is not None and start >= end:
        raise ValueError("time range must be increasing")
    if metric is None and (minimum is not None or maximum is not None):
        raise ValueError("metric bounds require a metric")
    if metric is not None:
        _name(metric, "metric name")
    if minimum is not None:
        minimum = _metric(minimum)
    if maximum is not None:
        maximum = _metric(maximum)
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("metric range is reversed")
    result = []
    for record in _all(connection):
        p = record["payload"]
        value = p["metrics"].get(metric) if metric is not None else None
        if model is not None and p["model"] != model:
            continue
        if tag is not None and tag not in p["tags"]:
            continue
        if status is not None and p["status"] != status:
            continue
        if start is not None and p["created_at"] < start:
            continue
        if end is not None and p["created_at"] >= end:
            continue
        if metric is not None and value is None:
            continue
        if minimum is not None and value < minimum:
            continue
        if maximum is not None and value > maximum:
            continue
        result.append(record)
    return result


def artifact(connection, ident, name):
    _name(name, "artifact name")
    value = get(connection, ident)["payload"]["artifacts"]
    if name not in value:
        raise ValueError("artifact not found")
    return copy.deepcopy(verify(value[name]))


def lineage(connection, ident):
    result = []
    seen = set()
    current = ident
    while current is not None:
        if current in seen:
            raise ValueError("lineage cycle")
        seen.add(current)
        record = get(connection, current)
        result.append(record)
        current = record["payload"]["parent"]
    return list(reversed(result))


def descendants(connection, ident):
    get(connection, ident)
    records = _all(connection)
    children = {}
    for record in records:
        children.setdefault(record["payload"]["parent"], []).append(record)
    result = []
    pending = deque([ident])
    seen = {ident}
    while pending:
        parent = pending.popleft()
        for child in children.get(parent, []):
            if child["digest"] in seen:
                raise ValueError("lineage cycle")
            seen.add(child["digest"])
            result.append(child)
            pending.append(child["digest"])
    return result


def compare(connection, left, right):
    a, b = get(connection, left)["payload"], get(connection, right)["payload"]

    def difference(x, y):
        return [
            {
                "name": name,
                "baseline_present": name in x,
                "treatment_present": name in y,
                "baseline": x.get(name),
                "treatment": y.get(name),
            }
            for name in sorted(set(x) | set(y))
            if name not in x
            or name not in y
            or canonical(x[name]) != canonical(y[name])
        ]

    return {
        "baseline": left,
        "treatment": right,
        "parameters": difference(a["parameters"], b["parameters"]),
        "metrics": difference(a["metrics"], b["metrics"]),
    }


def metric_summary(connection, metric):
    rows = list_records(connection, metric=metric)
    values = [r["payload"]["metrics"][metric] for r in rows]
    if not values:
        return {
            "metric": metric,
            "count": 0,
            "mean": None,
            "minimum": None,
            "maximum": None,
        }
    scale = max(abs(v) for v in values)
    mean = math.fsum(v / scale for v in values) / len(values) * scale if scale else 0.0
    return {
        "metric": metric,
        "count": len(values),
        "mean": mean,
        "minimum": min(values),
        "maximum": max(values),
    }


def tags(connection):
    return sorted({tag for r in _all(connection) for tag in r["payload"]["tags"]})


def models(connection):
    return sorted({r["payload"]["model"] for r in _all(connection)})


def _validate_graph(records):
    ids = {r["digest"] for r in records}
    if len(ids) != len(records):
        raise ValueError("duplicate record")
    parents = {r["digest"]: r["payload"]["parent"] for r in records}
    done = set()
    for ident in ids:
        seen = set()
        current = ident
        while current is not None and current not in done:
            if current in seen:
                raise ValueError("lineage cycle")
            if current not in parents:
                raise ValueError("missing parent")
            seen.add(current)
            current = parents[current]
        done.update(seen)


def export_registry(connection):
    records = _all(connection)
    _validate_graph(records)
    return wrap(
        {"format_version": 1, "kind": "experiment-registry-export", "records": records}
    )


def import_registry(connection, archive):
    value = verify(archive)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "records"}
        or not is_version_one(value["format_version"])
        or value["kind"] != "experiment-registry-export"
        or not isinstance(value["records"], list)
    ):
        raise ValueError("invalid registry export")
    incoming = value["records"]
    for record in incoming:
        validate_record(record)
    if len({r["digest"] for r in incoming}) != len(incoming):
        raise ValueError("duplicate record")
    connection.execute("BEGIN IMMEDIATE")
    try:
        existing = {r["digest"]: r for r in _all(connection)}
        combined = dict(existing)
        for record in incoming:
            ident = record["digest"]
            if ident in combined and canonical(combined[ident]) != canonical(record):
                raise ValueError("conflicting record")
            combined[ident] = record
        _validate_graph(list(combined.values()))
        pending = {r["digest"]: r for r in incoming if r["digest"] not in existing}
        children = {}
        ready = []
        for ident, record in pending.items():
            parent = record["payload"]["parent"]
            if parent is None or parent in existing:
                heapq.heappush(ready, ident)
            else:
                children.setdefault(parent, []).append(ident)
        added = 0
        while ready:
            ident = heapq.heappop(ready)
            record = pending.pop(ident)
            connection.execute(
                "INSERT INTO records(id,parent,data) VALUES(?,?,?)",
                (ident, record["payload"]["parent"], canonical(record).decode("utf-8")),
            )
            added += 1
            for child in children.get(ident, []):
                heapq.heappush(ready, child)
        if pending:
            raise ValueError("unresolvable lineage")
        connection.execute("COMMIT")
        return {"imported": added, "already_present": len(incoming) - added}
    except Exception:
        connection.execute("ROLLBACK")
        raise


def audit(connection):
    if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("registry database integrity check failed")
    records = _all(connection)
    _validate_graph(records)
    fk = list(connection.execute("PRAGMA foreign_key_check"))
    if fk:
        raise ValueError("registry foreign key violation")
    return {
        "records": len(records),
        "artifacts": sum(len(r["payload"]["artifacts"]) for r in records),
    }


def write_csv(connection, output):
    records = _all(connection)
    _validate_graph(records)
    fields = (
        "digest",
        "parent",
        "created_at",
        "model",
        "engine_version",
        "revision",
        "dirty",
        "status",
        "tags",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for record in records:
        p = record["payload"]
        writer.writerow(
            {
                "digest": record["digest"],
                "parent": p["parent"],
                "created_at": p["created_at"],
                "model": p["model"],
                "engine_version": p["engine_version"],
                "revision": p["revision"],
                "dirty": p["dirty"],
                "status": p["status"],
                "tags": " ".join(p["tags"]),
            }
        )


def main():
    commands = (
        "init",
        "add",
        "get",
        "list",
        "artifact",
        "lineage",
        "descendants",
        "compare",
        "metric-summary",
        "tags",
        "models",
        "export",
        "import",
        "audit",
        "csv",
    )
    if len(sys.argv) != 3 or sys.argv[1] not in commands:
        raise SystemExit(
            "usage: python -m tools.experiment.experiment_registry COMMAND DATABASE"
        )
    command = sys.argv[1]
    connection = open_registry(sys.argv[2])
    try:
        if command == "init":
            result = {"initialized": True}
        elif command in ("tags", "models", "export", "audit", "csv"):
            if command == "tags":
                result = tags(connection)
            elif command == "models":
                result = models(connection)
            elif command == "export":
                result = export_registry(connection)
            elif command == "audit":
                result = audit(connection)
            else:
                write_csv(connection, sys.stdout)
                return
        else:
            data = load_json(sys.stdin)
            if command == "add":
                result = add(connection, data)
            elif command == "get":
                result = get(connection, data["digest"])
            elif command == "list":
                result = list_records(connection, **data)
            elif command == "artifact":
                result = artifact(connection, data["digest"], data["name"])
            elif command == "lineage":
                result = lineage(connection, data["digest"])
            elif command == "descendants":
                result = descendants(connection, data["digest"])
            elif command == "compare":
                result = compare(connection, data["baseline"], data["treatment"])
            elif command == "metric-summary":
                result = metric_summary(connection, data["metric"])
            else:
                result = import_registry(connection, data)
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False, allow_nan=False)
        sys.stdout.write("\n")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
