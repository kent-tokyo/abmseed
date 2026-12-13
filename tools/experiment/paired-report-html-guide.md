# Offline paired experiment report

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.paired_report_html` renders an existing checked
`paired_metric_series` record as a single self-contained HTML file. The report
uses only the stored results: it does not run a model, calculate confidence
intervals, or require a network connection. It works with any model that has
produced the paired metric-series format.

```python
from tools.experiment import paired_report_html

html = paired_report_html.render(paired_record, title='My comparison')
with open('comparison.html', 'w', encoding='utf-8') as stream:
    stream.write(html)
```

CLI: `python -m tools.experiment.paired_report_html < request.json > report.html`,
where the JSON request contains `record` and an optional `title`.

The interactive report provides metric and seed selectors; a tick slider,
previous/next controls and three playback speeds; baseline/treatment and
difference charts; complete-pair summary cards; a tick-specific table with
sorting, filtering, seed search and per-seed selection; and downloads of shown
rows as CSV and the full original record as JSON. Charts use actual tick spacing,
including u64 ticks larger than JavaScript's exact integer range. Values on
charts and in the table are rounded for display; downloaded data retains the
underlying numeric values. Spreadsheet software can round large numeric seed
IDs, so import the CSV seed column as text.

Mean summaries use only complete baseline/treatment pairs at each tick. Missing
pairs are counted separately and appear as gaps in individual-seed trajectories.
A change in the set of complete pairs can change a mean even when individual
trajectories do not change. The table filter and CSV export apply to the
selected tick and metric, not the entire experiment. The source JSON download
contains the complete original paired record, including every stored value;
review it before sharing the report. The HTML also embeds that complete record.

The original record is verified during generation. Its digest detects changes
to that record but does not authenticate its source, and this HTML does not
verify itself after generation. No confidence interval, significance test,
individual decision trace or actual model replay is provided. Any statistical
interpretation depends on how conditions and seeds were selected.

Reports are capped at 5,000 ticks, 2,000 seeds and 200,000 tick/seed/metric
cells; very large HTML files can still be slow in a browser. Modern browsers
with JavaScript and `BigInt` support are required. The file is an experiment
tool run from the repository, not part of the installed Python wheel API.
