# 大規模モデル（v0.5）

2026年12月16日追加。組み込みモデルの上限を 2²⁶ = 67,108,864 セル・個体（8192 × 8192 の格子）に引き上げ、Voter・Ising・Random Walk・Exchange の1ステップを複数スレッドで実行できるようにした。

## 変更点

| 項目 | 内容 |
| --- | --- |
| 上限 | Schelling・Voter・Ising・Percolation の格子、Random Walk の歩行者数、Exchange の人数を 2²² から 2²⁶ に拡大（`abmseed_models::MAX_CELLS`）。Rust と Python が対象 |
| WebAssembly | ブラウザは1モジュールのメモリに上限があるため、2²²（`WASM_MAX_CELLS`、2048 × 2048）のままとし、超えると `at most 4194304 cells or agents in WebAssembly` を返す |
| 並列化 | `parallel` 機能（Python の wheel は有効）では、65,536 セル・個体以上の Voter・Ising・Random Walk・Exchange の1ステップを rayon のスレッドで実行する。Schelling は `set_parallel(true)` で有効にし、2¹⁹ = 524,288 セル以上で並列になる |
| 結果の同一性 | 各個体の乱数は seed・時刻・ID だけで決まり、スレッドや処理順に依らない。並列版は独立に書いた直列の参照遷移と毎ステップ一致する（`tests/scale.rs`。CI は機能の有無の両方で実行） |

Ising の並列版は半掃引ごとに行単位で計算する。同じ色のサイトは反対の色のサイトだけを読むので、直列の掃引と同じ結果になる。このため格子と同じ大きさの作業領域を1つ追加で使う。Exchange は受取人の抽選だけを並列にし、集計は直列で行う。

下表は1ステップの高速化（2026年12月24日、[performance.md](performance.md)）の後、2026年12月25日に `840da47` で計測し直した値である。高速化前の値は [2026-12-16 の生データ](benchmarks/2026-12-16-scale.jsonl)に残す。

## 計測

`scripts/scale-benchmark.sh 4` で計測した（生データ: [scale.jsonl](benchmarks/2026-12-25/scale.jsonl)）。各モデルを別プロセスで作り、10ステップ（8192² は3ステップ）の平均を1ステップの時間とした。スレッド数は `RAYON_NUM_THREADS` で固定した。ピークRSSは `/proc/self/status` の `VmHWM`。

環境: クラウド上の Linux コンテナ（Intel Xeon 2.30GHz、4 vCPU）、rustc 1.100.1、`--release --features parallel`。共有環境での各条件1回の計測なので、数十%のばらつきを含む参考値である。

| モデル | セル・個体数 | 1ステップ（1スレッド） | 1ステップ（4スレッド） | 速度比 | ピークRSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Voter | 1024² = 1,048,576 | 3.3 ms | 1.1 ms | 2.9倍 | 5 MiB |
| Voter | 2048² = 4,194,304 | 13.8 ms | 5.5 ms | 2.5倍 | 10 MiB |
| Voter | 4096² = 16,777,216 | 54.6 ms | 19.9 ms | 2.7倍 | 35 MiB |
| Voter | 8192² = 67,108,864 | 217.4 ms | 82.8 ms | 2.6倍 | 131 MiB |
| Ising | 1024² = 1,048,576 | 3.4 ms | 1.7 ms | 2.0倍 | 5 MiB |
| Ising | 2048² = 4,194,304 | 14.3 ms | 5.2 ms | 2.8倍 | 11 MiB |
| Ising | 4096² = 16,777,216 | 54.2 ms | 24.1 ms | 2.3倍 | 35 MiB |
| Ising | 8192² = 67,108,864 | 292.7 ms | 79.7 ms | 3.7倍 | 131 MiB |
| Random Walk（2次元） | 1024² = 1,048,576 | 5.1 ms | 4.2 ms | 1.2倍 | 19 MiB |
| Random Walk（2次元） | 2048² = 4,194,304 | 25.5 ms | 18.6 ms | 1.4倍 | 67 MiB |
| Random Walk（2次元） | 4096² = 16,777,216 | 112.3 ms | 73.0 ms | 1.5倍 | 259 MiB |
| Random Walk（2次元） | 8192² = 67,108,864 | 484.5 ms | 599.9 ms | 0.8倍 | 1,027 MiB |
| Exchange | 1024² = 1,048,576 | 13.5 ms | 6.2 ms | 2.2倍 | 23 MiB |
| Exchange | 2048² = 4,194,304 | 73.8 ms | 49.9 ms | 1.5倍 | 83 MiB |
| Exchange | 4096² = 16,777,216 | 371.9 ms | 277.6 ms | 1.3倍 | 323 MiB |
| Exchange | 8192² = 67,108,864 | 1,597.8 ms | 1,519.1 ms | 1.1倍 | 1,283 MiB |
| Schelling | 1024² = 1,048,576 | 21.8 ms | 15.3 ms | 1.4倍 | 18 MiB |
| Schelling | 2048² = 4,194,304 | 107.0 ms | 71.2 ms | 1.5倍 | 63 MiB |
| Schelling | 4096² = 16,777,216 | 644.3 ms | 322.6 ms | 2.0倍 | 244 MiB |
| Schelling | 8192² = 67,108,864 | 1,252.5 ms | 618.1 ms | 2.0倍 | 1,005 MiB |

- 1セルあたりのメモリは Voter・Ising が約2バイト（現状態と次状態）、Schelling が約15バイト、Random Walk（2次元）が16バイト、Exchange が約20バイト。8192² の最大構成でも Exchange の 1.3 GiB に収まる
- 4スレッドで Voter・Ising は2.0〜3.7倍、Schelling は1.4〜2.0倍速くなった。Exchange は集計が直列のため1.1〜2.2倍に留まる
- Random Walk は1.2〜1.5倍で、8192² は4スレッドの方が遅かった（[追加の3回](benchmarks/2026-12-25/scale-random-walk-8192-repeat.jsonl)でも同じ傾向）。原因は初回のメモリ割り当てで、12月26日に直した。改善後の値は [performance.md](performance.md#4スレッドが直列より遅い条件の改善2026年12月26日) を参照
- 8192² の Voter の作成（初期意見の Fisher-Yates 並べ替え）は約3秒かかる。並べ替えは直列のまま

## 検証していない範囲

- 2²⁶ を超える規模（個体IDが `u32` のため、さらに上げるには型の変更が必要）
- 複数マシンでの分散実行（MPI）と GPU
- 専用機での反復計測（[measurements.md](measurements.md) の手順）による速度比の信頼区間
