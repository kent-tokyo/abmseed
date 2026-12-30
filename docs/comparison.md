# Mesa alternatives: abmseed, Agents.jl, NetLogo and krABMaga compared

Which agent-based modeling (ABM) library should you use? In short: **Mesa** if you write models in Python and want a large ecosystem and interactive visualization, **Agents.jl** if you work in Julia, **NetLogo** for teaching or for modeling without a general-purpose language, **krABMaga** for Rust with distributed model exploration, and **abmseed** if you need the same seed to give the same result in Rust, Python and the browser, or paired experiments on built-in models.

This page covers only what we could check: the projects' own documentation (read on 2026-12-30) and the measurements in [benchmarks.md](benchmarks.md) (2026-12-25, abmseed `840da47`).

## At a glance

| | abmseed | [Mesa](https://mesa.readthedocs.io/stable/overview.html) | [Agents.jl](https://juliadynamics.github.io/Agents.jl/dev/) | [NetLogo](https://docs.netlogo.org/whatis) | [krABMaga](https://docs.rs/crate/krabmaga/latest) |
| --- | --- | --- | --- | --- | --- |
| Language you write models in | Rust or Python | Python | Julia | NetLogo | Rust |
| Runs from | Rust, Python, WebAssembly (same results for the same seed) | Python | Julia | Desktop application (Java virtual machine) and command line | Rust; WebAssembly visualization |
| Visualization | `abmseed.plot` (matplotlib) and browser demos | SolaraViz, interactive in the browser | Makie-based plots, video and interactive apps | Built-in interactive views and plots | Bevy-based |
| Data collection and sweeps | `abmseed.experiment`, paired comparisons with bootstrap intervals, Sobol, Morris, ABC-SMC | `DataCollector`, `batch_run` | Collection into a `DataFrame`, batch and distributed runs | BehaviorSpace, including parallel runs | Model exploration, including genetic search and MPI distribution |
| License | MIT or Apache-2.0 | Apache-2.0 | MIT | GPL-2.0 or later (commercial licenses available) | MIT |

## Choose abmseed when

- You need paired experiments: two conditions on the same seeds, with the difference summarized by a bootstrap interval.
- You want results that do not depend on the order in which agents are visited. Random draws are keyed by `(seed, tick, agent, stream)`.
- You want one model to give identical results in native Rust, Python and the browser.
- Your model is one of the [built-in models](models.md) and speed matters.

## Choose something else when

- You want the largest ecosystem, example collection and interactive visualization in Python: choose Mesa.
- You work in Julia, or need map-based (OpenStreetMap) spaces: look at Agents.jl.
- You teach modeling or prefer an environment with its own language and interface: look at NetLogo.
- You want distributed model exploration over MPI or a game-engine visualization in Rust: look at krABMaga.
- You need a stable API. abmseed is still changing.
- You need a validated model for real-world forecasting. The built-in models are for study and experiments.

A custom model written in Python runs at Python speed unless it uses the array operations in [`abmseed.bulk`](python-bulk.md). The speed figures below apply to built-in Rust models.

## Measured speed

4 vCPU Linux cloud container, Schelling segregation with identical synchronous update rules, checked to give the same grid at every step. These results do not carry over to other models.

| Condition | abmseed | Compared with |
| --- | ---: | ---: |
| 256×256, 100 steps, serial (median of 10) | 31.3 ms | 487 ms, krABMaga 0.6.2 on its own grid |
| 32×32, 20 runs, 4 parallel (median of 10) | 5.5 ms | 567 ms, Mesa 3.5.3 |
| 256×256, 200 runs, 4 parallel (single sample) | 1.66 s | 978 s, Mesa 3.5.3 (4 processes) |
| 256×256, 200 runs, 4 threads (median of 10) | 1.63 s | 19.7 s, NumPy |

Agents.jl and NetLogo were not measured in this run. See [benchmarks.md](benchmarks.md) for the method, raw data and commands to reproduce them.

## Porting a Mesa model

The [Mesa migration guide](mesa-migration.md) maps Mesa's API to abmseed and ports one model step by step.
