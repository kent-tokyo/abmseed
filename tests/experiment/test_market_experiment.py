import copy
import csv
import io
import json
import subprocess
import sys
import unittest

import abmseed
from tools.experiment import market_experiment as m
from tools.experiment.digest import wrap


def spec():
    return {
        "buyers": 5,
        "initial_stock": 2,
        "seed": 17,
        "max_events": 30,
        "restocks": [{"time": 2, "quantity": 3}, {"time": 15, "quantity": 4}],
        "departures": [4],
    }


def template():
    return {k: v for k, v in spec().items() if k != "seed"}


class MarketExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = m.run(spec())
        cls.batch = m.batch(template(), [17, 18, 19])

    def test_against_native_engine(self):
        data = m.check(self.record)
        native = abmseed.Market(5, 2, 17)
        native.restock(2, 3)
        native.restock(15, 4)
        self.assertTrue(native.leave(4))
        stock = 2
        for row in data["events"]:
            event = native.next_event()
            self.assertEqual(row["time"], event["time"])
            if row["type"] == "restock":
                self.assertEqual(event["event"], {"Restock": row["quantity"]})
                stock += row["quantity"]
            else:
                self.assertEqual(event["event"], {"Buy": row["buyer"]})
                expected = "sold" if stock else "missed"
                self.assertEqual(row["outcome"], expected)
                if stock:
                    stock -= 1
            self.assertEqual(row["stock_after"], str(stock))
        final = native.run_events(0)
        for name in ("time", "stock", "supplied"):
            self.assertEqual(data["final"][name], str(final[name]))
        for name in ("sold", "missed", "processed"):
            self.assertEqual(data["final"][name], final[name])
        self.assertEqual(m.run(spec()), self.record)

    def test_trace_filters_and_conservation(self):
        rows = m.events(self.record)
        final = m.check(self.record)["final"]
        self.assertEqual(
            len(m.buy_events(self.record)), final["sold"] + final["missed"]
        )
        self.assertEqual(len(m.sold_events(self.record)), final["sold"])
        self.assertEqual(len(m.missed_events(self.record)), final["missed"])
        self.assertEqual(
            sum(r["quantity"] for r in m.restock_events(self.record)),
            int(final["supplied"]),
        )
        self.assertEqual(
            int(final["stock"]) + final["sold"], 2 + int(final["supplied"])
        )
        self.assertEqual(
            [r["time"] for r in rows], sorted([r["time"] for r in rows], key=int)
        )
        self.assertNotIn(4, [r["buyer"] for r in rows if r["type"] == "buy"])
        per_buyer = m.buyer_summary(self.record)
        self.assertTrue(per_buyer[4]["departed"])
        self.assertEqual(
            sum(r["attempts"] for r in per_buyer), final["sold"] + final["missed"]
        )
        self.assertEqual(per_buyer[0]["attempts"], len(m.buyer_events(self.record, 0)))
        result = m.summary(self.record)
        self.assertAlmostEqual(result["sale_rate"] + result["miss_rate"], 1)

    def test_series_and_gaps(self):
        rows = m.timeline(self.record)
        final = m.check(self.record)["final"]
        self.assertEqual(rows[-1]["stock"], final["stock"])
        self.assertEqual(rows[-1]["sold"], final["sold"])
        self.assertEqual(rows[-1]["missed"], final["missed"])
        self.assertEqual(rows[-1]["supplied"], final["supplied"])
        for fn, key in [
            (m.stock_series, "stock"),
            (m.supply_series, "supplied"),
            (m.sales_series, "sold"),
            (m.missed_series, "missed"),
        ]:
            self.assertEqual(
                [row[key] for row in fn(self.record)], [row[key] for row in rows]
            )
        gaps = m.event_gaps(self.record)
        self.assertEqual(
            [int(row["gap"]) for row in gaps],
            [int(b["time"]) - int(a["time"]) for a, b in zip(rows, rows[1:])],
        )
        extrema = m.inventory_extrema(self.record)
        stocks = [2] + [int(row["stock"]) for row in rows]
        self.assertEqual(
            (int(extrema["minimum"]), int(extrema["maximum"])),
            (min(stocks), max(stocks)),
        )

    def test_batch_and_paired_comparison(self):
        data = m.check_batch(self.batch)
        self.assertEqual(data["seeds"], ["17", "18", "19"])
        summary = m.batch_summary(self.batch)
        self.assertEqual(
            summary["mean_sold"], sum(r["sold"] for r in summary["runs"]) / 3
        )
        alternate = {**template(), "initial_stock": 10}
        other = m.batch(alternate, [17, 18, 19])
        pairs = m.paired_comparison(self.batch, other)
        self.assertEqual(len(pairs["pairs"]), 3)
        for p in pairs["pairs"]:
            self.assertEqual(
                p["sold_delta"], p["treatment"]["sold"] - p["baseline"]["sold"]
            )
            self.assertEqual(
                int(p["time_delta"]),
                int(p["treatment"]["time"]) - int(p["baseline"]["time"]),
            )
        for seeds in ([17, 17], [], [True]):
            with self.assertRaises(ValueError):
                m.batch(template(), seeds)
        with self.assertRaises(ValueError):
            m.paired_comparison(self.batch, m.batch(template(), [19, 18, 17]))
        with self.assertRaises(ValueError):
            m.paired_comparison(
                self.batch, m.batch({**template(), "max_events": 1}, [17, 18, 19])
            )

    def test_restock_priority_and_limit_boundary(self):
        probe = abmseed.Market(1, 0, 3)
        purchase_time = probe.next_event()["time"]
        data = {
            "buyers": 1,
            "initial_stock": 0,
            "seed": 3,
            "max_events": 2,
            "restocks": [{"time": purchase_time, "quantity": 1}],
            "departures": [],
        }
        record = m.run(data)
        rows = m.events(record)
        self.assertEqual([r["type"] for r in rows], ["restock", "buy"])
        self.assertEqual(rows[0]["time"], rows[1]["time"])
        self.assertEqual(rows[1]["outcome"], "sold")
        self.assertEqual(m.event_gaps(record)[0]["gap"], "0")
        no_events = m.run({**data, "max_events": 0})
        self.assertEqual(m.check(no_events)["end_reason"], "limit")
        self.assertEqual(m.events(no_events), [])

    def test_empty_and_u64_time(self):
        empty = m.run(
            {
                "buyers": 0,
                "initial_stock": 0,
                "seed": 0,
                "max_events": 4,
                "restocks": [],
                "departures": [],
            }
        )
        self.assertEqual(m.check(empty)["end_reason"], "exhausted")
        self.assertIsNone(m.summary(empty)["sale_rate"])
        self.assertEqual(m.events(empty), [])
        self.assertEqual(m.inventory_extrema(empty)["maximum"], "0")
        huge = m.run(
            {
                "buyers": 0,
                "initial_stock": 0,
                "seed": str(2**64 - 1),
                "max_events": 1,
                "restocks": [{"time": str(2**64 - 1), "quantity": 5}],
                "departures": [],
            }
        )
        self.assertEqual(m.events(huge)[0]["time"], str(2**64 - 1))
        self.assertEqual(m.check(huge)["final"]["time"], str(2**64 - 1))
        self.assertEqual(m.check(huge)["end_reason"], "limit")

    def test_invalid_and_tampered(self):
        for key, value in [
            ("buyers", True),
            ("buyers", 1_000_001),
            ("seed", "01"),
            ("seed", True),
            ("seed", 2**64),
            ("max_events", -1),
            ("initial_stock", 2**32),
            ("departures", [1, 1]),
            ("departures", [5]),
            ("restocks", [{"time": -1, "quantity": 1}]),
            ("restocks", [{"time": 1, "quantity": True}]),
        ]:
            data = copy.deepcopy(spec())
            data[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                m.run(data)
        for buyer in (True, -1, 5):
            with self.assertRaises(ValueError):
                m.buyer_events(self.record, buyer)
        corrupted = copy.deepcopy(self.record)
        corrupted["payload"]["events"][0]["stock_after"] = "999"
        with self.assertRaises(ValueError):
            m.check(corrupted)
        with self.assertRaisesRegex(ValueError, "replay"):
            m.check(wrap(corrupted["payload"]))
        output = io.StringIO()
        with self.assertRaises(ValueError):
            m.write_events(corrupted, output)
        self.assertEqual(output.getvalue(), "")

    def test_cli_commands(self):
        single = (
            "check",
            "summary",
            "events",
            "buys",
            "restocks",
            "sold",
            "missed",
            "buyers",
            "timeline",
            "stock",
            "supply",
            "sales",
            "missed-series",
            "gaps",
            "extrema",
        )
        calls = {cmd: self.record for cmd in single}
        calls.update(
            {
                "run": spec(),
                "batch": {"template": template(), "seeds": [17, 18]},
                "check-batch": self.batch,
                "batch-summary": self.batch,
                "pair": {"baseline": self.batch, "treatment": self.batch},
                "buyer": {"record": self.record, "buyer": 0},
                "events-csv": self.record,
                "batch-csv": self.batch,
            }
        )
        self.assertGreaterEqual(len(calls), 20)
        for command, value in calls.items():
            with self.subTest(command=command):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.experiment.market_experiment",
                        command,
                    ],
                    input=json.dumps(value),
                    capture_output=True,
                    text=True,
                    check=True,
                )
                if command.endswith("-csv"):
                    self.assertTrue(list(csv.DictReader(io.StringIO(proc.stdout))))
                else:
                    json.loads(proc.stdout)


if __name__ == "__main__":
    unittest.main()
