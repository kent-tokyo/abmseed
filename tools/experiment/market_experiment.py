"""Replayable event-level experiments for the native market model.

All scheduled departures occur before the first event. Times and cumulative
inventory quantities are decimal strings to preserve u64 precision in JSON.
"""

import copy
import csv
import json
import math
import sys

import abmseed
from .digest import canonical, load_json, verify, wrap


def _integer(value, maximum, name):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f"{name} is out of range")
    return value


def _u64(value, name):
    if type(value) is int:
        number = value
    elif type(value) is str and value.isascii() and value.isdecimal():
        number = int(value)
        if str(number) != value:
            raise ValueError(f"{name} must be canonical decimal text")
    else:
        raise ValueError(f"{name} must be an integer or canonical decimal text")
    if not 0 <= number < 2**64:
        raise ValueError(f"{name} must fit in u64")
    return str(number)


def _spec(spec):
    fields = {"buyers", "initial_stock", "seed", "max_events", "restocks", "departures"}
    if not isinstance(spec, dict) or set(spec) != fields:
        raise ValueError("invalid market experiment fields")
    buyers = _integer(spec["buyers"], 1_000_000, "buyers")
    stock = _integer(spec["initial_stock"], 2**32 - 1, "initial stock")
    limit = _integer(spec["max_events"], 2**32 - 1, "max events")
    seed = _u64(spec["seed"], "seed")
    if not isinstance(spec["restocks"], list):
        raise ValueError("restocks must be an array")
    restocks = []
    for row in spec["restocks"]:
        if not isinstance(row, dict) or set(row) != {"time", "quantity"}:
            raise ValueError("invalid restock fields")
        restocks.append(
            {
                "time": _u64(row["time"], "restock time"),
                "quantity": _integer(row["quantity"], 2**32 - 1, "restock quantity"),
            }
        )
    departures = spec["departures"]
    if not isinstance(departures, list) or any(
        type(i) is not int or not 0 <= i < buyers for i in departures
    ):
        raise ValueError("departures must be valid buyer IDs")
    if len(set(departures)) != len(departures):
        raise ValueError("departures must be distinct")
    return {
        "buyers": buyers,
        "initial_stock": stock,
        "seed": seed,
        "max_events": limit,
        "restocks": restocks,
        "departures": list(departures),
    }


def run(spec):
    spec = _spec(spec)
    market = abmseed.Market(spec["buyers"], spec["initial_stock"], int(spec["seed"]))
    for row in spec["restocks"]:
        market.restock(int(row["time"]), row["quantity"])
    for buyer in spec["departures"]:
        if not market.leave(buyer):
            raise ValueError("buyer departure failed")
    stock = spec["initial_stock"]
    supplied = sold = missed = 0
    events = []
    reason = "limit"
    for index in range(spec["max_events"]):
        event = market.next_event()
        if event is None:
            reason = "exhausted"
            break
        time, detail = event["time"], event["event"]
        if "Restock" in detail:
            amount = detail["Restock"]
            stock += amount
            supplied += amount
            row = {
                "index": index,
                "time": time,
                "type": "restock",
                "buyer": None,
                "quantity": amount,
                "outcome": None,
                "stock_after": str(stock),
            }
        elif "Buy" in detail:
            buyer = detail["Buy"]
            if stock:
                stock -= 1
                sold += 1
                outcome = "sold"
            else:
                missed += 1
                outcome = "missed"
            row = {
                "index": index,
                "time": time,
                "type": "buy",
                "buyer": buyer,
                "quantity": None,
                "outcome": outcome,
                "stock_after": str(stock),
            }
        else:
            raise ValueError("unknown market event")
        events.append(row)
    native = market.run_events(0)
    final = {
        "time": str(native["time"]),
        "stock": str(native["stock"]),
        "supplied": str(native["supplied"]),
        "sold": native["sold"],
        "missed": native["missed"],
        "processed": native["processed"],
    }
    if (
        int(final["stock"]) != stock
        or int(final["supplied"]) != supplied
        or final["sold"] != sold
        or final["missed"] != missed
        or final["processed"] != len(events)
        or int(final["stock"]) + sold != spec["initial_stock"] + supplied
    ):
        raise ValueError("market event ledger differs from native statistics")
    return wrap(
        {
            "format_version": 1,
            "kind": "market-experiment",
            "engine_version": abmseed.__version__,
            "specification": spec,
            "end_reason": reason,
            "events": events,
            "final": final,
        }
    )


