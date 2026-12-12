# abmseed

[English](README.md) · 日本語

経済・社会のエージェントベースモデルをRustで書き、同じ計算をネイティブ、WebAssembly、Pythonから実行するライブラリです。開発中のためAPIは変更されることがあります。レジストリには未公開です。

macOS arm64でkrABMaga 0.6.2と同じ256×256の分居モデルを100ステップ実行したところ、直列の中央値はabmseed 23.3 ms、krABMaga 299.8 msでした。同期更新のルールを揃え、各ステップの盤面と個体の位置を照合しました。[計測条件と生データ](docs/measurements.md)

```sh
cargo run --release --locked --manifest-path comparison/Cargo.toml -- 256
```

## まず実験を動かす

Rust 2024対応の安定版ツールチェーンを使います。RustコアとモデルだけならPythonやNode.jsは不要です。

```sh
cargo test --locked
cargo run --release --locked -p abmseed-models --features parallel --example paired > paired.json
```

分居モデルで転居の基準を30%と40%に変え、同じ初期配置100組から100ステップ進めます。結果には各組の差、平均差、ペア単位で1000回再標本化した95%区間、差が最大の試行で最初に行動が分かれた個体が含まれます。seedはJSONで精度を失わないよう十進文字列で保存します。

```rust
use abmseed_models::{Model, Schelling};

fn main() -> Result<(), &'static str> {
    let mut town = Schelling::new(256, 256, 80, 30, 17)?;
    let first = town.first_divergence(40, 100)?;
    println!("{first:?}");
    println!("{:?}", town.run(100));
    Ok(())
}
```

格子は上下と左右の端をつなぎます。周囲8区画の住民に占める同属性の割合が基準未満なら、開始時点の空き区画から転居先を一つ選びます。競合時は乱数で決めた1人だけが移動します。隣人のいない住民は移動せず、割合の平均から除外します。入居率は整数の百分率で人数は切り捨てます。盤面は行優先のバイト列で、0が空き、1と2がグループです。

## Rust API

| パッケージ | 主な機能 |
| --- | --- |
| abmseed | 自作モデル向けの `Model`、試行順を保つ `sweep`、`paired_interval`、格子、乱数、イベント予約 |
| abmseed-models | `Schelling`、`Exchange`、`Market`、`compare` |
| abmseed-py | PyO3によるPython拡張 |
| abmseed-wasm | ESモジュール、型定義、オプションのブラウザデモ |

自作の同期モデルでは `Model::step` で1回更新し、`observe` で集計します。離散イベントには `Schedule<T>` を使います。小さい時刻、低い優先度番号、登録順に取り出します。予約時に返る `Ticket` は発行したキューだけで使用してください。

`parallel` 有効時の `sweep` は独立した試行を並列化します。分居モデルで個体の行動案を並列計算する場合は `set_parallel(true)` を使います。スレッド数は `RAYON_NUM_THREADS` で指定します。乱数の用途と個体IDを固定し、処理順によって抽選結果が変わらないようにしています。

## Pythonからの利用

Python 3.10以降とmaturinを使います。開発用の仮想環境にインストールしてください。

```sh
maturin build --locked --release --manifest-path crates/abmseed-py/Cargo.toml
python -m pip install target/wheels/*.whl
```

```python
import abmseed as ab

town = ab.Schelling(256, 256, 80, 30, 17)
print(town.first_divergence(40, 100))
print(town.step(100))
grid = town.snapshot()
print(ab.compare(256, 256, 80, [30, 40], list(range(100)), 100)["mean_and_ci95"])
print(ab.exchange(1000, 1, 17, 100))
print(ab.market(100, 500, 17, 1000))
```

盤面をNumPyで扱う場合は、`np.frombuffer(grid, dtype=np.uint8).reshape(256, 256)` で読み取り専用の配列として参照できます。更新可能な配列が必要なときは `.copy()` を使います。メモリに余裕がない環境で対比較を実行するときは、PythonやRustの起動前に `RAYON_NUM_THREADS=1` を指定すると、同時に実行する試行を1つに抑えられます。

## ブラウザとWasm

```sh
rustup target add wasm32-unknown-unknown
cargo install wasm-bindgen-cli --version 0.2.125 --locked
./scripts/web.sh
npm pack ./target/web --pack-destination target
```

`target/abmseed-demo.html` はWasmを内蔵したデモです。Webサーバーで配信する場合は `target/demo/` 全体を使えます。ライブラリだけを使う場合は `target/web/` のESモジュールを読み込みます。

```js
import init, { Schelling } from "./abmseed.js";
await init();
const town = new Schelling(256, 256, 80, 30, 17n);
console.log(JSON.parse(town.step(100)));
const cells = town.snapshot();
town.free();
```

