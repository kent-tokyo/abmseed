import concurrent.futures
import copy
import csv
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from tools.experiment import experiment_registry as r
from tools.experiment.digest import wrap


def spec(**changes):
    base = {
        "model": "schelling",
        "engine_version": "0.1.0",
        "created_at": "2026-01-01T00:00:00Z",
        "revision": "a" * 40,
        "dirty": False,
        "status": "completed",
        "tags": ["research", "trial"],
        "parameters": {"threshold": 30, "density": 80},
        "metrics": {"score": 0.25},
        "artifacts": {"result": {"share": 0.5}},
        "parent": None,
        "notes": "example",
    }
    return {**base, **changes}


class ExperimentRegistryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = str(Path(self.directory.name) / "records.sqlite")
        self.db = r.open_registry(self.path)

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_add_get_filter_and_queries(self):
        first = r.add(self.db, spec())
        second = r.add(
            self.db,
            spec(
                parent=first["digest"],
                created_at="2026-01-02T00:00:00Z",
                tags=["later"],
                parameters={"threshold": 40, "extra": None},
                metrics={"score": 0.75},
                notes="second",
            ),
        )
        third = r.add(
            self.db,
            spec(
                parent=first["digest"],
                created_at="2026-01-03T00:00:00Z",
                model="market",
                status="failed",
                metrics={"score": 1.5},
            ),
        )
        self.assertEqual(r.get(self.db, first["digest"]), first)
        self.assertEqual(r.artifact(self.db, first["digest"], "result"), {"share": 0.5})
        self.assertEqual(
            [x["digest"] for x in r.lineage(self.db, second["digest"])],
            [first["digest"], second["digest"]],
        )
        self.assertEqual(
            {x["digest"] for x in r.descendants(self.db, first["digest"])},
            {second["digest"], third["digest"]},
        )
        self.assertEqual(len(r.list_records(self.db, model="schelling")), 2)
        self.assertEqual(len(r.list_records(self.db, tag="later")), 1)
        self.assertEqual(len(r.list_records(self.db, status="failed")), 1)
        self.assertEqual(
            len(
                r.list_records(
                    self.db, start="2026-01-02T00:00:00Z", end="2026-01-03T00:00:00Z"
                )
            ),
            1,
        )
        self.assertEqual(
            len(r.list_records(self.db, metric="score", minimum=0.5, maximum=1)), 1
        )
        self.assertEqual(
            r.metric_summary(self.db, "score"),
            {
                "metric": "score",
                "count": 3,
                "mean": (0.25 + 0.75 + 1.5) / 3,
                "minimum": 0.25,
                "maximum": 1.5,
            },
        )
        self.assertEqual(r.models(self.db), ["market", "schelling"])
        self.assertEqual(r.tags(self.db), ["later", "research", "trial"])
        comparison = r.compare(self.db, first["digest"], second["digest"])
        self.assertEqual(
            [v["name"] for v in comparison["parameters"]],
            ["density", "extra", "threshold"],
        )
        added = next(v for v in comparison["parameters"] if v["name"] == "extra")
        self.assertFalse(added["baseline_present"])
        self.assertTrue(added["treatment_present"])
        self.assertIsNone(added["treatment"])
        self.assertEqual(r.audit(self.db), {"records": 3, "artifacts": 3})

    def test_export_import_reversed_parent_order_and_idempotence(self):
        root = r.add(self.db, spec(created_at="2026-01-02T00:00:00Z"))
        child = r.add(
            self.db, spec(parent=root["digest"], created_at="2026-01-01T00:00:00Z")
        )
        archive = r.export_registry(self.db)
        self.assertEqual(archive["payload"]["records"][0]["digest"], child["digest"])
        other = r.open_registry(":memory:")
        try:
            self.assertEqual(
                r.import_registry(other, archive), {"imported": 2, "already_present": 0}
            )
            self.assertEqual(
                r.import_registry(other, archive), {"imported": 0, "already_present": 2}
            )
            self.assertEqual(r.export_registry(other), archive)
            malformed = copy.deepcopy(archive["payload"])
            malformed["records"].append(malformed["records"][0])
            with self.assertRaises(ValueError):
                r.import_registry(other, wrap(malformed))
            self.assertEqual(r.audit(other)["records"], 2)
            orphan = copy.deepcopy(archive["payload"])
            orphan["records"] = [orphan["records"][0]]
            empty = r.open_registry(":memory:")
            try:
                with self.assertRaisesRegex(ValueError, "parent"):
                    r.import_registry(empty, wrap(orphan))
                self.assertEqual(r.audit(empty)["records"], 0)
            finally:
                empty.close()
        finally:
            other.close()

    def test_validation_atomicity_and_tampering(self):
        root = r.add(self.db, spec())
        with self.assertRaises(ValueError):
            r.add(self.db, spec())
        with self.assertRaises(ValueError):
            r.add(self.db, spec(parent="f" * 64))
        self.assertEqual(r.audit(self.db)["records"], 1)
        bads = [
            {"model": "=bad"},
            {"revision": "ABC"},
            {"dirty": 1},
            {"status": "running"},
            {"tags": ["x", "x"]},
            {"metrics": {"score": True}},
            {"metrics": {"score": float("nan")}},
            {"created_at": "2026-02-30T00:00:00Z"},
            {"created_at": "2026-1-01T00:00:00Z"},
            {"artifacts": {"bad key": {}}},
            {"parameters": {"x": float("inf")}},
        ]
        for bad in bads:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                r.make_record(spec(**bad))
        with self.assertRaises(ValueError):
            r.list_records(self.db, minimum=1)
        with self.assertRaises(ValueError):
            r.list_records(self.db, metric="score", minimum=2, maximum=1)
        damaged = copy.deepcopy(root)
        damaged["payload"]["artifacts"]["result"]["payload"]["share"] = 0.9
        damaged = wrap(damaged["payload"])
        with self.assertRaises(ValueError):
            r.validate_record(damaged)
        payload = copy.deepcopy(root["payload"])
        payload["metrics"]["score"] = 0.9
        self.db.execute(
            "UPDATE records SET data=? WHERE id=?",
            (json.dumps(wrap(payload)), root["digest"]),
        )
        with self.assertRaises(ValueError):
            r.audit(self.db)

    def test_native_checkpoint_artifact_round_trip(self):
        from tools.experiment import schelling_checkpoint

        checkpoint = schelling_checkpoint.create(8, 8, 80, 30, 17)
        record = r.add(self.db, spec(artifacts={"checkpoint": checkpoint}))
        loaded = r.artifact(self.db, record["digest"], "checkpoint")
        self.assertEqual(
            schelling_checkpoint.advance(loaded, 2),
            schelling_checkpoint.advance(checkpoint, 2),
        )
        loaded["payload"]["checkpoint"]["threshold"] = 0
        self.assertEqual(
            r.artifact(self.db, record["digest"], "checkpoint"), checkpoint
        )

    def test_unrelated_database_is_preserved(self):
        path = str(Path(self.directory.name) / "other.sqlite")
        foreign = sqlite3.connect(path)
        foreign.execute("CREATE TABLE unrelated (value TEXT)")
        foreign.execute("INSERT INTO unrelated VALUES ('keep')")
        foreign.commit()
        foreign.close()
        with self.assertRaises(ValueError):
            r.open_registry(path)
        foreign = sqlite3.connect(path)
        self.assertEqual(
            foreign.execute("SELECT value FROM unrelated").fetchall(), [("keep",)]
        )
        foreign.close()

    def test_rejects_modified_schema(self):
        self.db.execute(
            "CREATE TRIGGER unexpected AFTER INSERT ON records BEGIN SELECT 1; END"
        )
        with self.assertRaises(ValueError):
            r.open_registry(self.path)
        self.db.execute("DROP TRIGGER unexpected")
        self.assertEqual(r.audit(self.db)["records"], 0)

    def test_concurrent_additions(self):
        self.db.close()

        def add(i):
            connection = r.open_registry(self.path)
            try:
                return r.add(connection, spec(parameters={"i": i}))["digest"]
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(add, range(12)))
        self.db = r.open_registry(self.path)
        self.assertEqual(len(set(ids)), 12)
        self.assertEqual(r.audit(self.db)["records"], 12)

    def test_cli_and_csv(self):
        row = r.add(self.db, spec())
        archive = r.export_registry(self.db)
        output = io.StringIO()
        r.write_csv(self.db, output)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output.getvalue())))), 1)
        calls = {
            "init": None,
            "add": spec(notes="different"),
            "get": {"digest": row["digest"]},
            "list": {},
            "artifact": {"digest": row["digest"], "name": "result"},
            "lineage": {"digest": row["digest"]},
            "descendants": {"digest": row["digest"]},
            "compare": {"baseline": row["digest"], "treatment": row["digest"]},
            "metric-summary": {"metric": "score"},
            "tags": None,
            "models": None,
            "export": None,
            "import": archive,
            "audit": None,
            "csv": None,
        }
        for command, data in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.experiment_registry",
                        command,
                        self.path,
                    ],
                    input="" if data is None else json.dumps(data),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if command == "csv":
                    self.assertTrue(list(csv.DictReader(io.StringIO(proc.stdout))))
                else:
                    json.loads(proc.stdout)


if __name__ == "__main__":
    unittest.main()