def check(record):
    value = verify(record)
    fields = {
        "format_version",
        "kind",
        "engine_version",
        "specification",
        "end_reason",
        "events",
        "final",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "market-experiment"
    ):
        raise ValueError("invalid market experiment")
    if value["engine_version"] != abmseed.__version__:
        raise ValueError("engine version differs")
    if canonical(run(value["specification"])) != canonical(record):
        raise ValueError("market replay differs")
    return value


def batch(template, seeds):
    if not isinstance(template, dict) or set(template) != {
        "buyers",
        "initial_stock",
        "max_events",
        "restocks",
        "departures",
    }:
        raise ValueError("invalid batch template")
    if not isinstance(seeds, list) or not seeds:
        raise ValueError("seeds must be nonempty")
    parsed = [_u64(seed, "seed") for seed in seeds]
    if len(set(parsed)) != len(parsed):
        raise ValueError("seeds must be distinct")
    runs = [run({**template, "seed": seed}) for seed in parsed]
    return wrap(
        {
            "format_version": 1,
            "kind": "market-experiment-batch",
            "template": copy.deepcopy(template),
            "seeds": parsed,
            "runs": runs,
        }
    )


def check_batch(record):
    value = verify(record)
    if (
        not isinstance(value, dict)
        or set(value) != {"format_version", "kind", "template", "seeds", "runs"}
        or type(value["format_version"]) is not int
        or value["format_version"] != 1
        or value["kind"] != "market-experiment-batch"
    ):
        raise ValueError("invalid market batch")
    if canonical(batch(value["template"], value["seeds"])) != canonical(record):
        raise ValueError("market batch replay differs")
    return value


def paired_comparison(left, right):
    a, b = check_batch(left), check_batch(right)
    if a["seeds"] != b["seeds"] or any(
        a["template"][k] != b["template"][k] for k in ("buyers", "max_events")
    ):
        raise ValueError(
            "paired batches need identical seeds, buyer count and event budget"
        )
    pairs = []
    for seed, x, y in zip(a["seeds"], a["runs"], b["runs"]):
        before, after = x["payload"]["final"], y["payload"]["final"]
        pairs.append(
            {
                "seed": seed,
                "baseline": before,
                "treatment": after,
                "sold_delta": after["sold"] - before["sold"],
                "missed_delta": after["missed"] - before["missed"],
                "stock_delta": str(int(after["stock"]) - int(before["stock"])),
                "time_delta": str(int(after["time"]) - int(before["time"])),
            }
        )
    return {
        "baseline_digest": left["digest"],
        "treatment_digest": right["digest"],
        "pairs": pairs,
        "mean_sold_delta": math.fsum(p["sold_delta"] for p in pairs) / len(pairs),
        "mean_missed_delta": math.fsum(p["missed_delta"] for p in pairs) / len(pairs),
    }


def summary(record):
    value = check(record)
    final = value["final"]
    buys = final["sold"] + final["missed"]
    return {
        "digest": record["digest"],
        "seed": value["specification"]["seed"],
        "end_reason": value["end_reason"],
        "final": final,
        "buy_attempts": buys,
        "sale_rate": final["sold"] / buys if buys else None,
        "miss_rate": final["missed"] / buys if buys else None,
    }


def events(record):
    return check(record)["events"]


def buy_events(record):
    return [row for row in events(record) if row["type"] == "buy"]


def restock_events(record):
    return [row for row in events(record) if row["type"] == "restock"]


def sold_events(record):
    return [row for row in events(record) if row["outcome"] == "sold"]


def missed_events(record):
    return [row for row in events(record) if row["outcome"] == "missed"]


def buyer_events(record, buyer):
    value = check(record)
    if type(buyer) is not int or not 0 <= buyer < value["specification"]["buyers"]:
        raise ValueError("buyer must be a valid integer ID")
    return [row for row in value["events"] if row["buyer"] == buyer]