seedはBigInt、盤面はUint8Arrayです。初版のWasmは単一スレッドです。長時間の計算をブラウザで行うときは、1回の呼び出しを短くします。例えば `step(10)` を呼んだ後、次の呼び出しまで `await new Promise(requestAnimationFrame)` で描画を待てます。PythonとWasmからは組み込みモデルの条件を変更できます。独自モデルを公開する場合は各バインディングへの追加と再ビルドが必要です。

## 評価版の配布物を試す

[GitHub Actions](https://github.com/kent-tokyo/abmseed/actions/workflows/ci.yml) で、試すコミットに対応する成功済みの実行を開きます。macOS arm64 は `abmseed-macos-latest`、Linux x86_64 は `abmseed-ubuntu-24.04` をダウンロードして展開してください。wheelはPython 3.10以降で利用できます。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps ./wheels/abmseed-*.whl
.venv/bin/python -c 'import abmseed; print(abmseed.Schelling(19, 13, 80, 45, 17).step(1))'
npm install ./abmseed-wasm-0.1.0.tgz
```

デモは `abmseed-demo.html` をブラウザで直接開けます。Rustから使う場合は、配布物と同じコミットをチェックアウトし、`cargo test --locked` で確かめてください。

## 検証と現状

```sh
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
cargo run --locked -q -p abmseed-models --example reference > target/reference.json
python tests/python_smoke.py
node tests/wasm_smoke.mjs
```

最後の2本はビルド済みのwheelとWasmをRustの実行結果と照合します。PythonとJavaScriptは利用例とテスト、生成された接続コードに使っています。モデル、実験、ブラウザの盤面描画はRustで実装しています。

- [競合比較と次の12週間の実装計画](docs/competitive-roadmap.md)
- [計測条件・検証結果](docs/measurements.md)
- [開発計画](docs/abm-plan.md) にあるAPIの例は設計案です。現在使える呼び出しはこのREADMEを参照してください。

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

Rustの `compare_models` は任意の `Model` に対して同じseedの2条件を実行します。[富の交換モデルの例](crates/abmseed-models/examples/exchange_comparison.rs)では送金条件を変更します。重複seedは個別に保持し、欠測や非有限の差は区間計算から除外します。

分居モデルは実験条件を記録して再生できます。

```python
import abmseed
record = abmseed.create_record(256, 256, 80, [30, 40], 75, 100)
result = abmseed.replay_record(record)
print(result["first_decision"])
print(result["first_movement"])
share_a = result["baseline"]["same_neighbor_share"]
share_b = result["treatment"]["same_neighbor_share"]
print(share_b - share_a if share_a is not None and share_b is not None else None)
```

記録は形式・エンジン版、乱数方式、更新方法と初期盤面のFNV-1a指紋を保持します。指紋は再現性の確認用で、改ざん検出を保証する暗号学的ハッシュではありません。判断差と移動差は結果を調べる手がかりであり、最終結果の原因を単独で証明するものではありません。

独立したCargoプロジェクトからモデルを定義する例は `examples/external_model` にあります。 `cargo run --manifest-path examples/external_model/Cargo.toml` で、送金条件を変えたときのジニ係数の差と95%区間を計算できます。例では重複seedを別々に残し、欠測の件数も表示します。

## 障害物のある群集モデル

`Crowd` は各歩行者を円として扱い、指定した経由点を順に進みます。最後の点に到達すると退出時刻が記録されます。長方形の歩行領域内で、障害物と交差する経路は初期化時に拒否します。移動中は他の歩行者と重なる経路を止めます。

```python
import json
from pathlib import Path
import abmseed

scenario = json.loads(Path("tests/crowd.json").read_text())
crowd = abmseed.Crowd(json.dumps(scenario["config"]), json.dumps(scenario["people"]))
print(crowd.step(20))
print(crowd.snapshot())
```

Wasmでも `new Crowd(configJson, peopleJson)` で同じシナリオを作成できます。 `step` と `snapshot` はJSON文字列を返します。Rustでは `abmseed_models::Crowd::new` に `CrowdConfig` と `Vec<Pedestrian>` を渡します。

経由点は利用者が与えます。障害物の角では余裕を持たせた長方形で通過可否を判定します。衝突判定は全個体を調べ、混雑時には通行が止まることがあります。実施設の避難時間の予測については要検証です。

RustのCLIから記録をファイルに保存して再生できます。

```sh
cargo run --release --locked -q -p abmseed-models --example replay -- create 75 > experiment.json
cargo run --release --locked -q -p abmseed-models --example replay -- run < experiment.json
```


外部crateのモデルをPythonとWasmに組み込む例もあります。仮想環境でmaturinを導入し、Wasmのビルド環境を用意してから `./examples/external_model/verify-bindings.sh` を実行すると、外部モデルの100ステップ後の全残高とイベントの処理順を3環境で照合できます。

## ライセンス

[MIT](LICENSE-MIT) または [Apache-2.0](LICENSE-APACHE) のいずれかを選んで利用できます。
