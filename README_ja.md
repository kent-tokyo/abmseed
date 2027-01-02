# abmseed

[![codecov](https://codecov.io/gh/kent-tokyo/abmseed/graph/badge.svg)](https://codecov.io/gh/kent-tokyo/abmseed)
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue.svg)](https://deepwiki.com/kent-tokyo/abmseed)

[English](README.md) · 日本語

abmseedは、経済・社会を対象とするエージェントベースモデリング（ABM、マルチエージェントシミュレーション）のライブラリです。Rustで書かれていて、Rust、Python、WebAssemblyから使えます。速くて再現できる実験をしたい研究者、学生、開発者向けで、同じseedなら3環境で同じ結果になります。Schellingの分居、Boids、SIR感染症、Sugarscape、ダブルオークションなどの[組み込みモデル](docs/models.md)と、対比較、感度分析、較正の機能があります。開発中のためAPIは変更されることがあります。

[組み込みモデル（英語）](docs/models.md) · [Mesa・krABMagaとの比較（英語）](docs/comparison.md) · [Mesaからの移行（英語）](docs/mesa-migration.md) · [モデルギャラリー](https://kent-tokyo.github.io/abmseed/gallery/) · [abmseed.io](https://abmseed.io)

4 vCPUのLinuxクラウドコンテナで256×256の分居モデルを100ステップ実行したところ、直列10回の中央値はabmseed 31.3 ms、krABMaga 0.6.2（独自の格子を使う版）487 msでした。各ステップの盤面と個体の位置を照合しています。[計測条件と生データ](docs/measurements.md)

## Pure Rust

Rustのライブラリはpure Rustです。`abmseed` と再エクスポートしている各クレートは、どのfeatureとプラットフォームでも、依存先を含めてC、C++、Fortranのコードをコンパイルもリンクもしません。自前のコードに `unsafe` ブロックはありません（`#![forbid(unsafe_code)]`）。依存関係はプルリクエストごとにCIの [`scripts/check-pure-rust.py`](scripts/check-pure-rust.py) で確認しています。

Python版とWebAssembly版は同じRustコードを包んだものです。ホスト側のインターフェースを呼ぶ必要があるため、Python拡張はPyO3を通じてPythonにリンクします。Pythonパッケージには、変換、表、描画のほか、Rustへ移行中の分析モジュール（`timeseries`、`geometry2d`、`mixing`、`binary_bayes`、`weighted_sample`、`design`）のPythonコードも含まれます。

## まず実験を動かす

Rust 2024対応の安定版ツールチェーンを使います。RustコアとモデルだけならPythonやNode.jsは不要です。

```sh
cargo test --locked
cargo run --release --locked -p abmseed-models --features parallel --example paired > paired.json
```

分居モデルで転居の基準を30%と40%に変え、同じ初期配置100組から100ステップ進めます。結果には各組の差、平均差、ペア単位で1000回再標本化した95%区間、差が最大の試行で最初に行動が分かれた個体が含まれます。seedはJSONで精度を失わないよう十進文字列で保存します。

```rust
use abmseed::{Model, models::Schelling};

fn main() -> Result<(), &'static str> {
    let mut town = Schelling::new(256, 256, 80, 30, 17)?;
    let first = town.first_divergence(40, 100)?;
    println!("{first:?}");
    println!("{:?}", town.run(100));
    Ok(())
}
```

格子は上下と左右の端をつなぎます。周囲8区画の住民に占める同属性の割合が基準未満なら、開始時点の空き区画から転居先を一つ選びます。競合時は乱数で決めた1人だけが移動します。隣人のいない住民は移動せず、割合の平均から除外します。入居率は整数の百分率で人数は切り捨てます。盤面は行優先のバイト列で、0が空き、1と2がグループです。

## インストール

```sh
cargo add abmseed --features models   # Rust
python -m pip install abmseed         # Python 3.10以降
npm install abmseed-wasm              # WebAssemblyのESモジュール
```

Rustのfeatureはabmseed 0.7.0以降で使えます。0.6.1以前では `abmseed-models` などのクレートを直接追加してください。

wheelはmacOS arm64、Linux x86_64、Windows x64向けに配布しています。GitHubの各リリースには、単体で動くデモと`SHA256SUMS`も含まれます。パッケージのビルドと検証の流れは[リリース手順](docs/releasing.md)を参照してください。

## Rust API

`abmseed` はアンブレラクレートで、依存を1つ追加すればライブラリ全体を使えます。クレート直下には、自作モデル向けの `Model`、試行順を保つ `sweep`、`paired_interval`、格子、乱数、イベント予約があります。それ以外はCargoのfeatureで選びます。既定ではすべて無効です。

| feature | モジュール | 内容 |
| --- | --- | --- |
| `models` | `abmseed::models` | 組み込みモデル（`Schelling`、`Exchange`、`Market`、`Voter`、`Ising`、`Flock`、`Crowd` など）と `compare` |
| `market` | `abmseed::market` | 汎用市場エンジン |
| `calibration` | `abmseed::calibration` | 感度分析、ABC-SMC、較正 |
| `housing` | `abmseed::housing` | 住宅市場モデル。`market` と `calibration` も有効になる |
| `full` | 上記すべて | |
| `parallel` | | 有効にした全モジュールのマルチスレッド実行 |

各モジュールは独立したクレートなので、直接依存に追加することもできます。

| パッケージ | 主な機能 |
| --- | --- |
| abmseed | アンブレラクレート。次の5クレートを再エクスポートする |
| abmseed-core | `Model`、乱数、格子、グラフ、イベント予約、試行の反復、統計 |
| abmseed-models | 組み込みモデル |
| abmseed-market | 汎用市場エンジン |
| abmseed-calibration | 感度分析、ABC-SMC、較正 |
| abmseed-housing | 住宅市場モデル |
| abmseed-py | PyO3によるPython拡張 |
| abmseed-wasm | ESモジュール、型定義、オプションのブラウザデモ |

自作の同期モデルでは `Model::step` で1回更新し、`observe` で集計します。離散イベントには `Schedule<T>` を使います。小さい時刻、低い優先度番号、登録順に取り出します。予約時に返る `Ticket` は発行したキューだけで使用してください。

`parallel` 有効時の `sweep` は独立した試行を並列化します。分居モデルで個体の行動案を並列計算する場合は `set_parallel(true)` を使います。2¹⁹ セル未満は1スレッドの方が速いため、直列のまま実行します。スレッド数は `RAYON_NUM_THREADS` で指定します。乱数の用途と個体IDを固定し、処理順によって抽選結果が変わらないようにしています。

ネットワーク上の同期更新モデルは `cargo run -p abmseed --example network_diffusion` で実行できます。`Graph` の近傍と個体IDを使い、各ステップの情報伝播をCSVで出力します。

## Pythonからの利用

Mesa から移行する場合は [Mesa 移行ガイド（英語）](docs/mesa-migration.md) を参照してください。API の対応表と、同じモデルを両方で実装して結果を照合する手順があります。[Jupyter チュートリアル](examples/tutorials/README.md) では、最初の実験、カスタムエージェントと pandas・Polars での分析、Mesa モデルの移植を順に試せます。

格子、エージェント、時系列、アニメーションを matplotlib で描くには `abmseed[plot]` をインストールし、[描画ガイド（英語）](docs/visualization.md) を参照してください。

感度分析（Morris・Sobol）、ABC-SMC、パラメータ較正、住宅市場モデルも Python から使えます（`abmseed.calibration`、`abmseed.housing`）。実験結果の重回帰、固定効果、ロジット、偏相関は `abmseed.regression`（[回帰分析](docs/regression.md)）です。使い方は [較正と感度分析](docs/calibration.md) と [住宅市場モデル](docs/housing-model.md)、Rust・Python・Wasm で使える機能は [機能対応表（英語）](docs/feature-matrix.md) を参照してください。

Python 3.10 以降を使います。仮想環境内で PyPI からインストールします。

```sh
python -m pip install abmseed
python -c "import abmseed; abmseed.self_check()"
```

ソースから wheel をビルドする場合は、maturin をインストールして次のコマンドを実行します。

```sh
maturin build --locked --release --manifest-path crates/abmseed-py/Cargo.toml
python -m pip install target/wheels/*.whl
python -c "import abmseed; abmseed.self_check()"
```

```python
import abmseed as ab

town = ab.Schelling(256, 256, 80, 30, 17)
print(town.first_divergence(40, 100))
print(town.step(100))
grid = town.snapshot()
history = town.step_series(20)  # 各ステップ終了後の統計
grid_array = town.snapshot_numpy()  # NumPyの読み取り専用配列、形状は(height, width)
positions = town.agent_positions()  # 個体IDを添字とする行優先のセル位置
print(ab.compare(256, 256, 80, [30, 40], list(range(100)), 100)["mean_and_ci95"])
print(ab.schelling_sweep(100, 100, 80, [20, 40, 60], [17, 18], 100))
print(ab.bootstrap_mean([0.3, 0.4, 0.5], seed=17, confidence=0.95, resamples=1000))
print(ab.exchange(1000, 1, 17, 100))
print(ab.exchange_batch(1000, 1, [17, 18, 19], 100))
print(ab.market(100, 500, 17, 1000))
```

`schelling_sweep` は閾値とseedの全組み合わせを実行し、閾値ごとに `[閾値, [[seedの文字列, 結果], ...]]` を入力順で返します。

`exchange_batch` はseed順に `[seedの文字列, 結果]` を返し、独立した試行を並列実行します。
イベントをPythonで組み立てる例は `examples/python/event_market.py` にあります。
Pythonで周期格子を使う独自モデルの例は `examples/python/majority_grid.py` にあります。

## ブラウザとWasm

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.125 --locked
./scripts/web.sh
npm pack ./target/web --pack-destination target
```

`target/abmseed-demo.html` はWasmを内蔵したデモです。`target/abmseed-housing-demo.html` は対話型の住宅市場シミュレーターです（[説明](docs/housing-model.md)）。Webサーバーで配信する場合は `target/demo/` 全体を使えます。ライブラリだけを使う場合は `target/web/` のESモジュールを読み込みます。

```js
import init, { Schelling } from "./abmseed.js";
await init();
const town = new Schelling(256, 256, 80, 30, 17n);
console.log(JSON.parse(town.step(100)));
const cells = town.snapshot();
const positions = town.agent_positions(); // 個体IDを添字とするセル位置
town.free();
```

seedはBigInt、盤面はUint8Arrayです。初版のWasmは単一スレッドです。長時間の計算はアプリ側で分割してください。PythonとWasmからは組み込みモデルの条件を変更できます。

JavaScriptで周期格子を使う独自モデルの例は `examples/web/majority_grid.mjs` にあります。

`target/demo/gallery/` は Model Gallery です。ラングトンのアリ、Boids、分居モデル、アリの採餌、交通渋滞、ライフゲーム、富の分布、少数派ゲーム、進化ゲームを、条件を変えながら試せます。<https://kent-tokyo.github.io/abmseed/gallery/> で公開しています。

## 検証と現状

```sh
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
cargo run --locked -q -p abmseed-models --example reference > target/reference.json
python tests/python_smoke.py
node tests/wasm_smoke.mjs
```

最後の2本はビルド済みのwheelとWasmをRustの実行結果と照合します。PythonとJavaScriptは利用例とテスト、生成された接続コードに使っています。モデル、実験、ブラウザの盤面描画はRustで実装しています。

- [ドキュメント索引](docs/README.md): ガイド、モデル仕様、解析モジュールの一覧。これらは main の文書です。最新リリースの内容は [Web ページ](https://kent-tokyo.github.io/abmseed/docs/overview/)（英語）で公開しています
- [ベンチマークと他ライブラリとの比較](docs/measurements.md)
- [Lean 4の証明とTLA+の仕様](formal/README.md): 保存則、価格規則、返済、交通、格子、砂山、しきい値連鎖、オークションなどに関する65の定理を、`sorry`を使わずLean本体だけで証明しています。証明の対象は仕様で、Rust実装は同じLeanの定義から作ったテストベクトルと照合します
- [検証状況カタログ](docs/verification-catalog.md): 組み込みモデルごとの仕様、参照実装との照合、全数検査、[Leanの証明](formal/README.md)、Rust・Python・Wasmの一致、理論値との比較と、検証していない範囲

## 連続空間の群れモデル（試作）

`abmseed_models::Flock` は2次元の周期境界上で、近隣への接近、速度の一致、近距離での分離を同期更新します。近傍探索には格子で区切った空間索引を使います。Pythonでは次のように実行できます。

```python
import abmseed
flock = abmseed.Flock(10., 8., 3., 1., 2., 0.1,
                      [(9.95, 1., 1., 0.), (0.2, 1., 0.5, 0.)])
print(flock.neighbors(0))
print(flock.step(10))
print(flock.snapshot())
```

引数は順に幅、高さ、近傍半径、分離半径、最大速度、時間刻み、個体の `(x, y, vx, vy)` です。個体は点として扱い、分離は近接を避ける速度調整です。重なりを防ぐ衝突解決、障害物や出口、避難行動は未対応です。群衆の安全性や避難時間を評価するモデルとしては検証していません。

## 対比較と実験の再生

Rustの `compare_models` は任意の `Model` に対して同じseedの2条件を実行します。`examples/exchange_comparison.rs` は富の交換条件を変更する例です。重複seedは個別に保持し、欠測や非有限の差は区間計算から除外します。

分居モデルは実験条件を記録して再生できます。

```python
import abmseed
record = abmseed.create_record(256, 256, 80, [30, 40], 75, 100)
result = abmseed.replay_record(record)
print(result["first_decision"], result["first_movement"])
```

記録は形式・エンジン版、乱数方式、更新方法と初期盤面のFNV-1a指紋を保持します。指紋は再現性の確認用で、改ざん検出を保証する暗号学的ハッシュではありません。判断差と移動差は結果を調べる手がかりであり、最終結果の原因を単独で証明するものではありません。

独立したCargoプロジェクトからモデルを定義する例は `examples/external_model` にあります。 `cargo run --manifest-path examples/external_model/Cargo.toml` で、モデルの状態更新と条件比較を実行できます。

## 障害物のある群集モデル

`Crowd` は各歩行者を円として扱い、指定した経由点を順に進みます。最後の点に到達すると退出時刻が記録されます。長方形の歩行領域内で、障害物と交差する経路は初期化時に拒否します。移動中は他の歩行者と重なる経路を止めます。

```python
import json
from pathlib import Path
import abmseed

scenario = json.loads(Path("tests/crowd.json").read_text())
crowd = abmseed.Crowd.from_data(scenario["config"], scenario["people"])
print(crowd.step(20))
print(crowd.snapshot())
```

Wasmでも `new Crowd(configJson, peopleJson)` で同じシナリオを作成できます。 `step` と `snapshot` はJSON文字列を返します。Rustでは `abmseed_models::Crowd::new` に `CrowdConfig` と `Vec<Pedestrian>` を渡します。

経由点は利用者が与えます。障害物の角では余裕を持たせた長方形で通過可否を判定します。衝突判定は全個体を調べ、混雑時には通行が止まることがあります。実施設の避難時間の予測については要検証です。

RustのCLIから記録をファイルに保存して再生できます。

Pythonでは実行途中のSchellingモデルを保存し、同じバージョンで再開できます。チェックポイントには個体ID、seed、時刻、直前の移動数が含まれます。

```python
import json
import abmseed

town = abmseed.Schelling(100, 100, 80, 40, 17)
town.step(50)
with open("checkpoint.json", "w") as f:
    json.dump(town.checkpoint(), f)
with open("checkpoint.json") as f:
    resumed = abmseed.Schelling.from_checkpoint(json.load(f))
print(resumed.step(50))
```

```sh
cargo run --release --locked -q -p abmseed-models --example replay -- create 75 > experiment.json
cargo run --release --locked -q -p abmseed-models --example replay -- run < experiment.json
```


外部crateのモデルをPythonとWasmに組み込む例もあります。仮想環境でmaturinを導入し、Wasmのビルド環境を用意してから `./examples/external_model/verify-bindings.sh` を実行すると、外部モデルの100ステップ後の全残高を3環境で照合できます。
