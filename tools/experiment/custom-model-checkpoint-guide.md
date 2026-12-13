# Checkpoint and branch a custom Python model

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.custom_model_checkpoint` stores per-tick states for a trusted
Python model, resumes it, and branches from a recorded tick. It runs as a
repository experiment tool and is not included in the installed wheel API.

A factory receives `(parameters, seed)` and returns an object implementing:

- `step()`: advance exactly one tick.
- `metrics()`: return a nonempty mapping of metric names to finite numbers or `None`.
- `dump_state()`: return JSON-compatible state.
- `load_state(state)`: restore that state into the instance.

The state must contain **all** information needed to continue, including RNG
state, agent IDs, queues and the model's own clock when relevant. For example,
Python's `random.Random.getstate()` contains tuples and must be encoded as JSON
arrays and restored to tuples. The tool cannot detect an omitted RNG state when
it happens not to affect a short check. A caller-supplied `revision` identifies
the model but is not proof of its source. Save code, dependencies and engine
version separately.

```python
from tools.experiment import custom_model_checkpoint as checkpoint

# Counter implements the four methods above.
spec = {'model': 'counter', 'revision': 'v1', 'seed': 7,
        'parameters': {'increment': 1}}
start = checkpoint.create(Counter, spec)
run = checkpoint.advance(Counter, start, 100)
checkpoint.save('run.json', run)
continued = checkpoint.resume_file(Counter, 'run.json', 50)
checkpoint.replay(Counter, continued)
forked = checkpoint.branch(Counter, continued, tick=100,
                           parameters={'increment': 2})
alternative = checkpoint.advance(Counter, forked, 50)
print(checkpoint.compare(continued, alternative))
```

`create` records tick zero after constructing the model. `advance` restores the
last stored state, checks that both state and metrics round-trip, and records
one frame after every `step`. It checks the existing record's digest and schema,
but does **not** re-run its prior history. `replay` explicitly reconstructs a
root from its factory and checks each stored state and metric. For a branch,
replay restores the branch's first state and checks its continuation; it does
not verify the parent record. Replay and advance require the recorded Python
implementation and version. They execute trusted model callbacks in-process and
may repeat side effects; never run untrusted factories.

`fork` starts a new record at a selected tick with unchanged parameters.
`branch` loads that selected state into a model built with new parameters and
recomputes metrics at the branch tick. A model must itself support loading the
old state under the new parameters; the tool rejects a changed restored state.
Each branch stores the source record's digest and tick as a parent reference,
not the parent itself. That reference is not independently authenticated or
verified against a parent file. Digests detect modification, not authorship.

Available operations include `create`, `inspect`, `replay`, `advance`, `fork`,
`branch`, `frames`, `current`, `frame_at`, `ticks`, `states`, `metric_names`,
`series`, `changes`, `first_change`, `last_change`, `summary`, `compare`,
`first_difference`, `save`, `load`, `resume_file`, `write_csv`, and
`write_jsonl`. `compare` requires the same model, revision, seed, final tick,
and metric names; it permits different parameters. It reports right minus left
at the final tick. `first_difference` compares state and metrics only at shared
ticks and rejects records with no overlap; `None` means no difference was found
in the overlap, not that complete histories are identical. Missing metrics
produce a null numeric difference.

`save` writes a complete temporary file in the destination directory and links
it into place without replacing an existing path by default. `resume_file`
replaces the file only after successful restoration and advancement. Use one
writer per file: there is no concurrent update lock or directory fsync
power-loss guarantee. The record is capped at 10,001 frames and 10 MB of
canonical payload. Each frame includes a full state, so storage, replay and
verification costs grow with history. Individual callback runtime and memory
are not bounded.

The CLI reads JSON requests and supports read-only inspection and export plus
`fork` and `load`: `python -m tools.experiment.custom_model_checkpoint series`
accepts `{"record": <record>, "metric": "value"}`. `csv` and `jsonl` export
metrics and complete frames respectively. The CLI does not import model
factories; creation, advancement, branching with new parameters, and replay
are Python-only. `jsonl` includes state and should be handled accordingly.
