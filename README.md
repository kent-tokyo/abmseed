# abmseed

経済・社会のエージェントベースモデルをRustで書き、同じ計算をネイティブ、WebAssembly、Pythonから実行するライブラリです。開発中のためAPIは変更されることがあります。レジストリには未公開です。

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

seedはBigInt、盤面はUint8Arrayです。初版のWasmは単一スレッドです。長時間の計算はアプリ側で分割してください。PythonとWasmからは組み込みモデルの条件を変更できます。独自モデルを公開する場合は各バインディングへの追加と再ビルドが必要です。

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
