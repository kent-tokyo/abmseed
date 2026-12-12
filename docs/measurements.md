# 初回の検証結果

2026年12月12日。macOS arm64、Rust 1.100.0、releaseビルド。計時は初期化から最終集計まで。描画、ファイル出力は含めない。1回のウォームアップ後に5回実行した。

```sh
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 256 --batch
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks -- 1024
```

| 課題 | 直列の中央値 | 4スレッドの中央値 | 直列との速度比 |
| --- | ---: | ---: | ---: |
| 256×256、100ステップ | 22.882 ms | 16.382 ms | 1.40倍 |
| 1024×1024、100ステップ | 425.446 ms | 295.872 ms | 1.44倍 |
| 256×256、2条件×100試行 | 未測定 | 1.251046 s | 未測定 |
| 市場、1万買い手、100万イベント | 100.774 ms | 未測定 | 未測定 |

単一試行では入居率80%、基準40%、seed 17。並列版は行動案の生成だけを並列化した。試行の一括実行では基準30%と40%、seed 0〜99を使い、試行間を並列化した。市場は初期在庫50万で追加入荷なし。計時の全標本は[生データ](timings.txt)に記録した。4スレッドで2倍という目標は未達。メモリ使用量や性能の他機種への一般化は未検証。

## 200試行の再現性

`paired` のJSON出力は1・2・4スレッドですべて一致した。同じ属性の隣人の割合は40%条件のほうが平均7.852ポイント高かった。平均差の95%ブートストラップ区間は7.813〜7.892ポイント。これはこのモデルとパラメータに限った結果である。

差の絶対値が最大のseedは75。最初に判断が分かれたのは1ステップ目、個体4だった。同属性の隣人が8人中3人（37.5%）なので、30%条件ではそのまま暮らし、40%条件では転居を希望した。転居先の競合に負けたため、この個体は両条件で元の場所に残った。

## Rust・Python・Wasmの出力照合

