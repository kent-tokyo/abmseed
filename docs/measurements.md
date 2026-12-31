# ベンチマーク

2026年12月25日に、v0.3.1 の後の main（`840da47`）で計測した。過去の値は[2026-12-12 の記録](benchmarks/2026-12-12.md)にある。機種と版が違うので、過去の値と直接は比べられない。

環境: クラウド上の Linux コンテナ（Intel Xeon 2.30GHz、4 vCPU、15 GiB）、Ubuntu 24.04、rustc 1.100.1、`--release`、Python 3.13、NumPy 2.4.0、Mesa 3.5.3、mesa-frames `8abb26f`、krABMaga 0.6.2。詳細は [environment.txt](benchmarks/2026-12-25/environment.txt)。共有環境なので、値は数十%ばらつくことがある。計測は1件ずつ順番に実行した。生データは [benchmarks/2026-12-25/](benchmarks/2026-12-25/) にある。

## 要約

| 条件 | abmseed | 比較先 | 時間の比 |
| --- | ---: | ---: | ---: |
| 分居 256²・100ステップ・直列、krABMaga 独自格子 | 31.3 ms | 487 ms | 15.6倍 |
| 同、1024² | 761 ms | 23.8 s | 31倍 |
| 分居 256²・200試行・4スレッド、krABMaga | 2.00 s | 33.4 s | 16.9倍 |
| 100万件の離散イベント、krABMaga | 109 ms | 609 ms | 5.6倍 |
| 分居 256²・200試行、NumPy | 1.63 s | 19.7 s | 11.9倍 |

時間の比は比較先の時間 ÷ abmseed の時間。比較は下記の条件で同じ更新規則を実装したモデルどうしのもので、他のモデルや各ライブラリの全機能には当てはまらない。

## 分居モデル（Rust）

256²・1024²、入居率80%、閾値40%、100ステップ、seed 17。初期化から最終集計まで。ウォームアップ後5回の中央値。

| 条件 | 直列 | 4スレッド |
| --- | ---: | ---: |
| 256² | 30.7 ms | 39.3 ms |
| 1024² | 786 ms | 441 ms |
| 256²、閾値30%と40% × seed 0〜99（試行間を並列） | — | 1.96 s |
| 市場、買い手1万人、100万イベント | 141 ms | — |

