"""Render a checked paired metric-series record as a self-contained HTML report."""
import json
from pathlib import Path
import sys

from . import paired_metric_series as paired
from .digest import load_json

MAX_CELLS = 200_000
MAX_TICKS = 5000
MAX_PAIRS = 2000


def build(record, title='Paired experiment report'):
    if type(title) is not str or not title or len(title) > 200:
        raise ValueError('title must contain 1 to 200 characters')
    value = paired.inspect(record)
    ticks, metrics, replicas = value['ticks'], value['metrics'], value['records']
    if len(ticks) > MAX_TICKS or len(replicas) > MAX_PAIRS or len(ticks)*len(metrics)*len(replicas) > MAX_CELLS:
        raise ValueError('report exceeds rendering limits')
    summaries = {}
    for metric in metrics:
        summaries[metric] = []
        for tick in ticks:
            rows = paired._pair_rows(value, tick, metric)
            complete = [row for row in rows if row['difference'] is not None]
            differences = sorted(row['difference'] for row in complete)
            count = len(differences)
            median = (differences[count // 2] if count % 2 else
                      paired._midpoint(differences[count // 2 - 1], differences[count // 2]) if count else None)
            summaries[metric].append({'tick':tick, 'total':len(rows), 'complete':count, 'excluded':len(rows)-count,
                                      'baseline_mean':paired._mean([row['baseline'] for row in complete]),
                                      'treatment_mean':paired._mean([row['treatment'] for row in complete]),
                                      'mean_difference':paired._mean(differences), 'median_difference':median})
    return {'format_version':1, 'kind':'paired-report-html', 'title':title, 'source_digest':record['digest'],
            'record':record, 'model':value['model'], 'baseline_label':value['baseline_label'],
            'treatment_label':value['treatment_label'], 'ticks':ticks, 'metrics':metrics,
            'records':replicas, 'summaries':summaries}


def render(record, title='Paired experiment report'):
    data = build(record, title)
    source = json.dumps(data, ensure_ascii=True, separators=(',', ':'), allow_nan=False)
    source = source.replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template = Path(__file__).with_name('paired_report_template.html').read_text(encoding='utf-8')
    if template.count('__PAIRED_DATA__') != 1:
        raise ValueError('invalid report template')
    return template.replace('__PAIRED_DATA__', source)


def main():
    request = load_json(sys.stdin)
    if type(request) is not dict or set(request) - {'record','title'} or 'record' not in request:
        raise ValueError('request must contain record and optional title')
    sys.stdout.write(render(**request))


if __name__ == '__main__':
    main()
