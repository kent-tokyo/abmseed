# abmseed documentation / ドキュメント一覧

[English quick start](../README.md) · [日本語の利用手順](../README_ja.md)

## Working with models / モデルを動かす

| Task / 目的 | Start here / 手順 |
| --- | --- |
| Compare two thresholds / 転居の基準を変えて結果を比べる | [Rust](../README.md#run-an-experiment) · [日本語](../README_ja.md#まず実験を動かす) |
| Inspect the first decision that changed / 最初に判断が分かれた個体を探す | [Replay](../README.md#paired-comparisons-and-replay) · [日本語](../README_ja.md#対比較と実験の再生) |
| Resume or branch a run / 途中から再開・分岐する | [Checkpoints](../tools/experiment/checkpoint-guide.md) · [日本語](../README_ja.md#分居モデルを途中から再開する) |
| Find paths and components / 経路と連結成分を調べる | [Python and WebAssembly](graph-traversal.md) · [Network snapshots](../tools/experiment/network-snapshot-guide.md) |
| Define a model / 独自モデルを実装する | [Rust](../README.md#custom-rust-models) · [Python](../tools/experiment/custom-model-batch-guide.md) · [JavaScript](../examples/web/majority_grid.mjs) |

## Experiment workflows / 実験と分析

The [experiment guide index](../tools/experiment/README.md#choose-a-guide) covers all workflows. Run the Python tools from the repository root after installing the wheel.

実験ツールはリポジトリに含まれます。wheelを導入し、リポジトリのルートで実行してください。

- [分居・富の交換・市場・群れ・群集モデルの実験](../tools/experiment/README.md)
- [ネットワークの生成・解析と介入](../tools/experiment/README.md#build-and-analyze-networks)
- [実験計画と感度分析](../tools/experiment/README.md#design-experiments-and-measure-sensitivity)
- [観測データへの当てはめと予測の検証](../tools/experiment/README.md#fit-models-and-validate-predictions)
- [時系列の比較・不確実性の評価・HTMLレポート](../tools/experiment/README.md#analyze-and-report-results)
- [実験の保存と再現性の確認](../tools/experiment/README.md#archive-and-verify-experiments)

## Evidence and design history / 検証結果と設計の経緯

These documents are in Japanese. Measurements describe the recorded workloads and environments. The original plans include proposed APIs and targets.

| 資料 | 読みどころ |
| --- | --- |
| [性能計測と生データ](measurements.md) | 同期更新、離散イベント、複数試行の計測条件と結果の一致範囲 |
| [利用検証の手順](evaluation-protocol.md) | 開発者が照合した結果と、実施していない参加者調査の区別 |
| [12週間の開発計画案](competitive-roadmap.md) | 初期実装を基準にした比較方法、目標値と当時の進捗 |
| [当初の設計案](abm-plan.md) | モデルの更新規則、乱数、再現性に関する設計意図 |
