"""Render a matched batch comparison as one static, offline HTML file.

The full checked batches are included. The report cannot execute simulations
or verify edits in a browser and its digests are not signatures.
"""

import html
import json
import sys
from .checkpoint_batch import compare
from .digest import load_json


def render(baseline, treatment):
    result = compare(baseline, treatment)

    def esc(value):
        return html.escape(str(value), quote=True)

    rows = []
    for item in result["pairs"]:
        row = item["comparison"]
        cells = (
            item["index"],
            item["seed"],
            row["population"],
            row["agents_moved"],
            row["different_cells"],
        )
        rows.append(
            "<tr>" + "".join("<td>" + esc(value) + "</td>" for value in cells) + "</tr>"
        )
    payload = json.dumps(
        {"baseline": baseline, "treatment": treatment, "comparison": result},
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    )
    return (
        """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Checkpoint batch comparison</title><style>body{font:16px system-ui,sans-serif;max-width:76rem;margin:auto;padding:1.5rem;line-height:1.5}table{border-collapse:collapse}th,td{border:1px solid #888;padding:.35rem .6rem;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style></head><body><h1>Checkpoint batch comparison</h1><p>Tick """
        + esc(result["tick"])
        + """</p><p>This static report does not rerun simulations, verify later edits, or authenticate the source.</p><table><caption>Matched simulation seeds</caption><thead><tr><th>Index</th><th>Seed</th><th>Population</th><th>Agents in different positions</th><th>Different cells</th></tr></thead><tbody>"""
        + "".join(rows)
        + """</tbody></table><details><summary>Complete batches and comparison</summary><pre>"""
        + esc(payload)
        + """</pre></details></body></html>\n"""
    )


def main():
    data = load_json(sys.stdin)
    sys.stdout.write(render(data["baseline"], data["treatment"]))


if __name__ == "__main__":
    main()
