"""Render a checked fork and its first divergence as standalone offline HTML.

The file contains the full fork record and simulation result. It uses no
JavaScript or network resources and cannot replay or verify later edits.
"""
import html
import json
import sys
from .checkpoint_divergence import find
from .checkpoint_fork_record import inspect
from .digest import load_json


def render(record,steps):
    fork=inspect(record)
    result=find(fork['original'],fork['branch'],steps)
    def escape(v): return html.escape(str(v),quote=True)
    def summary(item):
        if item is None: return 'No difference observed.'
        return 'Tick '+str(item['tick'])+', agent '+str(item['baseline']['id'])+'.'
    details=json.dumps({'fork_record':record,'result':result},indent=2,ensure_ascii=False,allow_nan=False)
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Checkpoint fork comparison</title><style>body{font:16px system-ui,sans-serif;max-width:70rem;margin:auto;padding:1.5rem;line-height:1.5}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style></head><body><h1>Checkpoint fork comparison</h1><p>Start tick '''+escape(result['start_tick'])+'''; simulated steps '''+escape(steps)+'''</p><h2>First decision difference</h2><p>'''+escape(summary(result['first_decision']))+'''</p><h2>First movement difference</h2><p>'''+escape(summary(result['first_movement']))+'''</p><p>This static report was computed before export. It does not replay or verify subsequent edits.</p><details><summary>Complete fork and result</summary><pre>'''+escape(details)+'''</pre></details></body></html>\n'''


def main():
    data=load_json(sys.stdin)
    sys.stdout.write(render(data['fork_record'],data['steps']))


if __name__ == '__main__': main()
