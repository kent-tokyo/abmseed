# 組み込みモデルの数学的仕様

この文書は `abmseed-models` の5モデルについて、前提、状態、更新式、成り立つべき性質を定める。各性質の右に、それを検査する試験を記す。試験は実装と独立に書いた参照実装と照合する。参照実装は同じ乱数関数 `draw`・`sample` を使うが、近隣計算、競合解決、イベント順序は別のコードで行う。

記法: $[n] = \{0, \dots, n-1\}$。$\mathrm{draw}(\sigma, \tau, i, k)$ は seed $\sigma$、時刻 $\tau$、個体 $i$、系列 $k$ から決まる64ビット値。$\mathrm{sample}(\sigma, \tau, i, k, m)$ は $[m]$ 上の一様整数で、棄却法により偏りがない。どちらも純関数であり、同じ引数には常に同じ値を返す。

試験ファイルはすべて `crates/abmseed-models/tests/` にある。`properties.rs` は各モデルを1万件の生成ケースで検査する（[失敗の再現](#失敗の再現)）。

## Schelling 分居モデル

**前提**　幅 $W \ge 3$、高さ $H \ge 3$ のトーラス格子。セル値 $c(x) \in \{0, 1, 2\}$ で、0 は空き、1・2 は属性。閾値 $t \in \{0, \dots, 100\}$（整数パーセント）。個体IDは初期盤面で占有セルを行優先に並べた順に $0, 1, \dots$ と振る。

**近隣**　$N(x)$ は周期境界のムーア近傍8セル。個体 $i$ の位置 $p_i$ について

- 占有近隣数 $n_i = |\{y \in N(p_i) : c(y) \ne 0\}|$
- 同属性近隣数 $s_i = |\{y \in N(p_i) : c(y) = c(p_i)\}|$

**満足判定**　$n_i = 0$ なら満足。$n_i > 0$ なら $s_i / n_i < t / 100$ のとき不満。実装は整数式 $100 s_i < t\, n_i$ を使う。両者は $n_i > 0$ で同値であり、$n_i = 0$ では右辺が 0 なので常に偽となる。**閾値と等しい比率は満足**である。

**更新（同期）**　時刻 $\tau$ の盤面から以下を一度に計算する。

1. 空きセルを行優先に並べた列 $V$ を作る。
2. 不満かつ $V \neq \emptyset$ の個体 $i$ は $v_i = V[\mathrm{sample}(\sigma, \tau, i, 2, |V|)]$ を希望する。
3. 各空きセル $v$ について、希望者のうち $(\mathrm{draw}(\sigma, \tau, i, 3), -i)$ が辞書式最大の個体だけが移る。
4. 当選者は同時に移動し、元のセルは空く。$\tau \leftarrow \tau + 1$。

**成り立つ性質**

| 性質 | 試験 |
| --- | --- |
| $(n, s, t)$ の全4,545通りで整数判定と有理数の定義が一致し、等号は満足 | `schelling_exhaustive.rs` |
| 3×3の全19,683配置と長方形の境界で近隣数が座標計算と一致 | `reference.rs` |
| 全個体の位置と盤面が参照遷移と毎ステップ一致 | `reference.rs`、`properties.rs` |
| 人口と各属性の人数が不変 | `properties.rs` |
| 1セルに2人以上入らない。個体の属性はIDに固定 | `properties.rs` |
| 満足した個体は移動を希望しない。移動先は直前に空いていたセル | `schelling_exhaustive.rs`、`reference.rs` |
| 同じ初期盤面と seed から同じ軌跡。途中のチェックポイントから再開しても同じ | `properties.rs` |
| 並列実行（1・2・4スレッド）でも直列と同じ軌跡 | `reference.rs`、`schelling.rs` |

## Exchange 資産交換モデル

**前提**　個体数 $n \in [2, 2^{22}]$、残高 $b_i \in \mathbb{Z}_{\ge 0}$、送金条件 $m \ge 1$。新規作成時は全員 $b_i = 10$。チェックポイントからは $\sum b_i = 10n$ を満たす任意の配分を受け付ける。

**更新（同期）**　送金者集合 $G = \{i : b_i \ge m\}$。各 $i \in G$ は $k_i = \mathrm{sample}(\sigma, \tau, i, 4, n-1)$ を引き、受取人 $r_i = k_i + [k_i \ge i]$ に1を送る。$r_i \ne i$ である。

$$b_i' = b_i - [i \in G] + |\{j \in G : r_j = i\}|$$

**成り立つ性質**

| 性質 | 証明の要点 | 試験 |
| --- | --- | --- |
| 総資産保存 $\sum b_i' = \sum b_i$ | 送金1件ごとに $-1$ と $+1$ が1回ずつ | `properties.rs`、`economy.rs` |
| 非負性 $b_i' \ge \min(b_i, m-1) \ge 0$ | 送金者は $b_i \ge m$ から1減るだけ。非送金者は減らない | `properties.rs` |
| 残高が参照遷移と毎ステップ一致 | | `properties.rs` |
| ジニ係数 $G = \sum_{i,j} \lvert b_i - b_j \rvert / (2 n \sum b)$ と観測値が $10^{-12}$ 以内で一致し $[0, 1)$ に入る | | `properties.rs` |

## Market 離散イベント市場

**前提**　買い手 $B \le 10^6$ 人、初期在庫 $S_0$。イベントは入荷 $\mathrm{Restock}(q)$（優先度0）と購入 $\mathrm{Buy}(i)$（優先度1）。

**イベント順序**　予約はキー $(\text{時刻}, \text{優先度}, \text{登録番号})$ の昇順に取り出す。同時刻では入荷が購入より先、同じ優先度では登録順。過去の時刻には予約できない。

**更新**　時刻 $T$ のイベントを取り出すと現在時刻は $T$ になる。

- $\mathrm{Restock}(q)$: 在庫 $+q$、供給累計 $+q$。
- $\mathrm{Buy}(i)$: 在庫が正なら在庫 $-1$・販売 $+1$、0 なら欠品 $+1$。その後 $T + 1 + \mathrm{sample}(\sigma, T, i, 5, 32)$ に次の購入を予約する。
- 退出 $\mathrm{leave}(i)$: 予約中の購入を取り消し、以後 $i$ は現れない。2回目以降と範囲外は `false`。

**成り立つ性質**

| 性質 | 試験 |
| --- | --- |
| 在庫保存 $\text{在庫} + \text{販売} = S_0 + \text{供給累計}$ | `properties.rs`、`market_reference.rs` |
| 処理件数 $=$ 販売 $+$ 欠品 $+$ 入荷件数 | `properties.rs` |
| イベント列と集計が線形走査の参照キューと一致（取消・同時刻入荷を含む） | `properties.rs`、`market_reference.rs` |
| 時刻は単調非減少。退出した買い手は購入しない | `properties.rs` |
| 全員退出後に残るのは入荷だけ | `properties.rs` |

## Flock 群れモデル

**前提**　幅 $W$、高さ $H$ のトーラス上の連続空間。半径 $r \le \min(W, H)/2$、分離距離 $d_s \le r$、速度上限 $v_{\max}$、時間刻み $\Delta t$。

**近隣**　周期差分 $\delta(a, b; L) = ((b - a + L/2) \bmod L) - L/2$ で距離を測り、$\lVert \delta \rVert \le r$ の他個体を ID 昇順に並べる。

**更新（同期）**　近隣数 $k$、近隣への差分の和 $D$、近隣速度の和 $U$、分離項 $P = -\sum_{0 < \lVert \delta_j \rVert < d_s} \delta_j / \lVert \delta_j \rVert^2$ として

$$u = v + 0.01\, D / \max(k, 1) + 0.05\, (U / k - v)\,[k > 0] + 0.1\, P$$

$\lVert u \rVert > v_{\max}$ なら $u \leftarrow u\, v_{\max} / \lVert u \rVert$。位置は $(x + u \Delta t) \bmod (W, H)$。

**成り立つ性質**

| 性質 | 試験 |
| --- | --- |
| 格子索引による近隣検索が全探索と一致 | `properties.rs`、`flocking.rs` |
| 状態が全探索の参照更新とビット単位で一致 | `properties.rs` |
| 位置は $[0, W) \times [0, H)$、値は有限、速さは $v_{\max} + 10^{-12}$ 以下 | `properties.rs` |
| 個体数不変、整列度は $[0, 1]$、チェックポイントで状態が変わらない | `properties.rs`、`flock_checkpoint.rs` |

## Crowd 群集避難モデル

**前提**　大きさ $(W, H)$ の部屋、歩行者半径 $\rho$、速さ $v$、時間刻み $\Delta t$、軸平行の障害物。障害物は内部で $\rho$ だけ膨らませる。各歩行者は開始点と経由点列を持ち、最後の点が出口。開始点と経由点は $[\rho, W - \rho] \times [\rho, H - \rho]$ にあり、経路の線分は膨らませた障害物と交わらず、開始位置どうしの距離は $2\rho$ 以上。

**更新（逐次）**　時刻 $\tau$ では ID を $\tau \bmod n$ から巡回する順に処理する。未退出の歩行者は次の経由点 $g$ へ最大 $v \Delta t$ 進む。移動の線分が、その時点で未退出の他者の位置から $2\rho$ 未満を通るなら停止し、停止数に数える。経由点に着けば次へ進み、出口に着けば退出時刻 $\tau + 1$ を記録する。

**成り立つ性質**

| 性質 | 試験 |
| --- | --- |
| 状態と停止数が参照実装と一致 | `properties.rs` |
| 未退出の歩行者どうしの距離は常に $2\rho$ 以上 | `properties.rs`、`crowd.rs` |
| 部屋の外や膨らませた障害物の内部に入らない | `properties.rs`、`crowd.rs` |
| 1ステップの移動距離は $v \Delta t$ 以下。経由点番号は単調増加 | `properties.rs` |
| 退出は一度だけで、位置は出口。未退出 $+$ 退出 $=$ 総数 | `properties.rs` |

浮動小数の比較では、幾何的な性質に $10^{-9}$ の許容幅を設ける。参照実装との照合は完全一致で行う。

## 失敗の再現

`properties.rs` の入力は `(実行seed, ケース番号)` だけから決まる。失敗すると、seed、ケース番号、入力全体、エラーを `target/tmp/property-failures/<試験名>.txt` に保存し、そのケースだけを再実行するコマンドを表示する。

```sh
ABMSEED_PROPERTY_SEED=0x61626d7365656421 ABMSEED_PROPERTY_CASE=1234 \
  cargo test -p abmseed-models --test properties -- --exact schelling_matches_reference_and_conserves_population
```

| 環境変数 | 意味 | 既定値 |
| --- | --- | --- |
| `ABMSEED_PROPERTY_SEED` | 実行seed（10進または `0x` 付き16進） | `0x61626d7365656421` |
| `ABMSEED_PROPERTY_CASES` | ケース数 | 10,000 |
| `ABMSEED_PROPERTY_CASE` | 指定したケースだけを実行 | なし |

CIで失敗した場合は、保存したファイルを成果物 `property-failures-<OS>` として残す。seed を変えて長時間探索するには、例えば `ABMSEED_PROPERTY_SEED=7 ABMSEED_PROPERTY_CASES=300000 cargo test --release -p abmseed-models --test properties` を実行する。

## 検証していない範囲

- 性質は有限個の生成ケースと小さな状態空間で確かめたもので、まだ形式証明ではない。証明はPhase 3で扱う。
- 時刻が `u64` の上限に近い場合の桁あふれは、生成ケースから外している。
- Flock と Crowd の浮動小数の結果は、同じビルドの参照実装とは完全一致するが、異なる環境や最適化設定の間では照合していない。
