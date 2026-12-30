#!/usr/bin/env python3
"""Keep docs/verification-catalog.md in sync with the code.

Without arguments, rewrites the experiment table between the `records:` markers
from docs/verification/records.json.

With --check, changes nothing and fails when
  * the experiment table is not what the records would produce,
  * a record failed its criterion,
  * a test written as `file.rs::name` has no `fn name` in that test file,
  * a Lean theorem written as `Module.name` has no `theorem name` in formal/Abmseed/Module.lean,
  * a relative Markdown link points to a missing file.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "docs" / "verification-catalog.md"
RECORDS = ROOT / "docs" / "verification" / "records.json"
TESTS = ROOT / "crates" / "abmseed-models" / "tests"
FORMAL = ROOT / "formal" / "Abmseed"
BEGIN, END = "<!-- records:begin -->", "<!-- records:end -->"
LEAN_MODULES = (
    "Exchange", "Schelling", "Market", "Voter",
    "Sandpile", "Cascade", "Auction", "Attachment", "Culture", "Social",
)


def fmt(x: float) -> str:
    return f"{x:.6g}"


def table(records: list[dict]) -> str:
    rows = [
        "| 実験 | 定義 | パラメータ | seed | 理論値 | 推定値 | 差 | 基準 | 結果 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in records:
        params = ", ".join(f"{k}={v}" for k, v in r["parameters"].items())
        seeds = r["seeds"]
        seeds = f"{seeds['from']}–{seeds['to']}" if isinstance(seeds, dict) else ", ".join(map(str, seeds))
        se = r["standard_error"]
        estimate = fmt(r["estimate"]) + (f" ± {fmt(se)}" if se is not None else "")
        rows.append(
            f"| `{r['id']}` | {r['definition']} | {params} | {seeds} | {fmt(r['theory'])} | {estimate} "
            f"| {fmt(r['difference'])} | ±{fmt(r['tolerance'])} | {'合格' if r['passed'] else '不合格'} |"
        )
    return "\n".join(rows)


def render(text: str, records: list[dict]) -> str:
    start, end = text.index(BEGIN), text.index(END)
    return text[: start + len(BEGIN)] + "\n" + table(records) + "\n" + text[end:]


def problems(text: str, records: list[dict]) -> list[str]:
    out = []
    for r in records:
        if not r["passed"]:
            out.append(f"record {r['id']} failed its criterion")
    for file, name in re.findall(r"`([a-z_0-9]+\.rs)::([a-z_0-9]+)`", text):
        path = TESTS / file
        if not path.exists():
            out.append(f"missing test file {file}")
        elif not re.search(rf"\bfn {name}\b", path.read_text()):
            out.append(f"missing test {file}::{name}")
    for module, name in re.findall(rf"`({'|'.join(LEAN_MODULES)})\.([A-Za-z_0-9]+)`", text):
        if not re.search(rf"\btheorem {name}\b", (FORMAL / f"{module}.lean").read_text()):
            out.append(f"missing Lean theorem {module}.{name}")
    for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
        if "://" not in link and not (CATALOG.parent / link).exists():
            out.append(f"broken link {link}")
    return out


def main() -> int:
    records = json.loads(RECORDS.read_text())["records"]
    text = CATALOG.read_text()
    expected = render(text, records)
    if "--check" not in sys.argv[1:]:
        CATALOG.write_text(expected)
        return 0
    errors = problems(text, records)
    if expected != text:
        errors.append("experiment table is stale: run python3 scripts/verification-catalog.py")
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    if not errors:
        print(f"ok: {len(records)} records, catalog references resolve")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
