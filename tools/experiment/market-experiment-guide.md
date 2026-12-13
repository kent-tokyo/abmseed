# Replayable market experiments

[Experiment guides](README.md#choose-a-guide) · [Python setup](../../README.md#python)

`tools.experiment.market_experiment` runs the native stateful market model with explicit buyers, initial inventory, a seed, scheduled restocks, and buyers who depart before processing begins. It records every event and reconciles the event ledger with native model statistics and the inventory conservation identity. It requires an installed `abmseed` package.

The workflow provides these operations:

1. `run`: execute an event-limited market scenario.
2. `check`: replay and validate an experiment.
3. `batch`: run the same scenario over distinct seeds.
4. `check_batch`: replay and validate a batch.
5. `paired_comparison`: compare matching seeds across scenarios.
6. `summary`: report final totals and sale/miss rates.
7. `events`: list all events in processing order.
8. `buy_events`: list purchase attempts.
9. `restock_events`: list replenishment events.
10. `sold_events`: list successful purchase attempts.
11. `missed_events`: list purchase attempts with no stock.
12. `buyer_events`: inspect one buyer's attempts.
13. `buyer_summary`: summarize attempts and departures by buyer.
14. `timeline`: report cumulative outcomes after each event.
15. `stock_series`: report inventory after each event.
16. `supply_series`: report cumulative replenishment.
17. `sales_series`: report cumulative sales.
18. `missed_series`: report cumulative missed purchases.
19. `event_gaps`: report time gaps between consecutive events.
20. `inventory_extrema`: report minimum and maximum inventory, including the initial state.
21. `batch_summary`: report per-seed totals and mean sales/misses.
22. `write_events`: export the event ledger as CSV.
23. `write_batch`: export per-seed totals as CSV.

An experiment specification has exactly these fields:

```json
{
  "buyers": 5,
  "initial_stock": 2,
  "seed": 17,
  "max_events": 30,
  "restocks": [{"time": "2", "quantity": 3}, {"time": "15", "quantity": 4}],
  "departures": [4]
}
```

Restocks are scheduled before processing and preserve input order at identical times. The native model processes a restock before a purchase at the same time. Departures are unique buyer IDs cancelled before the first event; this tool does not schedule departures during a run. `max_events` counts both restock and purchase events. `end_reason` is `exhausted` only if an empty queue is encountered before reaching the limit; `limit` includes the case where the queue becomes empty exactly at the limit.

Event times, cumulative stock and supplied quantities are decimal strings to preserve u64 precision in JSON. Each purchase has `sold` or `missed` outcome and each event reports stock after processing. The engine's totals must satisfy `final stock + sold = initial stock + supplied`. A digest detects changes but does not authenticate the experiment or executable.

CLI examples:

```sh
python -m tools.experiment.market_experiment run < scenario.json > run.json
python -m tools.experiment.market_experiment check < run.json > checked.json
python -m tools.experiment.market_experiment summary < run.json
python -m tools.experiment.market_experiment timeline < run.json
python -m tools.experiment.market_experiment events-csv < run.json > events.csv
# {"record": <run envelope>, "buyer": 0}
python -m tools.experiment.market_experiment buyer < buyer-request.json
# {"template": <scenario without seed>, "seeds": [17, 18, 19]}
python -m tools.experiment.market_experiment batch < batch-request.json > batch.json
python -m tools.experiment.market_experiment batch-csv < batch.json > batch.csv
# {"baseline": <batch envelope>, "treatment": <batch envelope>}
python -m tools.experiment.market_experiment pair < comparison.json
```

The other CLI commands are `events`, `buys`, `restocks`, `sold`, `missed`, `buyers`, `stock`, `supply`, `sales`, `missed-series`, `gaps`, `extrema`, `check-batch`, and `batch-summary`.

Paired batches require the same seed order, buyer count and event budget. They may differ in inventory, restocks and initial departures. Since restocks also consume the event budget, the two runs can stop at different simulated times; inspect `time_delta` and processed counts when interpreting differences. Means are descriptive and do not establish statistical significance or fit to real markets.

Every query replays the recorded simulation before returning results. All events and batch runs are held in memory, so storage and replay cost grow with the number of processed events and seeds. Use bounded event limits and avoid sharing records containing sensitive scenario information.