この計測の後、移動を希望する個体が少ないステップでは変化した場所だけを更新するようにした。1024²・30ステップの直列で321 msから143 msになる（別の機種での計測。[移動率ごとの値](performance.md#変化した場所だけを更新する-schelling2026年12月31日)）。

256² では試行内の4スレッドが直列より遅い。この計測の後、2¹⁹ セル未満は `set_parallel(true)` でも直列で実行するようにした（[原因と改善後の値](performance.md#4スレッドが直列より遅い条件の改善2026年12月26日)）。1024² では1.8倍速い。[256²](benchmarks/2026-12-25/core-256.txt)・[1024²](benchmarks/2026-12-25/core-1024.txt)

## 組み込みモデルの1ステップ

`models` の5回の中央値。単位はマイクロ秒/ステップ。名前の数字は格子の一辺または個体数。4スレッド欄の schelling は試行内並列を有効にした値。

| モデル | 1スレッド | 4スレッド |
| --- | ---: | ---: |
| schelling-256 | 300 | 415 |
| schelling-1024 | 9,367 | 7,735 |
| voter-1024 | 4,855 | 1,527 |
| ising-1024 | 3,441 | 1,543 |
| life-periodic-1024 | 3,685 | 1,131 |
| random-walk-1024 | 6,553 | 1,648 |
| exchange-1024 | 8,349 | 8,458 |
| evolution-1024 | 12,771 | 4,571 |
| flock-1000 | 437 | 444 |
| flock-20000 | 10,373 | 4,249 |
| crowd-1000 | 187 | 192 |
| foraging-400 | 372 | 381 |
| sugarscape-400 | 4,027 | 4,263 |
| minority-10001 | 119 | 123 |
| traffic-100000 | 89 | 89 |
| market-10000 | 2,726 | 2,741 |
| housing-default | 523 | 530 |

[1スレッド](benchmarks/2026-12-25/models-t1.txt)・[4スレッド](benchmarks/2026-12-25/models-t4.txt)。高速化の内容と前後比較は [performance.md](performance.md)、8192² までの大規模計測は [scale.md](scale.md)。

## krABMaga 0.6.2 との比較

同じ更新規則と乱数を使い、盤面と統計が一致することを確認してから計時する。実行順は交互に入れ替えた。区間は同じ回の組を1万回再標本化した95%区間。

### 直列

10回の中央値。

| 実装 | 256² | 1024² |
| --- | ---: | ---: |
| abmseed | 31.3 ms | 761 ms |
| krABMaga のスケジューラーと abmseed の格子 | 384 ms | 22.4 s |
| krABMaga のスケジューラーと krABMaga の格子 | 487 ms | 23.8 s |

[256²](benchmarks/2026-12-25/krabmaga-serial-256.txt)・[1024²](benchmarks/2026-12-25/krabmaga-serial-1024.txt)・ピークRSS（256²、別プロセスで1回）は abmseed 3.2 MiB、krABMaga 10.2・10.9 MiB（[RSS](benchmarks/2026-12-25/krabmaga-rss.csv)）

### 試行内並列

krABMaga の `parallel` 機能を有効にしたビルド。この条件では krABMaga はスレッドを増やすと遅くなった。

| 条件 | スレッド | abmseed | krABMaga |
| --- | ---: | ---: | ---: |
| 256²・100ステップ（10組） | 1 | 29.6 ms | 2.03 s |
| | 2 | 30.9 ms | 8.15 s |
| | 4 | 33.2 ms | 7.27 s |
| 1024²・10ステップ（3組） | 1 | 126 ms | 7.58 s |
| | 2 | 107 ms | 20.6 s |
| | 4 | 104 ms | 24.6 s |

[256²](benchmarks/2026-12-25/krabmaga-within-256.csv)・[1024²](benchmarks/2026-12-25/krabmaga-within-1024.csv)

### 200試行

256²、閾値30%と40%、seed 0〜99、各100ステップ、試行間を4スレッドで並列化。10組の中央値は abmseed 2.00 s、krABMaga 33.4 s。組ごとの比の中央値は16.9倍（95%区間 15.4〜18.5）。[全標本](benchmarks/2026-12-25/krabmaga-batch.csv)

### 離散イベント

1時刻あたり入荷1件と注文99件、1万時刻で100万件。「次回予約」は、1万人の買い手が処理のたびに次を予約するモデル（開始前に1,000件を取消、入荷3回）。10組の中央値。

| 条件 | abmseed | krABMaga | 比（95%区間） | ピークRSS（abmseed / krABMaga） |
| --- | ---: | ---: | ---: | ---: |
| 取消なし | 109 ms | 609 ms | 5.64（5.51〜5.80） | 57.7 / 106.1 MiB |
| 495,162件を取消 | 152 ms | 617 ms | 4.10（4.01〜4.20） | 71.0 / 108.0 MiB |
| 次回予約 | 134 ms | 197 ms | 1.47（1.47〜1.48） | 3.0 / 3.2 MiB |

時間: [取消なし](benchmarks/2026-12-25/krabmaga-events-cancel0.csv)・[取消あり](benchmarks/2026-12-25/krabmaga-events-cancel50.csv)・[次回予約](benchmarks/2026-12-25/recurring-market.csv)

取消方式の試作（10万件、時刻分散、5回の中央値）では、現行の BTreeMap が取消0・10・50%で 20.4・21.8・24.6 ms、ヒープと取消済みの印が 10.9・12.4・12.6 ms だった。ヒープ方式は公開のスケジューラーに組み込んでいない。[全標本](benchmarks/2026-12-25/event-queue-prototype.csv)

## Python の比較

同じ初期盤面を渡し、途中と最終の盤面・統計の一致を確認した。モデル作成から盤面と統計の取得まで。4並列（mesa-frames では Polars の内部スレッドを1本に固定）。

| 比較先 | 条件 | 標本 | abmseed | 比較先 |
| --- | --- | ---: | ---: | ---: |
| NumPy | 256²、200試行 | 10 | 1.63 s | 19.7 s |
| Mesa | 32²、20試行 | 10 | 5.5 ms | 567 ms |
| mesa-frames | 32²、20試行 | 10 | 2.6 ms | 3.28 s |
| Mesa | 256²、200試行（4プロセス） | 1 | 1.66 s | 978 s |
| mesa-frames | 256²、200試行（4スレッド） | 1 | 1.64 s | 849 s |

32² は1試行が短く、並列化の起動時間の割合が大きいので、比は大規模な条件に当てはめられない。[NumPy](benchmarks/2026-12-25/numpy.csv)・[Mesa](benchmarks/2026-12-25/mesa-32.csv)・[mesa-frames](benchmarks/2026-12-25/mesa-frames-32.csv)・[Mesa 256²](benchmarks/2026-12-25/mesa-256.csv)・[mesa-frames 256²](benchmarks/2026-12-25/mesa-frames-256.csv)

### Python バインディングの追加時間

256²・200試行の `compare` を4スレッドで5回。Rust で JSON にするまでが1.50 s、wheel が Python の辞書を返すまでが1.63 sで、約8%長い。[Rust](benchmarks/2026-12-25/python-overhead-native.csv)・[wheel](benchmarks/2026-12-25/python-overhead-wheel.csv)

同じ処理を Rust の段階別に測ると、1・2・4スレッドで5.91・2.97・1.49 s（区間計算は約0.35 ms）。[全標本](benchmarks/2026-12-25/paired-timing.csv)

## 今回測っていない項目

- Julia（Agents.jl、Ark.jl）: 環境に Julia がないため未更新。[2026-12-12 の値](benchmarks/2026-12-12.md#juliaの公開分居モデルとの比較)は macOS の値。同じ仕様の abmseed 側の Rust 版は今回、小 0.25 ms、大 3.70 ms（[全標本](benchmarks/2026-12-25/julia-rules-rust.csv)）。
- macOS、専用機、GPU、複数マシン。
- Modelly との時間比較。

## 再現方法

```sh
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 256 --batch
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 1024
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks --bin models
cargo run --release --locked -p benchmarks --bin events
cargo run --release --locked -p benchmarks --bin paired_timing
cargo run --release --locked -p benchmarks --bin async_schelling

cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256 --batch 10
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison -- 256 --within-run
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison -- 1024 --within-run 10 3
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin event_queue -- --cancel=50
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin market

# wheel をビルドして導入した環境で
python -m pip install -r comparison/python/requirements.txt
python comparison/python/schelling.py
python comparison/python/schelling.py --backend mesa --side 32 --seeds 10
POLARS_MAX_THREADS=1 python comparison/python/schelling.py --backend mesa-frames --side 32 --seeds 10
python comparison/python/schelling.py --backend mesa --samples 1
POLARS_MAX_THREADS=1 python comparison/python/schelling.py --backend mesa-frames --samples 1
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks --bin python_reference
RAYON_NUM_THREADS=4 python comparison/python/wheel_overhead.py
```