[GitHub Actionsの実行結果](https://github.com/kent-tokyo/abmseed/actions/runs/48949538847)では、Rustの参照出力と、配布用wheel・npmパッケージを導入して得た出力を照合した。浮動小数点はJSONを読み込んだ後の数値を比較した。表の最大絶対誤差は、CIの各入力で得た値に対する結果。

| モデル・実験 | 浮動小数点の指標 | Pythonの最大絶対誤差 | Wasmの最大絶対誤差 |
| --- | --- | ---: | ---: |
| 分居、19×13、100ステップ | 同属性の隣人の平均割合 | 0 | 0 |
| 分居の対比較、15×18、2 seed、10ステップ | 両条件の同属性割合、ペア差、平均差、95%区間の上下限 | 0 | 0 |
| 富の交換、64人、100ステップ | ジニ係数 | 0 | 0 |
| 群集、`tests/crowd.json`、20ステップ | 各歩行者のx・y座標 | 0 | 0 |

整数の盤面、移動トレース、在庫・販売・欠品数、歩行者の状態も一致した。外部モデルでは100ステップ後の全残高と、取消・同時刻の優先順位・登録順を含むイベント列が3環境で一致した。[Pythonの照合コード](../tests/python_smoke.py)・[Wasmの照合コード](../tests/wasm_smoke.mjs)・[外部モデルの照合コード](../examples/external_model/verify-bindings.sh)

## krABMagaのスケジューラーとの比較

```sh
cargo run --release --manifest-path comparison/Cargo.toml -- 256
```

比較用クレートは別ワークスペース。krABMaga 0.6.2の[Agent](https://docs.rs/krabmaga/0.6.2/krabmaga/engine/agent/trait.Agent.html)、[State](https://docs.rs/krabmaga/0.6.2/krabmaga/engine/state/trait.State.html)、[Schedule](https://docs.rs/krabmaga/0.6.2/krabmaga/engine/schedule/struct.Schedule.html)を使う。同じRustの分居モデルで個体ごとの呼び出しをkrABMagaに任せる場合と、abmseedの配列走査を使う場合を比べる。100ステップの盤面と集計値を毎回照合し、一致した場合だけ順番を交互に変えて計時する。アダプターの検査処理も所要時間に含む。krABMaga独自の空間表現や並列設定は対象外。

上の初回計測時点では依存関係を取得できなかった。後日、krABMagaの独立した格子実装も含めて比較できた。結果を下に記す。

同じkrABMagaスケジューラー上で、全個体が各ステップで1回ずつ起動したことを調べる検査の費用を測る。検査あり・計測用に検査を外した版それぞれの軌跡を最初に照合する。その後に10組を交互の順番で計時し、検査あり・なしの時間をCSVに出力する。通常の比較には検査ありの版を使う。

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256 --activation-guards > activation-guards.csv
python3 comparison/python/summarize_timings.py --activation-guards activation-guards.csv
```

## 空き区画探索の並列化後

同じmacOS arm64環境で再計測した。1024×1024、入居率80%、閾値40%、100ステップ、seed 17。初期化と最終集計を含む。1回のウォームアップ後、5回の中央値は直列419.828 ms、4スレッド198.683 msで、直列比約2.11倍だった。

4スレッドの実測値は198.683、197.956、198.697、198.538、199.019 ms。各段階の診断用計時は空き区画探索53.256 ms、行動案75.735 ms、競合解決30.031 ms、反映29.214 ms。段階別計時は計時自体の負担を含む。変更前に同環境で測った4スレッドの中央値は283.584 msだったが、測定順を交互にした比較ではなく参考値とする。

空き区画を8192セルごとに並列収集し、元の区画順に結合している。257×256で入居率20%、80%、98%、1・2・4スレッドを検証し、8ステップの盤面と統計が直列と一致した。ピークメモリ、他のマシン、krABMagaとの比較は未計測。

ベンチマークの診断出力では初期化、各ステップの4段階、最終集計を別に計時する。全体の所要時間は詳細な計時を無効にした通常の `run` で測る。ピークRSSは次の例のように、1プロセスに1条件を指定する。盤面は64²・256²・1024²、並列側は `RAYON_NUM_THREADS` で1・2・4を選べる。

```sh
cargo build --release --locked -p benchmarks --bin benchmarks
RAYON_NUM_THREADS=4 python3 scripts/compare-rss.py target/release/benchmarks --prefix=1024 --engines serial parallel
```

## イベントキューの予備比較

`cargo run --release --locked -p benchmarks --bin events` で、現在のBTreeMapによる即時取消と、BinaryHeapとHashSetによる取消済み印の方式を比較した。初期化、予約、取消、全件取出しを含む。両方式の結果を比較してから、ウォームアップ1回と実行順を交互に変えた5回の計測を行う。時刻は4種類に集中する場合と100万種類に分散する場合、予約数は千・1万・10万、取消率は0・10・50%を試した。

10万件で時刻が分散する場合の中央値は以下の通り。単位はミリ秒。

| 取消率 | BTreeMap | ヒープ |
| --- | ---: | ---: |
| 0% | 9.187 | 5.558 |
| 10% | 9.850 | 6.462 |
| 50% | 12.503 | 7.642 |

[全標本](event-benchmark.csv)を掲載する。取消率は乱数による概数。各実行の結果件数と順序が一致することは確認済み。メモリ使用量とkrABMagaは未計測。ヒープ方式は比較用コードであり、公開のスケジューラーには組み込んでいない。

## 200試行の処理時間の内訳

`cargo run --release --locked -p benchmarks --bin paired_timing` で、256×256・100ステップ・100 seedの2条件を計測した。macOS arm64で1回のウォームアップ後に5回試行した。[全標本](paired-timing.csv)

| スレッド | 初期化・シミュレーション・差分の中央値 | 区間計算 | 差分と区間のJSON変換 |
| ---: | ---: | ---: | ---: |
| 1 | 4.615 s | 223 µs | 4 µs |
| 2 | 2.365 s | 224 µs | 4 µs |
| 4 | 1.314 s | 242 µs | 4 µs |

4スレッドは1スレッド比3.51倍。JSON変換は、差分と信頼区間のみを対象にした。全試行の統計とメタデータを返すPythonの公開APIも4スレッドで計測した。5回の中央値は1.264 s、範囲は1.259〜1.268 s。Rustの段階別計測とは実行順と出力量が異なるため、この差からバインディングの負担は推定できない。計測はスレッド数ごとに順に実行しており、競合との比較値には使わない。

同じCPU予算で試行間並列と試行内並列を比べるには、次のコマンドを使う。各方式で100 seed・2条件の全統計が一致したことを確認し、実行順を交互に変えて10組を計時する。試行内並列は1試行ずつ実行する。試行間並列で同時に処理する試行を抑える場合は、`RAYON_NUM_THREADS` に小さい値を指定する。

```sh
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks --bin benchmarks -- 256 --compare-batch
RAYON_NUM_THREADS=4 python3 scripts/compare-rss.py target/release/benchmarks --prefix=256 --engines batch-between batch-within
```

## krABMaga 0.6.2との直接比較

macOS arm64、Rust 1.100.0、release、256×256、入居率80%、閾値40%、seed 17、100ステップ、直列。3実装の盤面と統計を毎ステップ照合した。krABMaga独自の格子を使う版では、IDごとの位置も照合した。初期化から最終集計までを10回計時し、実行順を交互に逆転した。

| 実装 | 中央値 | 最大RSS |
| --- | ---: | ---: |
| abmseed | 23.284 ms | 6.70 MiB |
| krABMagaのスケジューラーとabmseedの格子 | 265.475 ms | 14.48 MiB |
| krABMagaのスケジューラーとkrABMagaの格子 | 299.818 ms | 15.13 MiB |

独自格子同士の中央値の比は約12.9倍。この結果は同じ分居ルールを採用した比較用モデルの値。公開モデルの更新規則や他のワークロードを含む結果は別に検証する。

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256
```

[時間の生データ](krabmaga-timings.txt)と[ピークRSSの生データ](krabmaga-rss.csv)。RSSは実装を引数で指定して別プロセスで1回ずつ起動し、macOSの `wait4` が返す最大常駐メモリを記録した。

同じ直列比較を1024×1024でも実施した。中央値はabmseedが436.314 ms、krABMagaの独自格子版が6646.703 msだった。この回は別ジョブが一部の測定と重なったため、[大規模ケースの生データ](krabmaga-timings-1024.txt)は予備結果として扱う。krABMagaの試行内並列は未計測。

固定した抽選を読み込む場合は `--verify-draws` を使う。ファイルの初期盤面、空き区画の選択番号、競合時の優先乱数を両実装に渡す。選択番号はそのステップ開始時の空き区画を行優先に並べたときの0始まりの位置。各ステップの盤面・個体位置・統計と、ファイルに記された個体位置を照合する。付属ファイルの3ステップでは、同じ区画を選んだ個体の優先順位と、同順位での個体IDによる決着を確認する。[抽選ファイル](../comparison/fixtures/schelling-draws.json)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- --verify-draws comparison/fixtures/schelling-draws.json
```

### 1024²の直列比較を10組で再計測

Apple M4、macOS 27.0.1、Rust 1.100.0のreleaseビルドで、計測コードは `b9bb0f4`。入居率80%、閾値40%、seed 17、100ステップで、初期化から最終集計までを測った。盤面、個体位置、統計を照合してから10組を計時した。

| 実装 | 実行時間の中央値 | abmseedとの速度比の中央値［95%区間］ |
| --- | ---: | ---: |
| abmseed | 0.866 s | — |
| krABMagaのスケジューラーとabmseedの格子 | 12.712 s | 14.66倍［13.69、18.19］ |
| krABMagaのスケジューラーとkrABMagaの格子 | 16.223 s | 17.88倍［16.51、37.06］ |

独自格子版の所要時間は14.034〜42.697秒と幅があった。この回の絶対時間は組による変動が大きい。速度比は同じ組の時間から算出し、組を保って1万回再標本化した。[時間の全標本](krabmaga-serial-1024-m4.txt)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 1024
```

### 入荷と注文の離散イベント

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin event_queue
```

1時刻あたり入荷1件と注文99件を登録し、1万時刻で100万件を処理した。入荷1件は80個で、各時刻に完売する。処理順の指紋、販売、欠品と在庫を順次適用した参照結果と照合した。予約から全件の処理までの中央値はabmseed 68.738 ms、krABMaga 175.441 ms。単独プロセスのピークRSSはそれぞれ60.14 MiBと114.55 MiBだった。予約時刻と優先順が共通のケースで、取消や注文ごとの次回予約を加えた比較は残っている。

[時間の生データ](krabmaga-events.csv)と[ピークRSSの生データ](krabmaga-event-rss.csv)。

256²と100万イベントの計測では、同じ回の実行時間から速度比を作り、10組をペアのまま1万回再標本化した。速度比の中央値と95%区間は、256²の独自格子同士で12.90倍［12.74、12.98］、100万イベントで2.53倍［2.49、2.56］。この区間は、同じ端末の測定のばらつきを示す。

### 4スレッドで200試行

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256 --batch
```

両実装とも4本のスレッドで試行間を並列化した。256²、閾値30%と40%、seed 0〜99、各100ステップ。全200試行の最終統計を照合し、初期化から最終統計の取得までの3回の中央値はabmseed 1.425秒、krABMagaの独自格子版20.610秒だった。[全標本](krabmaga-batch.csv)

今回の3回は予備測定で、指定した10組の計測と速度比の区間推定は残っている。krABMagaの並列化は同じ外側のRayonプールで実施した。

## 試行内並列と取消の直接比較

krABMagaの `parallel` 機能を有効にすると、公開されているスケジューラーと格子の両方が変わる。下表では、その実装を1・2・4スレッドで実行し、各ステップの個体位置・盤面・統計をRustの直列版と照合した。

| 分居モデル | スレッド | abmseed | krABMaga並列機能 |
| --- | ---: | ---: | ---: |
| 256²・100ステップ | 1 | 23.601 ms | 1080.244 ms |
| 256²・100ステップ | 2 | 17.840 ms | 1495.455 ms |
| 256²・100ステップ | 4 | 13.503 ms | 2845.432 ms |
| 1024²・10ステップ | 1 | 75.254 ms | 2526.371 ms |
| 1024²・10ステップ | 2 | 54.305 ms | 4136.900 ms |
| 1024²・10ステップ | 4 | 42.637 ms | 8475.994 ms |

256²は10組、1024²は3組の予備計測の中央値。この条件ではkrABMagaの並列実装はスレッド数を増やすと遅くなった。abmseedの4スレッド版は、以前の100ステップの測定で直列比2.11倍、今回の10ステップの予備測定では1.76倍だった。100ステップの並列比較は後日、下記の追加検証で各1回実施した。[256²の標本](krabmaga-within-run-256.csv)・[1024²の標本](krabmaga-within-run-1024-short.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison --bin abmseed-scheduler-comparison -- 256 --within-run
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison --bin abmseed-scheduler-comparison -- 1024 --within-run 10 3
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin event_queue -- --cancel=50
```

100万件の予約後、495,162件の買い注文を取り消した。abmseedは `cancel`、krABMagaは `dequeue` を使う。残りの処理順と在庫が一致し、中央値は97.183 msと207.973 msだった。各エンジンを別プロセスで実行したピークRSSは73.34 MiBと118.03 MiB。[時間](krabmaga-cancel-50.csv)・[メモリ](krabmaga-cancel-rss.csv)

BTreeMapとヒープ試作を比較した10万件・取消率50%・時刻分散のケースでは、ピークRSSが13.27 MiBと9.03 MiBだった。プロセス全体の1回の測定値であり、本体のキューの入れ替えを判断するには動的な予約・取消の評価も必要になる。[メモリ](event-queue-rss.csv)

## Pythonの比較

同じ初期盤面を入力し、移動先の抽選、移動競合、最終盤面を照合した。ユーザーに最終盤面と統計を返すまでを、4本の試行用スレッドで計測した。初期盤面の共有データを作る時間は計測外。

| 比較先 | 条件 | abmseed | 比較先 |
| --- | --- | ---: | ---: |
| NumPy 2.4.0 | 256²、200試行、100ステップ | 1.450 s | 4.856 s |
| Mesa 3.5.3 | 32²、20試行、100ステップ | 1.985 ms | 1.785 s |
| mesa-frames | 32²、20試行、100ステップ | 2.342 ms | 1.125 s |

NumPyは10回、Mesaとmesa-framesは3回の中央値。Mesaは `SingleGrid`、mesa-framesは `AgentSet` と `Grid` を使用した。mesa-framesの複数中心の近傍取得では中心ごとの対応を失うケースを確認したため、近傍の展開にPolarsの結合を使った。Polarsの内部スレッドは1本に固定した。Mesaとmesa-framesの値は小規模の予備測定。256²の結果は[200試行の追加計測](#mesa系ライブラリでの200試行)を参照。[NumPy](numpy-comparison.csv)・[Mesa](mesa-pilot.csv)・[mesa-frames](mesa-frames-pilot.csv)

```sh
python -m pip install -r comparison/python/requirements.txt
python comparison/python/schelling.py
python comparison/python/schelling.py --backend mesa --side 32 --seeds 10 --samples 3
POLARS_MAX_THREADS=1 python comparison/python/schelling.py --backend mesa-frames --side 32 --seeds 10 --samples 3
```

### 200試行を10組で再計測

同じ条件を4スレッドで10組計測し、abmseedの中央値は1.496秒、krABMagaの独自格子版は21.735秒だった。各組の速度比の中央値は14.33倍、ペアを1万回再標本化した95%区間は13.40〜14.85倍。実行順を交互に切り替え、一部の測定では別ジョブが動いていた。全試行の最終統計は毎回一致した。[全標本](krabmaga-batch-10.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256 --batch 10
```

### Pythonバインディングの追加時間

同じ256²・200試行・100ステップを4スレッドで実行し、Rustで比較結果をJSON化するまでと、wheelで同じ結果をPythonの辞書に変換して返すまでを比較した。ウォームアップ後5回の中央値で1.385秒と1.454秒、Python版が約5.0%長かった。実行順は固定で、差は変換処理だけの時間とはみなさない。[Rust](python-overhead-native.csv)・[wheel](python-overhead-wheel.csv)

```sh
RAYON_NUM_THREADS=4 cargo run --release --locked -p benchmarks --bin python_reference
RAYON_NUM_THREADS=4 python comparison/python/wheel_overhead.py
```

## Juliaの公開分居モデルとの比較

[JuliaDynamicsの仕様と実装](https://github.com/JuliaDynamics/ABMFrameworksComparison/tree/5ef9bf4fe05945688a10f7818d7e089fb88e34c3/Schelling)に合わせ、境界で折り返さない格子上で毎ステップ個体順を抽選し、転居を即座に反映する20ステップのRust版を実装した。macOS arm64、Julia 1.13.5、1スレッド。初期化から20ステップ後までの100回の中央値。

| 規模 | abmseedで実装したRust版 | Agents.jl 7.1.3 | Ark.jl 0.5.1 |
| --- | ---: | ---: | ---: |
| 小、40²・1,000人 | 0.340 ms | 0.711 ms | 0.622 ms |
| 大、100²・8,000人 | 2.403 ms | 12.579 ms | 11.692 ms |

Rust版ではエージェントの位置と盤面、空き区画が重複なく整合することを毎ステップ検証した。各フレームワークは固有の乱数を使用する。Agents.jlの公開コードは少数側のグループ数が半分より1人少ない。Agents.jlとArk.jlの公開実装は個体の満足フラグを持たない。これらは公開実装の条件を記録した比較であり、同じ初期配置と軌跡の一致を検証した値は上記のkrABMaga・Python比較を参照。

プリコンパイル済みのキャッシュからのモデル読み込みはAgents.jl約1.15秒、Ark.jl約0.20秒。読み込み後の小規模モデルの初回実行は、それぞれ約0.43秒と0.48秒。最初のインストールとパッケージのプリコンパイルはこの時間に含まない。[起動時のログ](julia-startup.txt)・[Rustの全標本](julia-rules-rust.csv)・[Agents.jl](julia-agents.csv)・[Ark.jl](julia-ark.csv)

```sh
git clone https://github.com/JuliaDynamics/ABMFrameworksComparison.git target/julia-comparison
git -C target/julia-comparison checkout 5ef9bf4fe05945688a10f7818d7e089fb88e34c3
julia --project=comparison/julia -e 'using Pkg; Pkg.instantiate()'
julia --startup-file=no --project=comparison/julia comparison/julia/measure.jl Agents target/julia-comparison
julia --startup-file=no --project=comparison/julia comparison/julia/measure.jl Ark target/julia-comparison
cargo run --release --locked -p benchmarks --bin async_schelling
```

### 次回予約を含む市場モデル

1万人の買い手を登録した後、処理開始前に1,000人の予約を取り消した。初期在庫50万、追加入荷3回。買い手は処理のたびに次回を予約する。100万イベントの時刻・種類・買い手IDまたは入荷数を順に照合し、在庫の保存も確認した。計時ではイベントの記録を行わず、両エンジンの最終統計が参照結果と一致することを検査した。

| 実装 | 10回の中央値 | ピークRSS |
| --- | ---: | ---: |
| abmseed | 102.947 ms | 6.80 MiB |
| krABMaga | 153.253 ms | 7.42 MiB |

実行順は交互に入れ替えた。同じマシンで別の計測も動いていたため、値は参考とする。ピークRSSは実装ごとに別プロセスで1回計測した。[時間](recurring-market.csv)・[メモリ](recurring-market-rss.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin market
```

#### 取消なしと取消ありで再計測

Apple M4、macOS 27.0.1、Rust 1.100.0のreleaseビルド、計測コードは `b9bb0f4`。初期在庫50万、買い手1万人、追加入荷3回、処理上限100万件を固定した。取消ありの条件では開始前に1,000人の予約を取り消した。両条件で処理順と在庫の保存を確認し、時間は実行順を交互に変えて10組測った。RSSは条件ごとに各実装を別プロセスで1回測った。

| 条件 | abmseedの中央値 | krABMagaの中央値 | 組ごとの速度比の中央値［95%区間］ | ピークRSS（abmseed / krABMaga） |
| --- | ---: | ---: | ---: | ---: |
| 取消なし | 329.95 ms | 614.17 ms | 1.71倍［1.55、2.53］ | 6.84 / 7.42 MiB |
| 取消あり | 258.45 ms | 404.59 ms | 1.65倍［1.41、1.70］ | 6.81 / 7.58 MiB |

各条件の実装間比較で、abmseedの処理時間とRSSが小さかった。特に取消なしの所要時間は組による差が大きいため、全標本を掲載する。速度比の区間は組を保って1万回再標本化した。[取消なしの時間](recurring-market-m4-no-cancel.csv)・[RSS](recurring-market-m4-no-cancel-rss.csv)・[取消ありの時間](recurring-market-m4-cancel.csv)・[RSS](recurring-market-m4-cancel-rss.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin market -- --no-cancel
cargo run --release --locked --manifest-path comparison/Cargo.toml --bin market
python comparison/python/summarize_timings.py docs/recurring-market-m4-no-cancel.csv docs/recurring-market-m4-cancel.csv
```

Mesaとmesa-framesでは、256²でseed 0の2条件を各100ステップ動かす追加の検証も行った。毎ステップおよび両条件の最終盤面がRustと一致した。1回の予備計測で、Mesaは16.880秒（比較時のabmseedは31.8 ms）、mesa-framesは3.334秒（同27.5 ms）。別ジョブが同時に動いていたため、速度の比は参考値。[Mesa](mesa-256-single.csv)・[mesa-frames](mesa-frames-256-single.csv)

### 1024²・100ステップでの並列実行の追加検証

abmseedとkrABMagaの並列機能を1・2・4スレッドで実行し、各ステップの盤面と全個体の位置を照合した。各組を1回計時した値は以下の通り。

| スレッド | abmseed | krABMaga並列機能 |
| ---: | ---: | ---: |
| 1 | 436.358 ms | 23.002 s |
| 2 | 290.100 ms | 41.804 s |
| 4 | 206.988 ms | 84.857 s |

abmseedはこの回の直列に対し4スレッドで約2.11倍。krABMagaの直列専用ビルドの値は前節の[生データ](krabmaga-timings-1024.txt)を参照。今回の計測では別ジョブも一部の時間に動いていた。単回の測定なので、安定した性能差の推定には256²の10組の計測を使う。[1024²の追加測定](krabmaga-within-run-1024-full.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison --bin abmseed-scheduler-comparison -- 1024 --within-run 100 1
python3 comparison/python/summarize_timings.py --thread-scaling 4 docs/krabmaga-within-run-1024-full.csv
```

### 1024²・100ステップの試行内並列を10組で再計測

Apple M4、macOS 27.0.1、Rust 1.100.0のreleaseビルド。計測コードは `b9bb0f4`、比較先はkrABMaga 0.6.2。入居率80%、閾値40%、seed 17。1・2・4スレッドで、全100ステップの盤面・全個体の位置・集計値が一致した。計時では、スレッド数の順番と両実装の実行順を組ごとに反転した。

| スレッド | abmseedの中央値 | krABMaga並列ビルドの中央値 | 組ごとの速度比の中央値［95%区間］ |
| ---: | ---: | ---: | ---: |
| 1 | 0.503 s | 24.680 s | 52.85倍［28.97、54.53］ |
| 2 | 0.297 s | 43.089 s | 145.14倍［142.82、176.98］ |
| 4 | 0.214 s | 99.209 s | 447.74倍［416.50、502.36］ |

abmseedの4スレッドは同じ組の1スレッドに対して中央値2.15倍［95%区間 2.10、4.00］だった。abmseedの所要時間は1スレッドで0.436〜1.849秒、4スレッドで0.203〜0.462秒と変動した。区間は同じ組の速度比を1万回再標本化して求めた。krABMagaの独自格子で最短の中央値は、先行する[直列ビルドの10組](#1024²の直列比較を10組で再計測)で16.223秒だった。表の速度比には並列ビルドとの対応する組を使った。[全30標本](krabmaga-within-run-1024-m4.csv)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml --features parallel-comparison --bin abmseed-scheduler-comparison -- 1024 --within-run 100 10
python3 comparison/python/summarize_timings.py --thread-scaling 4 docs/krabmaga-within-run-1024-m4.csv
for n in 1 2 4; do
  python3 comparison/python/summarize_timings.py --threads "$n" docs/krabmaga-within-run-1024-m4.csv
done
```

### Mesa系ライブラリでの200試行

macOS 27.0.1 arm64、Python 3.13.6、比較ハーネスは `8979dc8`。同じ初期盤面から、seed 0〜99の各100ステップを満足条件30%と40%の両方で実行した。指定seedの途中の状態に加え、200試行すべてで最終盤面と統計を照合した。初期盤面の生成を除き、モデル作成から盤面と統計の取得まで計時した。

| 比較先 | 両エンジンの並列設定 | abmseed | 比較先 |
| --- | --- | ---: | ---: |
| Mesa 3.5.3 | 4プロセス | 1.320 s | 467.040 s |
| mesa-frames `8abb26f` | 4スレッド | 1.243 s | 270.364 s |

Mesaの計時には子プロセスへの入力と結果の転送を含む。mesa-framesではPolars 2.2.0の内部スレッドを1本に固定した。いずれも1組の予備計測で、一部の時間に別の検証も動いていた。[Mesaの生データ](mesa-200.csv)・[mesa-framesの生データ](mesa-frames-200.csv)

```sh
python comparison/python/schelling.py --backend mesa --executor process --samples 1
POLARS_MAX_THREADS=1 python comparison/python/schelling.py --backend mesa-frames --executor thread --samples 1
python comparison/python/summarize_timings.py docs/mesa-200.csv docs/mesa-frames-200.csv docs/numpy-comparison.csv
```

NumPyとの10組の比較では、ペアごとの速度比の中央値が3.37倍、95%区間が3.32〜3.40倍だった。Mesaとmesa-framesの定常時の速度比を推定するには、それぞれ同じ手順で `--samples 10` 以上の計測が必要。
