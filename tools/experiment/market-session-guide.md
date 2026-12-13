# Replayable market sessions

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.market_session` adds an auditable Python experiment workflow
around the native `abmseed.Market`. Install an abmseed Python wheel first, then
run from the repository root. This is a research tool in the repository, not a
claim that the commands are bundled in the published wheel.

```python
from tools.experiment import market_session as session

start = session.create(buyers=100, initial_stock=20, seed=42)
prefix = session.advance(start, 100)
control = session.advance(prefix, 200)
intervention = session.restock(prefix, time=int(session.inspect(prefix)['final']['time']), quantity=50)
intervention = session.leave(intervention, buyer=0)
intervention = session.advance(intervention, 200)
print(session.compare(control, intervention))
session.save('intervention.json', intervention)
resumed = session.resume_file('intervention.json', 100)
```

Operations never mutate their input record. Create sessions; inspect and verify
them; schedule restocks; cancel buyers; advance a chosen number of events or a
single event; save, load and resume files; compare branches; inspect actions and
all events; filter purchases, restocks, successful or missed sales and individual
buyers; calculate stock, supply, sales and missed-sale series; calculate event
intervals; summarize fulfillment; and export events as CSV. CLI operations expose
the same functions via `python -m tools.experiment.market_session OPERATION`,
reading one JSON value on stdin and writing JSON to stdout (CSV for `events-csv`).
For example, `create` accepts `{"buyers": 4, "initial_stock": 2, "seed": 10}`;
`advance` accepts `{"record": <session>, "limit": 10}`.

A session stores initial conditions, each action, each observed event, final
statistics, the abmseed package version and a SHA-256 digest. Seed, times,
counters and sequences are decimal strings so JSON consumers retain u64
precision. Loading or extending a session verifies its digest and **replays all
actions** against the installed native model, checking every result and final
statistics. A mismatched package version is rejected. A digest is not a signature:
it does not authenticate the producer. A package version cannot establish the
identity of an unversioned local build; preserve the exact wheel or commit with
the session for reproducibility.

Replay time and storage grow with history, and each operation performs a fresh
replay. This is not a constant-time native snapshot; large experiments should use
it selectively. A branch is a new session created by applying different actions
to the same saved prefix. Branch comparison reports final counter differences,
including time; it does not perform statistical inference and branches with
different clocks or event counts need careful interpretation. `advance` reports
`exhausted` only if it probes an empty queue before reaching its limit.

`save` writes a complete temporary file in the destination directory and then
atomically links it into place, refusing to replace an existing path unless
`overwrite=True`. Resume atomically replaces the file after successful replay and
advance. These operations assume one writer; there is no concurrent update lock
or directory fsync guarantee against power loss. Never load untrusted, huge
session files without resource limits: verification replays their whole history.
