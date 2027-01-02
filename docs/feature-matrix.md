# Features by language

Which abmseed features are available from Rust, Python and WebAssembly, and
which package provides them. All three run the same Rust code, so a feature
available in more than one place gives identical results for the same seed.

The Rust column names the crate that holds each feature. The umbrella crate
`abmseed` re-exports them: `abmseed-core` at its root, the others as
`abmseed::models`, `market`, `calibration` and `housing` behind Cargo features of
the same names.

| | Rust (crates.io) | Python (`pip install abmseed`) | Wasm (`npm install abmseed-wasm`) |
| --- | --- | --- | --- |
| Deterministic random draws (`draw`, `sample`, batches) | `abmseed-core` | `random_draw`, `random_draws`, `random_sample`, `random_samples` | same names |
| Bulk array operations, neighbor search and sampling for Python models | `abmseed-py` | `abmseed.bulk` ([guide](python-bulk.md)) | no |
| Schelling, Flock, Crowd | `abmseed-models` | `Schelling`, `Flock`, `Crowd` | same classes |
| Voter, Ising, RandomWalk, Percolation | `abmseed-models` | `Voter`, `Ising`, `RandomWalk`, `Percolation` | same classes |
| Langton's ant (multiple ants, `RL`-style rules) | `abmseed-models` | `LangtonsAnt` | same class |
| Langton's ant on the unbounded plane | `abmseed-models` | `UnboundedAnt` | same class |
| Two-state cellular automata (Life and other `B/S` rules) | `abmseed-models` | `CellularAutomaton` | same class |
| Headings, boundary conditions, sparse grid, scalar field, trajectory and cycle detection | `abmseed-core` | — | — |
| Ant foraging with pheromone, Nagel-Schreckenberg traffic | `abmseed-models` | `AntForaging`, `Traffic` | same classes |
| Sugarscape with tax, Minority Game, evolutionary two-strategy game | `abmseed-models` | `Sugarscape`, `MinorityGame`, `EvolutionaryGame` | same classes |
| Sandpile, SIR/SIRS epidemic, preferential-attachment network | `abmseed-models` | `Sandpile`, `Epidemic`, `PreferentialAttachment` | same classes |
| Axelrod culture, Deffuant bounded confidence, Granovetter threshold cascade | `abmseed-models` | `CulturalDissemination`, `BoundedConfidence`, `ThresholdCascade` | same classes |
| Zero-intelligence double auction, Kirman herding, Nowak-May spatial dilemma | `abmseed-models` | `DoubleAuction`, `Herding`, `SpatialDilemma` | same classes |
| Exchange economy, posted-price market | `abmseed-models` | `Exchange`, `exchange`, `exchange_batch`, `Market`, `market` | `Exchange`, `exchange`, `Market`, `market` |
| Multi-threaded steps for large grids | `abmseed-models` feature `parallel` | built in | single-threaded |
| Largest grid | 2²⁶ cells (8192²) | 2²⁶ cells | 2²² cells (2048²) |
| Event queue, grids, graphs, continuous space | `abmseed-core` | `EventQueue`, `PeriodicGrid`, `Graph`, `DirectedGraph`, `PeriodicSpace2D` | same classes |
| Statistics (online moments, quantiles, errors, bootstrap, correlation) | `abmseed-core` | `OnlineStatistics`, `quantiles`, `error_metrics`, `paired_bootstrap`, `mean_t_interval`, `paired_t_interval`, … | same names (no `bootstrap_mean`) |
| Inequality and poverty measures | `abmseed-core` (`inequality`) | `abmseed.inequality` | — |
| Diversity and composition measures | `abmseed-core` (`diversity`) | `abmseed.diversity` | — |
| Time-series transforms, rolling windows, autocorrelation | `abmseed-core` (`timeseries`) | `abmseed.timeseries` | — |
| Parameter grids and one-at-a-time designs | `abmseed-core` | `ParameterGrid`, `OneAtATime`, `grid_search`, `rank_grid` | same names |
| Parallel Schelling sweeps | `abmseed-models` | `schelling_sweep` | — |
| Run records and replay envelopes | `abmseed-models` | `create_record`, `replay_record`, `create_envelope`, `replay_envelope`, `compare` | same names |
| Experiments with custom Python models, pandas/Polars/Arrow tables | — | `abmseed.experiment`, `abmseed.table`, `abmseed.design` | — |
| Repeated games and tournaments | `abmseed-games` (not published) | `abmseed.games` | — |
| Plots and animations | — | `abmseed.plot` (`abmseed[plot]`) | demo page |
| General market engine (search and matching, pricing, loans, scenarios) | `abmseed-market` | through `abmseed.housing` | — |
| Morris screening, Sobol indices | `abmseed-calibration` | `abmseed.calibration.morris`, `sobol`, `sobol_design`, `sobol_from_outputs` (`sampling="sobol"` for scrambled Sobol points) | — |
| ABC-SMC posterior sampling, regression adjustment | `abmseed-calibration` | `abmseed.calibration.abc_smc`, `regression_adjust` | — |
| Regression, fixed effects, logit, partial (rank) correlation | `abmseed-calibration` | `abmseed.regression` ([guide](regression.md), Japanese) | — |
| Calibration (Latin hypercube + pattern search or evolution strategy), target series and loss | `abmseed-calibration` | `abmseed.calibration.calibrate`, `latin_hypercube`, `target_loss`, `targets_from_csv` | — |
| Housing-market model | `abmseed-housing` | `abmseed.housing.HousingMarket`, `simulate`, `configure`, `scenario` | interactive page in the release (`abmseed-housing-demo.html`); not in the npm package |
| MLIT transaction-price CSV import | `abmseed-housing::calibration::mlit` | `abmseed.housing.mlit_targets` | — |

Notes:

- In Python, models passed to `abmseed.calibration` are ordinary callables.
  They are evaluated on worker threads; a model that runs abmseed simulations
  (which release the GIL) runs in parallel, and results never depend on the
  number of threads. Pass `threads=1` for code that is not thread safe.
- The housing model's defaults are illustrative. It has not been validated
  against real market data.
- `scripts/check-binding-api.py` checks that the Python and Wasm class and
  function names stay in step.
