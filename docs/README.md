# Documentation index / ドキュメント索引

Package overview and quick start: [README](../README.md) · [日本語](../README_ja.md).
"EN" marks documents written in English, "日" documents written in Japanese.

## Guides / 使い方

| Document | Contents | Lang |
| --- | --- | --- |
| [models.md](models.md) | Built-in models with Python snippets | EN |
| [comparison.md](comparison.md) | abmseed compared with Mesa, Agents.jl, NetLogo and krABMaga | EN |
| [benchmarks.md](benchmarks.md) | Measured speed: summary in English | EN |
| [guides/schelling-python.md](guides/schelling-python.md) | Schelling segregation model in Python | EN |
| [guides/sensitivity-analysis.md](guides/sensitivity-analysis.md) | Sensitivity analysis with Morris and Sobol | EN |
| [guides/calibration-abc.md](guides/calibration-abc.md) | Calibration with ABC-SMC | EN |
| [feature-matrix.md](feature-matrix.md) | Which features are available from Rust, Python and Wasm, and in which package | EN |
| [mesa-migration.md](mesa-migration.md) | Porting a Mesa model to abmseed | EN |
| [stability.md](stability.md) | Versioning, reproducibility, compatibility and citation | EN |
| [visualization.md](visualization.md) | Plots and animations with `abmseed.plot` | EN |
| [../examples/tutorials](../examples/tutorials/README.md) | Jupyter tutorials | EN |
| [../examples/research](../examples/research/README.md) | Repeated games and a paired experiment | EN |

## Models / モデル

| Document | Contents | Lang |
| --- | --- | --- |
| [model-specifications.md](model-specifications.md) | 組み込みモデルの前提、状態、更新式、性質 | 日 |
| [market-engine.md](market-engine.md) | 汎用市場エンジン `abmseed-market` の設計 | 日 |
| [housing-model.md](housing-model.md) | 住宅市場サンプルモデル `abmseed-housing` | 日 |

## Calibration and sensitivity / 較正と感度分析

| Document | Contents | Lang |
| --- | --- | --- |
| [calibration.md](calibration.md) | Morris、Sobol、ABC-SMC、較正 | 日 |
| [accuracy.md](accuracy.md) | 正解が分かる問題での推定精度 | 日 |
| [regression.md](regression.md) | 実験結果の回帰分析、固定効果、ロジット、偏相関（`abmseed.regression`） | 日 |

## Python analysis modules

| Document | Module |
| --- | --- |
| [python-bulk.md](python-bulk.md) | `abmseed.bulk` |
| [python-regression.md](python-regression.md) | `abmseed.regression` |
| [python-agent-registry.md](python-agent-registry.md) | `abmseed.agents` |
| [python-parameter-design.md](python-parameter-design.md) | `abmseed.design` |
| [python-result-tables.md](python-result-tables.md) | `abmseed.table` |
| [python-timeseries.md](python-timeseries.md) | `abmseed.timeseries` |
| [python-inequality.md](python-inequality.md) | `abmseed.inequality` |
| [python-diversity.md](python-diversity.md) | `abmseed.diversity` |
| [python-geometry2d.md](python-geometry2d.md) | `abmseed.geometry2d` |
| [social-mixing.md](social-mixing.md) | `abmseed.mixing` |
| [binary-bayes.md](binary-bayes.md) | `abmseed.binary_bayes` |
| [weighted-samples.md](weighted-samples.md) | `abmseed.weighted_sample` |
| [graph-traversal.md](graph-traversal.md) | Graph traversal (Python and Wasm) |

Repository-only experiment tools (not in the wheel) have their own index:
[tools/experiment](../tools/experiment/README.md).

## Performance / 性能

| Document | Contents | Lang |
| --- | --- | --- |
| [measurements.md](measurements.md) | 最新のベンチマークと他ライブラリとの比較 | 日 |
| [scale.md](scale.md) | 8192 × 8192 までの大規模モデル | 日 |
| [performance.md](performance.md) | 1ステップ高速化（2026-12-24）の前後比較 | 日 |
| [benchmarks/2026-12-12.md](benchmarks/2026-12-12.md) | 初回の計測（過去の記録） | 日 |

## Verification / 検証

| Document | Contents | Lang |
| --- | --- | --- |
| [verification-catalog.md](verification-catalog.md) | モデルごとに何を確かめ、何を確かめていないか | 日 |
| [../formal](../formal/README.md) | Lean proofs and TLA+ specs | 日 |

## Development / 開発

| Document | Contents | Lang |
| --- | --- | --- |
| [releasing.md](releasing.md) | Release and publishing steps | EN |
| [../SECURITY.md](../SECURITY.md) | Reporting vulnerabilities | EN |

## Records / 過去の計画

Kept for history. They do not describe the current API.
当時の記録で、現行の仕様ではありません。

| Document | Contents |
| --- | --- |
| [abm-plan.md](abm-plan.md) | 当初の開発計画 |
| [competitive-roadmap.md](competitive-roadmap.md) | 競合比較とロードマップ |
| [evaluation-protocol.md](evaluation-protocol.md) | 利用者比較の手順（計画から除外） |