def buyer_summary(record):
    value = check(record)
    departed = set(value["specification"]["departures"])
    result = [
        {
            "buyer": i,
            "departed": i in departed,
            "attempts": 0,
            "sold": 0,
            "missed": 0,
        }
        for i in range(value["specification"]["buyers"])
    ]
    for row in value["events"]:
        if row["type"] == "buy":
            result[row["buyer"]]["attempts"] += 1
            result[row["buyer"]][row["outcome"]] += 1
    return result


def timeline(record):
    value = check(record)
    sold = missed = supplied = 0
    rows = []
    for row in value["events"]:
        if row["type"] == "restock":
            supplied += row["quantity"]
        elif row["outcome"] == "sold":
            sold += 1
        else:
            missed += 1
        rows.append(
            {
                "index": row["index"],
                "time": row["time"],
                "stock": row["stock_after"],
                "supplied": str(supplied),
                "sold": sold,
                "missed": missed,
            }
        )
    return rows


def stock_series(record):
    return [
        {"index": r["index"], "time": r["time"], "stock": r["stock"]}
        for r in timeline(record)
    ]


def supply_series(record):
    return [
        {"index": r["index"], "time": r["time"], "supplied": r["supplied"]}
        for r in timeline(record)
    ]


def sales_series(record):
    return [
        {"index": r["index"], "time": r["time"], "sold": r["sold"]}
        for r in timeline(record)
    ]


def missed_series(record):
    return [
        {"index": r["index"], "time": r["time"], "missed": r["missed"]}
        for r in timeline(record)
    ]


def event_gaps(record):
    rows = events(record)
    return [
        {
            "index": rows[i]["index"],
            "time": rows[i]["time"],
            "gap": str(int(rows[i]["time"]) - int(rows[i - 1]["time"])),
        }
        for i in range(1, len(rows))
    ]


def inventory_extrema(record):
    value = check(record)
    initial = value["specification"]["initial_stock"]
    stocks = [initial] + [int(r["stock_after"]) for r in value["events"]]
    return {
        "minimum": str(min(stocks)),
        "maximum": str(max(stocks)),
        "initial": str(initial),
    }


def batch_summary(record):
    value = check_batch(record)
    rows = [
        {"seed": seed, **run_record["payload"]["final"]}
        for seed, run_record in zip(value["seeds"], value["runs"])
    ]
    return {
        "digest": record["digest"],
        "runs": rows,
        "mean_sold": math.fsum(r["sold"] for r in rows) / len(rows),
        "mean_missed": math.fsum(r["missed"] for r in rows) / len(rows),
    }


def write_events(record, output):
    rows = events(record)
    fields = ("index", "time", "type", "buyer", "quantity", "outcome", "stock_after")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_batch(record, output):
    data = batch_summary(record)
    fields = ("seed", "time", "stock", "supplied", "sold", "missed", "processed")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(data["runs"])


def main():
    single = {
        "check": check,
        "summary": summary,
        "events": events,
        "buys": buy_events,
        "restocks": restock_events,
        "sold": sold_events,
        "missed": missed_events,
        "buyers": buyer_summary,
        "timeline": timeline,
        "stock": stock_series,
        "supply": supply_series,
        "sales": sales_series,
        "missed-series": missed_series,
        "gaps": event_gaps,
        "extrema": inventory_extrema,
        "check-batch": check_batch,
        "batch-summary": batch_summary,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in set(single) | {
        "run",
        "batch",
        "pair",
        "buyer",
        "events-csv",
        "batch-csv",
    }:
        raise SystemExit("usage: python -m tools.experiment.market_experiment COMMAND")
    command = sys.argv[1]
    data = load_json(sys.stdin)
    if command == "run":
        result = run(data)
    elif command == "batch":
        result = batch(data["template"], data["seeds"])
    elif command == "pair":
        result = paired_comparison(data["baseline"], data["treatment"])
    elif command == "buyer":
        result = buyer_events(data["record"], data["buyer"])
    elif command == "events-csv":
        write_events(data, sys.stdout)
        return
    elif command == "batch-csv":
        write_batch(data, sys.stdout)
        return
    else:
        result = single[command](data)
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
