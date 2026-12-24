# 大規模モデル（v0.5）

2026年12月16日追加。組み込みモデルの上限を 2²⁶ = 67,108,864 セル・個体（8192 × 8192 の格子）に引き上げ、Voter・Ising・Random Walk・Exchange の1ステップを複数スレッドで実行できるようにした。

## 変更点

| 項目 | 内容 |
| --- | --- |
| 上限 | Schelling・Voter・Ising・Percolation の格子、Random Walk の歩行者数、Exchange の人数を 2²² から 2²⁶ に拡大（`abmseed_models::MAX_CELLS`）。Rust と Python が対象 |
| WebAssembly | ブラウザは1モジュールのメモリに上限があるため、2²²（`WASM_MAX_CELLS`、2048 × 2048）のままとし、超えると `at most 4194304 cells or agents in WebAssembly` を返す |
| 並列化 | `parallel` 機能（Python の wheel は有効）では、65,536 セル・個体以上の Voter・Ising・Random Walk・Exchange の1ステップを rayon のスレッドで実行する。Schelling は従来どおり `set_parallel(true)` で有効にする |
| 結果の同一性 | 各個体の乱数は seed・時刻・ID だけで決まり、スレッドや処理順に依らない。並列版は独立に書いた直列の参照遷移と毎ステップ一致する（`tests/scale.rs`。CI は機能の有無の両方で実行） |

Ising の並列版は半掃引ごとに行単位で計算する。同じ色のサイトは反対の色のサイトだけを読むので、直列の掃引と同じ結果になる。このため格子と同じ大きさの作業領域を1つ追加で使う。Exchange は受取人の抽選だけを並列にし、集計は直列で行う。

その後の1ステップの高速化（2026年12月24日）は [performance.md](performance.md) にある。下表はそれ以前の計測値である。

## 計測

`scripts/scale-benchmark.sh 4 > docs/scale.jsonl` で計測した（生データ: [scale.jsonl](scale.jsonl)）。各モデルを別プロセスで作り、10ステップ（8192² は3ステップ）の平均を1ステップの時間とした。スレッド数は `RAYON_NUM_THREADS` で固定した。ピークRSSは `/proc/self/status` の `VmHWM`。

環境: クラウド上の Linux コンテナ（Intel Xeon 2.10GHz、4 vCPU）、rustc 1.97.0、`--release --features parallel`。共有環境での各条件1回の計測なので、数十%のばらつきを含む参考値である。

| モデル | セル・個体数 | 1ステップ（1スレッド） | 1ステップ（4スレッド） | 速度比 | ピークRSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Voter | 1024² = 1,048,576 | 14.3 ms | 2.9 ms | 4.9倍 | 4 MiB |
| Voter | 2048² = 4,194,304 | 56.6 ms | 14.1 ms | 4.0倍 | 10 MiB |
| Voter | 4096² = 16,777,216 | 167.4 ms | 47.2 ms | 3.5倍 | 35 MiB |
| Voter | 8192² = 67,108,864 | 960.1 ms | 203.9 ms | 4.7倍 | 130 MiB |
| Ising | 1024² = 1,048,576 | 18.5 ms | 4.8 ms | 3.9倍 | 5 MiB |
| Ising | 2048² = 4,194,304 | 56.0 ms | 18.2 ms | 3.1倍 | 11 MiB |
| Ising | 4096² = 16,777,216 | 274.5 ms | 67.1 ms | 4.1倍 | 35 MiB |
| Ising | 8192² = 67,108,864 | 898.4 ms | 234.3 ms | 3.8倍 | 131 MiB |
| Random Walk（2次元） | 1024² = 1,048,576 | 10.5 ms | 2.5 ms | 4.2倍 | 18 MiB |
| Random Walk（2次元） | 2048² = 4,194,304 | 47.6 ms | 11.8 ms | 4.1倍 | 67 MiB |
| Random Walk（2次元） | 4096² = 16,777,216 | 188.2 ms | 47.8 ms | 3.9倍 | 259 MiB |
| Random Walk（2次元） | 8192² = 67,108,864 | 862.1 ms | 201.1 ms | 4.3倍 | 1,027 MiB |
| Exchange | 1024² = 1,048,576 | 16.3 ms | 13.4 ms | 1.2倍 | 23 MiB |
| Exchange | 2048² = 4,194,304 | 110.6 ms | 72.2 ms | 1.5倍 | 83 MiB |
| Exchange | 4096² = 16,777,216 | 510.3 ms | 376.6 ms | 1.4倍 | 322 MiB |
| Exchange | 8192² = 67,108,864 | 2,250.4 ms | 1,579.7 ms | 1.4倍 | 1,283 MiB |
| Schelling | 1024² = 1,048,576 | 49.5 ms | 22.5 ms | 2.2倍 | 16 MiB |
| Schelling | 2048² = 4,194,304 | 222.5 ms | 119.9 ms | 1.9倍 | 55 MiB |
| Schelling | 4096² = 16,777,216 | 1,382.9 ms | 587.7 ms | 2.4倍 | 212 MiB |
| Schelling | 8192² = 67,108,864 | 2,904.1 ms | 1,400.6 ms | 2.1倍 | 867 MiB |

- 1セルあたりのメモリは Voter・Ising が約2バイト（現状態と次状態）、Schelling が約15バイト、Random Walk（2次元）が16バイト、Exchange が約20バイト。8192² の最大構成でも Exchange の 1.3 GiB に収まる
- 格子モデルと Random Walk は4スレッドで3〜5倍速くなった。Exchange は集計が直列のため1.2〜1.5倍に留まる。Schelling は空きセルの抽選と衝突解決が直列のため約2倍
- 8192² の Voter の作成（初期意見の Fisher-Yates 並べ替え）は約3秒かかる。並べ替えは直列のまま

## 検証していない範囲

- 2²⁶ を超える規模（個体IDが `u32` のため、さらに上げるには型の変更が必要）
- 複数マシンでの分散実行（MPI）と GPU
- 専用機での反復計測（[measurements.md](measurements.md) の手順）による速度比の信頼区間
