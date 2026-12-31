# 組み込みモデルの数学的仕様

この文書は `abmseed-models` の組み込みモデルについて、前提、状態、更新式、成り立つべき性質を定める。各性質の右に、それを検査する試験を記す。試験は実装と独立に書いた参照実装と照合する。参照実装は同じ乱数関数 `draw`・`sample` を使うが、近隣計算、競合解決、イベント順序は別のコードで行う。

記法: $[n] = \{0, \dots, n-1\}$。$\mathrm{draw}(\sigma, \tau, i, k)$ は seed $\sigma$、時刻 $\tau$、個体 $i$、系列 $k$ から決まる64ビット値。$\mathrm{sample}(\sigma, \tau, i, k, m)$ は $[m]$ 上の一様整数で、棄却法により偏りがない。どちらも純関数であり、同じ引数には常に同じ値を返す。

モデルごとの検証状況と実験記録の一覧は[検証状況カタログ](verification-catalog.md)にある。試験ファイルはすべて `crates/abmseed-models/tests/` にある。`properties.rs` は既存5モデルを、`analytic_models.rs` は[理論値と比較できる4モデル](#理論値と比較できるモデル)を、それぞれ1万件の生成ケースで検査する（[失敗の再現](#失敗の再現)）。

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
| 変化した場所だけの更新が全体の計算と毎ステップ一致 | `schelling.rs` |

## Exchange 資産交換モデル

**前提**　個体数 $n \in [2, 2^{26}]$（WebAssembly は $2^{22}$ まで）、残高 $b_i \in \mathbb{Z}_{\ge 0}$、送金条件 $m \ge 1$。新規作成時は全員 $b_i = 10$。チェックポイントからは $\sum b_i = 10n$ を満たす任意の配分を受け付ける。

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

**時刻境界まで進める**　`run_until(t)`（Rust・Python・Wasm 共通）は時刻 $\le t$ のイベントをすべて上の順序で処理し、$t$ より後のイベントは予約に残したまま現在時刻を $t$ にする。`run_events(n)` の挙動は変わらない。

- 戻り値は `run_events` と同じ集計。`time` は最後のイベント時刻ではなく境界 $t$ になる（イベントの間でも $t$）。
- 予約が空でも時刻は $t$ に進む。$t$ が現在時刻より前ならエラーで、状態は変わらない。
- 同じ $t$ で繰り返し呼ぶと、前回以降に時刻 $t$ へ追加された入荷だけを処理する。その後の入荷は $t$ 以上にしか予約できない。
- 時刻は `u64` のまま受け渡す（Python は `int`、Wasm は `BigInt`）。Wasm の JSON 集計は数値なので $2^{53}$ を超える時刻は `time()`（`BigInt`）で読む。

**成り立つ性質**

| 性質 | 試験 |
| --- | --- |
| 在庫保存 $\text{在庫} + \text{販売} = S_0 + \text{供給累計}$ | `properties.rs`、`market_reference.rs` |
| 処理件数 $=$ 販売 $+$ 欠品 $+$ 入荷件数 | `properties.rs` |
| イベント列と集計が線形走査の参照キューと一致（取消・同時刻入荷を含む） | `properties.rs`、`market_reference.rs` |
| 時刻は単調非減少。退出した買い手は購入しない | `properties.rs` |
| 全員退出後に残るのは入荷だけ | `properties.rs` |
| `run_until(t)` の集計が参照イベント列の時刻 $\le t$ の部分と一致し、続きのイベント列も一致（同時刻の入荷・購入、空の予約、同じ境界の再実行、過去の境界を含む） | `market_reference.rs`、`economy.rs` |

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

## 理論値と比較できるモデル

以下の4モデルは、厳密解や既知の理論値と比べられる。Rust・Python・Wasmから同じ名前で使える（`RandomWalk`、`Voter`、`Ising`、`Percolation`。各クラスに `step`、`step_series`、`observe`、`snapshot` などがある）。3環境の結果は `examples/reference.rs` の出力と完全一致することをCIで確かめる。

検証は3段階で行う。

1. **参照遷移**　1万件の生成ケースで、更新規則を独立に書いた参照実装と毎ステップ一致させる。
2. **厳密解**　小さな状態空間を全列挙し、整数または有理数で厳密に確かめる。
3. **統計的比較**　基準は事前に固定する。推定値と理論値の差が標準誤差の4倍以内なら合格とする（1回あたりの誤警報確率は約 $6 \times 10^{-5}$）。有限サイズの影響がある比較では、許容幅を先に定める。seed を固定するので、CIの結果は毎回同じになる。

図は `cargo run --release -p abmseed-models --example analytic_figures > target/analytic.json` と `python3 scripts/plot-analytic-figures.py target/analytic.json docs/figures` で再生成できる。

### Random Walk 単純ランダムウォーク

**前提**　$W$ 人の歩行者が $\mathbb{Z}^d$（$d \in \{1, 2, 3\}$）の原点から出発する。

**更新**　歩行者 $i$ は $k = \mathrm{sample}(\sigma, \tau, i, 10, 2d)$ を引き、軸 $\lfloor k/2 \rfloor$ の方向に、$k$ が偶数なら $+1$、奇数なら $-1$ 進む。各ステップは独立で、$2d$ 方向が等確率になる。

**理論**　$\mathbb{E}[X_t] = 0$、$\mathbb{E}\lVert X_t \rVert^2 = t$。各座標の分散は $t/d$。

| 性質 | 試験 |
| --- | --- |
| 位置と観測値が参照遷移と一致し、1ステップの移動は $L^1$ 距離1 | `random_walk_matches_reference_transition` |
| $d = 1, 2, 3$、$t \le 8$ の全 $(2d)^t$ 経路で $\sum X_t = 0$、$\sum \lVert X_t \rVert^2 = t (2d)^t$ を整数で確認 | `random_walk_exact_moments_by_enumeration` |
| 2次元4万人の8ステップ後の分布が厳密分布とカイ二乗適合（上側4σ相当） | `random_walk_distribution_matches_exact_law` |
| 2万人・100ステップで平均変位と平均二乗変位が理論値の4標準誤差以内 | `random_walk_moments_match_theory` |

![平均二乗変位は d によらず t に一致する](figures/random-walk-msd.svg)

### Voter 投票者モデル

**前提**　$W \times H$（各3以上）のトーラス格子、意見 $o \in \{0, 1\}$。`new` は $\lfloor WH \cdot \rho_0 \rfloor$ 人に意見1を割り当て、seed 付きの Fisher-Yates 法で並べる。

**更新（同期）**　全員が同時に、ムーア近傍8人から $\mathrm{sample}(\sigma, \tau, i, 11, 8)$ 番目の相手を選び、その意見を写す。

**理論**　各セルの次数が等しいので、意見1の割合 $\rho_t$ はマルチンゲールになる。

$$\mathbb{E}[\rho_{t+1} \mid \rho_t] = \frac{1}{N} \sum_i \frac{1}{8} \sum_{j \in N(i)} o_j = \rho_t$$

全員一致は吸収状態で、どの状態からも到達できる。したがって任意停止定理から、意見1で一致する確率は初期割合 $\rho_0$ に等しい。

| 性質 | 試験 |
| --- | --- |
| 意見、意見1の人数、異なる意見の隣接組数、一致判定が参照遷移と一致。一致は吸収 | `voter_matches_reference_transition` |
| 3×3の全512状態の遷移を整数重み $8^9 P(s, s')$ で列挙し、全確率、マルチンゲール等式、吸収状態、全状態からの到達可能性を厳密に確認 | `voter_density_is_an_exact_martingale_on_3x3` |
| 3×3・4×4・5×5で、意見1で一致した割合が $\rho_0$ の4標準誤差以内 | `voter_consensus_probability_equals_initial_density` |

![一致確率は初期割合に一致する](figures/voter-consensus.svg)

### Ising イジングモデル

**前提**　幅・高さが偶数のトーラス格子上のスピン $s_i \in \{-1, +1\}$。結合定数 $J = 1$、外部磁場 $h$、温度 $T > 0$。エネルギーは

$$E(s) = -\sum_{\langle ij \rangle} s_i s_j - h \sum_i s_i$$

で、$\langle ij \rangle$ は上下左右の隣接 $2N$ 組を1回ずつ数える。

**更新**　1ステップは市松模様の1掃引とする。$x + y$ が偶数のサイトを現在の状態から更新し、次に奇数のサイトを更新する。同じ色のサイトは隣接しないので、更新の順序は結果に影響しない。熱浴法では、局所場 $\ell_i = \sum_{j \sim i} s_j + h$ に対して

$$P(s_i = +1) = \frac{1}{1 + e^{-2\ell_i/T}}$$

とし、$u = \lfloor \mathrm{draw}(\sigma, \tau, i, 12) / 2^{11} \rfloor / 2^{53} < P$ なら $+1$ にする。

**理論**　1サイトの更新はボルツマン分布 $\pi(s) \propto e^{-E(s)/T}$ に対して詳細つり合いを満たす。その合成である掃引も $\pi$ を不変にする。無限格子の自発磁化は、$T < T_c = 2 / \ln(1 + \sqrt{2}) \approx 2.269$ で Yang (1952) の式 $M = (1 - \sinh^{-4}(2/T))^{1/8}$ に従う。

| 性質 | 試験 |
| --- | --- |
| スピン、エネルギー、磁化が参照遷移と一致 | `ising_matches_reference_transition` |
| 1サイトの熱浴確率が詳細つり合いを満たす | `ising_heat_bath_satisfies_detailed_balance` |
| 2×2・4×2・2×4・4×4の全状態で、厳密なボルツマン分布を1掃引に通しても $10^{-12}$ 以内で変わらない | `ising_sweep_leaves_boltzmann_distribution_invariant` |
| 4×4の $\langle e \rangle$ と $\langle \lvert m \rvert \rangle$ が、65,536状態の全列挙による厳密値の4標準誤差（100区間のバッチ平均）以内 | `ising_4x4_averages_match_exact_enumeration` |
| 32×32、$T = 1.5, 1.8$ の $\langle \lvert m \rvert \rangle$ が Yang の式と0.01以内（有限サイズの許容幅） | `ising_spontaneous_magnetization_matches_yang` |

![低温では Yang の式に沿い、T_c 付近で急に下がる](figures/ising-magnetization.svg)

### Percolation サイトパーコレーション

**前提**　$W \times H$ の正方格子で境界は開放。上下左右に隣接する開サイトを同じクラスターとみなす。

**更新**　初期化時に seed 付きの Fisher-Yates 法でサイトの順列を作り、1ステップごとに次のサイトを開く（Newman-Ziff 法）。$k$ ステップ後の開集合は、$k$ 個のサイトの一様ランダムな部分集合になる。クラスターは union-find で管理する。上端から下端への経路の判定には、仮想ノード付きの別の union-find を使う（同じ union-find に仮想ノードを入れると、境界に触れる別々のクラスターが合流して数えられてしまう。この誤りはプロパティ試験で見つけた）。

**理論**　$k$ サイトが開いているとき、上下をつなぐ確率は $N_{\text{span}}(k) / \binom{N}{k}$。占有確率 $p$ では $P_{\text{span}}(p) = \sum_k N_{\text{span}}(k)\, p^k (1-p)^{N-k}$。正方格子のサイトパーコレーションの臨界点は数値的に $p_c \approx 0.592746$ と知られる。

| 性質 | 試験 |
| --- | --- |
| 全ステップでクラスター数、最大クラスター、貫通、ラベルが幅優先探索と一致 | `percolation_matches_breadth_first_clusters` |
| 3×3では3個未満で貫通せず、3個で貫通するのは縦3列の3通り | `percolation_spanning_matches_exact_enumeration` |
| 4×4の全65,536配置から $N_{\text{span}}(k)$ を数え、2万回の試行の貫通割合が各 $k$ で4標準誤差以内 | 同上 |
| 48×48で最初に貫通したときの占有率の平均が $p_c$ の±0.02以内（有限サイズの許容幅） | `percolation_threshold_is_near_known_value` |

![格子が大きいほど p_c 付近で急に立ち上がる](figures/percolation-spanning.svg)

### 既存モデルの性能

4モデルは新しいファイルに追加し、既存モデルのコードと乱数系列（系列番号2〜5）は変えていない。新モデルは系列番号10〜13と110番台を使う。既存の `reference.json` の値と既存の試験結果は変わらない。

## Langton's ant ラングトンのアリ

**前提**　幅 $W \ge 3$、高さ $H \ge 3$ のトーラス格子。セルの色は $[k]$（$k$ は規則の文字数、2〜16）で、初期値はすべて0。個体 $i$ は位置と向き（北・東・南・西）を持つ。同じセルに複数の個体がいてもよい。乱数は使わない。

**更新（逐次）**　1ステップで ID 順に1匹ずつ次を行う。足元の色 $c$ の文字に従って向きを変える（`R` 右90度、`L` 左90度、`N` 直進、`U` 反転）。セルの色を $(c + 1) \bmod k$ にする。向いた方向へ1セル進む。`RL` が古典的なラングトンのアリ（白で右、黒で左）。

| 性質 | 試験（`langton.rs`） |
| --- | --- |
| 2,000件の生成ケースで、個体の位置と盤面が座標写像による参照遷移と毎ステップ一致 | `matches_reference_transition` |
| 256×256の白紙から1匹で始めると、9,977ステップ目から104ステップごとに斜めへ2セルずつ進み、色付きセルが12増える | `highway_appears_at_step_9977` |

後者は有限の実行で観測した事実であり、任意の初期配置で規則的な帯（ハイウェイ）が現れるという予想の証明ではない。

## CellularAutomaton 二状態セルオートマトン

**前提**　幅・高さ3以上の格子。セルは0（死）か1（生）。規則は `B3/S23`（ライフゲーム）の形で、誕生と生存を起こす生きた近隣数（0〜8）を指定する。格子の外の近隣は境界条件に従う: `periodic`（反対側）、`fixed`（端のセル）、`reflective`（鏡映。距離1では `fixed` と同じ）、`absorbing`（常に死）。初期状態を乱数で作る場合は系列14を使う。

**更新（同期）**　全セルの生きた近隣数を同じ時刻の盤面から数え、規則を一度に適用する。

| 性質 | 試験（`spatial_models.rs`） |
| --- | --- |
| 4つの境界条件で参照遷移と毎ステップ一致 | `automaton_matches_reference_transition` |
| ブリンカーは周期2、グライダーは4ステップで (1, 1) 進む | `life_patterns` |

## UnboundedAnt と空間の部品

`UnboundedAnt` はラングトンのアリを無限平面（`SparseGrid`、色が0でないセルだけを保持）で動かす。端に達しない限り `LangtonsAnt` と同じ結果になる（`unbounded_ant_matches_torus_before_wrapping`）。

`Field2D` の拡散は各セルが値の $1 - r$ を残し、$r/4$ を上下左右へ渡す。`absorbing` 以外の境界では総量が保存し、蒸発は全体を $1 - e$ 倍する。`Trajectory::cycle` は記録した移動の末尾が3回以上くり返す最短の周期を返す。記録した範囲の性質であり、その後も続くことの証明ではない。

## Traffic 交通流（Nagel–Schreckenberg）

**前提**　長さ $L$ の環状1車線、車 $N \le L$ 台、最高速度 $v_{\max}$、減速確率 $p$（整数パーセント）。初期位置は系列115で重ならないように選び、速度は0。

**更新（同期）**　各車は前の車との空きセル数 $g$ に対し $v \leftarrow \min(v + 1, v_{\max}, g)$、次に $v > 0$ なら確率 $p$（系列15）で $v - 1$、そして $x \leftarrow (x + v) \bmod L$。

| 性質 | 試験（`traffic_foraging.rs`） |
| --- | --- |
| 2,000件の生成ケースで、道路の占有配列から空きを数える参照遷移と一致し、車は重ならない | `traffic_matches_cell_by_cell_reference` |
| $p = 0$ の定常流量は $\min(\rho v_{\max}, 1 - \rho)$ | `deterministic_traffic_reaches_the_theoretical_flow` |

## AntForaging アリの採餌

**前提**　閉じた格子の中央に巣、周囲に餌。アリは位置、8方向の向き、餌を持つかどうかを持つ。

**更新（逐次）**　ID 順に1匹ずつ動く。餌を持つアリは今のセルにフェロモンを1置き、巣に最も近い隣へ進む。探索中のアリは前方・左前・右前のうちフェロモンが最大のセルへ進む（同じ値なら系列116で選び、10%の確率（系列16）で3方向から無作為に選ぶ）。餌のセルに着くと1単位を持って反転し、巣に着くと置いて反転する。全員が動いた後、フェロモンを蒸発させてから4近傍へ拡散する（境界は鏡映）。

| 性質 | 試験（`traffic_foraging.rs`） |
| --- | --- |
| 残りの餌 + 運搬中 + 納品数が常に初期の餌の量に等しい。同じ seed で同じ軌跡 | `foraging_conserves_food_and_delivers_it` |

## Flock の係数

結合・整列・分離の係数は `set_weights` で変えられる。既定値は 0.01、0.05、0.1 で、上の更新式と同じ結果になる（`flock_weights_default_to_the_previous_behavior`）。

## Sugarscape 資源と富の分配

**前提**　トーラス格子に2つの砂糖の山があり、各セルの容量は0〜4。エージェントは位置、富、視野1〜6、代謝1〜3を持ち、1セルに1人まで。

**更新（逐次）**　各セルの砂糖が1回復し（容量まで）、系列17の乱数順に各エージェントが上下左右の視野内で砂糖が最も多い空きセル（同量なら近い方、残りは系列217）へ移り、砂糖を集めて代謝を払う。払えなければ死ぬ。最後に各人の富の `tax` パーセント（切り捨て）を集め、集めた額の `redistribution` パーセントを生存者に均等に配る（端数と残りは国庫）。

| 性質 | 試験 |
| --- | --- |
| 課税と再分配で「富の合計 + 国庫」が変わらない | `tax_and_redistribution_conserve_wealth` |
| 1セルに1人以下、ジニ係数は $[0, 1)$、同じ seed で同じ結果 | `sugarscape_is_reproducible_and_keeps_one_agent_per_cell` |

## MinorityGame 少数派ゲーム

**前提**　奇数 $N$ 人、記憶 $m$、各自 $S$ 個の無作為な戦略表（長さ $2^m$）。

**更新（同期）**　各自が得点最大の戦略（同点は系列18）に従って0か1を選ぶ。少ない側が勝ち、勝ち側を予測した戦略すべてに1点を加え、勝ち側を履歴に追加する。

| 性質 | 試験 |
| --- | --- |
| 勝者数は毎回、少ない側の人数（$N/2$ 未満） | `minority_winners_are_fewer_than_half` |

## EvolutionaryGame 進化ゲーム

**前提**　よく混ざった $N$ 個体、2戦略の対称ゲーム、利得行列 $\begin{pmatrix} a & b \\ c & d \end{pmatrix}$、突然変異率 $\mu$。

**更新（同期）**　各戦略の適応度は現在の割合に対する期待利得。各個体は無作為に選んだ他の1個体を見て、利得差が正なら差 ÷（利得の最大 − 最小）の確率で真似る。その後、確率 $\mu$ で戦略を反転する。

| 性質 | 試験 |
| --- | --- |
| タカ・ハト（価値2、費用6）でタカの割合が理論値 $1/3$ の±0.02に落ち着く。支配戦略は集団を占める | `hawk_dove_settles_near_the_mixed_equilibrium` |

## Sandpile 砂山モデル

**前提**　$W \times H$ の開放境界の格子。安定な高さは0〜3。

**更新**　系列20で無作為に選んだセルに1粒を加える。高さ4以上のセルは4粒を失い、上下左右に1粒ずつ渡す（端から出た分は失われる）。全セルが安定するまで繰り返す。結果は崩す順序によらない（アーベル性）。

| 性質 | 試験 |
| --- | --- |
| 2×2 の再帰状態は $\det\Delta = 192$ 個（全数） | `sandpile_recurrent_states_match_the_matrix_tree_count` |
| 加える順序によらず同じ状態。盤上の砂 + 失われた砂が保存 | `sandpile_is_abelian_and_conserves_grains` |
| 定常状態の平均雪崩サイズが $\frac1N\sum_{ij}(\Delta^{-1})_{ij}$（Dhar）と2%以内 | `sandpile_mean_avalanche_matches_dhar` |

## Epidemic 感染症モデル（SIR / SIRS）

**前提**　$W \times H$（各3以上）のトーラス格子、ムーア近傍。状態は未感染0、感染1、回復2。

**更新（同期）**　感染者が $k$ 人隣接する未感染者は確率 $1-(1-\beta)^k$ で感染する。感染者は確率 $\gamma$ で回復し、回復者は確率 $\xi$ で未感染に戻る（$\xi=0$ で SIR）。乱数は系列21、初期配置は系列121。

| 性質 | 試験 |
| --- | --- |
| 3×3（全員が隣接）で $\gamma=1$ の最終規模分布が Reed–Frost の厳密分布の4標準誤差以内 | `epidemic_final_size_matches_reed_frost` |
| 人数の保存、状態は S→I→R→S の順にだけ進む | `epidemic_counts_and_waning_are_consistent` |

## PreferentialAttachment 優先的選択

**前提**　$m+1$ 個の完全グラフから始め、目標の頂点数まで増やす。

**更新**　1ステップで頂点を1つ加え、次数に比例する確率で選んだ相異なる $m$ 個の頂点と結ぶ（系列22。重複は引き直す）。

| 性質 | 試験 |
| --- | --- |
| $m=1$ の次数分布の期待値が厳密な漸化式の4標準誤差以内 | `preferential_attachment_degrees_follow_the_exact_recursion` |
| 自己ループと多重辺がなく、次数の合計は辺数の2倍 | `preferential_attachment_builds_a_simple_graph` |

## CulturalDissemination 文化の伝播（Axelrod）

**前提**　開放境界の $W \times H$ 格子（2セル以上）、4近傍。各セルは $F$ 個の特徴を持ち、各特徴は $q$ 通り。

**更新（逐次）**　1ステップはセル数と同じ回数の交流。無作為なセルが無作為な隣を選び、一致する特徴の割合に等しい確率で、異なる特徴を1つ写す（系列23、123、223、323。初期値は423）。

| 性質 | 試験 |
| --- | --- |
| 2セルが同じ文化になる確率は $1-(1-1/q)^F$（4標準誤差以内） | `two_sites_agree_exactly_when_they_start_with_a_shared_trait` |
| 交流できる境界がなくなると状態は変わらない | `culture_freezes_when_no_bond_is_active` |

## BoundedConfidence 有界信頼の意見形成（Deffuant）

**前提**　意見は $0$ から $10^6$ の整数（$10^6$ が1）。

**更新（逐次）**　1ステップは $\lfloor N/2 \rfloor$ 組の出会い。差が閾値以下なら、双方が差の `rate` パーセント（0に向けて切り捨て）だけ歩み寄る（系列24、124。初期値は224）。

| 性質 | 試験 |
| --- | --- |
| 意見の合計が厳密に一定で、意見の幅は広がらない | `bounded_confidence_conserves_the_sum_and_never_widens` |
| 閾値1なら初期平均で合意し、閾値0なら変化しない | `open_confidence_reaches_consensus_at_the_initial_mean` |

## ThresholdCascade 閾値モデル（Granovetter）

**前提**　各人の閾値は、参加に必要な他の参加者数。最初は誰も参加していない。乱数の閾値は系列25。

**更新（同期）**　閾値が現在の参加者数以下の人が一斉に加わり、やめることはない。

| 性質 | 試験 |
| --- | --- |
| 閾値0〜99の100人は全員参加し、閾値1の人を2にすると1人で止まる | `granovetter_one_changed_threshold_stops_the_riot` |
| 5人の全 $6^5$ 通りで、最小不動点に到達する | `cascade_ends_at_the_least_fixed_point_for_every_small_society` |

## DoubleAuction 連続ダブルオークション（Gode–Sunder）

**前提**　買い手は価値 $v$ の1単位を求め、売り手は費用 $c$ の1単位を持つ。価値と費用は1から上限価格の整数（系列226）。

**更新（逐次）**　1ステップで市場に残る1人（系列26）が呼び値（系列126）を出す。予算制約ありの場合、買値は $[1, v]$、売値は $[c, \text{上限}]$ の一様乱数。最良の反対呼び値と交差すれば、先に出ていた値段で成立して板を消す。

| 性質 | 試験 |
| --- | --- |
| 最大余剰が全マッチングの列挙と一致し、実現余剰はそれを超えない | `auction_maximum_surplus_matches_exhaustive_matching` |
| 予算制約があると平均効率が0.9超、ないと0.5未満 | `budget_constrained_zero_intelligence_traders_are_efficient` |

## Herding 群集行動（Kirman）

**前提**　$N$ 人が2つの意見のどちらかを持つ。

**更新（逐次）**　1ステップで無作為な1人が、確率 $\varepsilon$ で意見を変え、そうでなければ他の1人に会い、意見が違えば確率 $\delta$ で合わせる（系列27、127、227）。

| 性質 | 試験 |
| --- | --- |
| 意見1の人数の分布が、出生死滅連鎖の厳密な分布の4標準誤差以内 | `herding_follows_the_exact_birth_death_chain` |

## SpatialDilemma 空間囚人のジレンマ（Nowak–May）

**前提**　$W \times H$（各3以上）のトーラス格子、ムーア近傍と自分。利得は協力どうし1、協力者を裏切ると $b$、ほかは0。$b$ は100倍の整数 `temptation` で与える。

**更新（同期）**　全員の得点を計算し、近傍（自分を含む）で最高点の手をまねる。協力と裏切りの最高点が同じなら自分の手を保つ。初期配置は系列28。

| 性質 | 試験 |
| --- | --- |
| 浮動小数点で書いた素朴な実装と毎ステップ一致 | `dilemma_matches_the_reference_update` |
| $1.8<b<2$ で協力者の割合が $12\ln 2-8 \approx 0.318$ の±0.03 | `dilemma_cooperation_settles_near_the_nowak_may_value` |

## 形式証明

Exchange の総資産保存と非負性、Schelling の整数判定と有理数の定義の同値性・人口保存・移動先の一意性、Market の在庫保存は Lean 4 で証明した（`sorry` なし、標準公理のみ）。定理と Rust 実装・試験の対応、モデル化の方針、証明していない範囲は [formal/README.md](../formal/README.md) にまとめた。

## 失敗の再現

`properties.rs` と `analytic_models.rs` の入力は `(実行seed, ケース番号)` だけから決まる。失敗すると、seed、ケース番号、入力全体、エラーを `target/tmp/property-failures/<試験名>.txt` に保存し、そのケースだけを再実行するコマンドを表示する。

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

- 試験は有限個の生成ケースと小さな状態空間で確かめたものである。形式証明は[6つの性質](../formal/README.md#定理と実装試験の対応)だけで、Lean の定義と Rust 実装の対応は試験で確かめる。
- 時刻が `u64` の上限に近い場合の桁あふれは、生成ケースから外している。
- 統計的比較は固定した seed での1回の評価であり、長時間の探索ではない。Ising の臨界点付近（$T \approx T_c$）は自己相関が長く、4×4の厳密値との比較だけで確かめている。
- Flock と Crowd の浮動小数の結果は、同じビルドの参照実装とは完全一致するが、異なる環境や最適化設定の間では照合していない。
