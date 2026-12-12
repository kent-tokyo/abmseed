"""Render a verified calibration bundle as one offline, self-contained HTML file.

The document contains a summary, score table and complete JSON bundle. It has
no scripts or external resources. Verification happens before HTML is generated;
editing the HTML later is not detected automatically. The document does not
include the engine or replay simulations in the browser.
"""
import html
import json
import sys
from .bundle import inspect
from .digest import load_json


def render(envelope):
    payload = inspect(envelope)
    ev = payload['evaluation']
    def esc(value): return html.escape(str(value), quote=True)
    rows = []
    for row in payload['scores']:
        error = row['mean_absolute_error']
        cells = [row['index'], row['parameters']['density'], row['parameters']['threshold'],
                 '' if error is None else error, row['valid'], row['total']]
        rows.append('<tr>' + ''.join('<td>' + esc(v) + '</td>' for v in cells) + '</tr>')
    full_json = json.dumps(envelope, indent=2, ensure_ascii=False, allow_nan=False)
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Calibration results</title><style>body{font:16px system-ui,sans-serif;max-width:76rem;margin:auto;padding:1.5rem;line-height:1.5}table{border-collapse:collapse}th,td{border:1px solid #888;padding:.35rem .6rem;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere}code{overflow-wrap:anywhere}</style></head><body>
<h1>Calibration results</h1><p>Engine ''' + esc(ev['engine_version']) + ''' · grid ''' + esc(ev['width']) + ' × ' + esc(ev['height']) + ''' · steps ''' + esc(ev['steps']) + '''</p>
<p>Observed neighbor share ''' + esc(payload['observed_share']) + '''. SHA-256 <code>''' + esc(envelope['digest']) + '''</code>.</p>
<p>The digest is checked before this report is generated. It is not a signature. This HTML does not verify edits or replay the simulations.</p>
<table><caption>Candidate scores</caption><thead><tr><th>Index</th><th>Density</th><th>Threshold</th><th>Mean absolute error</th><th>Valid</th><th>Total</th></tr></thead><tbody>''' + ''.join(rows) + '''</tbody></table>
<details><summary>Complete JSON bundle</summary><pre>''' + esc(full_json) + '''</pre></details></body></html>\n'''


def main(): sys.stdout.write(render(load_json(sys.stdin)))


if __name__ == '__main__': main()
