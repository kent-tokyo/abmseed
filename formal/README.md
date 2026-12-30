# Lean による形式証明

**English summary.** This Lake project proves 65 theorems about the [abmseed](../README.md) agent-based models in Lean 4, with no Mathlib dependency and no `sorry`: wealth and inventory conservation, Schelling segregation move resolution, posted and bargained prices, loan repayment, the voter-model martingale, unbiased range sampling, traffic without collisions, torus neighborhoods, reversibility of Langton's ant, the abelian property of the sandpile, threshold cascades, double-auction price limits, preferential attachment, order-independent bulk moves and unique agent ids, and absorbing states of further models. `check-axioms.sh` builds the proofs and rejects non-standard axioms. The proofs cover the mathematical specifications, not the Rust code itself, which is compared with test vectors generated from the same Lean definitions. TLA+ specifications are in [`tla/`](tla). The rest of this page is in Japanese.

[数学的仕様書](../docs/model-specifications.md)のうち、Exchange・Schelling・Market・Voter と、[市場エンジン](../docs/market-engine.md)の価格規則・融資、乱数の範囲変換、交通、格子、砂山、しきい値連鎖、ダブルオークション、優先的選択、文化の伝播、空間ジレンマ、群集行動、感染症の中心となる性質を Lean 4 で証明する。Lean 本体（`lean-toolchain` で固定）だけを使い、Mathlib などの外部依存はない。

```sh
# elan をインストール済みなら
formal/check-axioms.sh
```

`lake build` で全証明を検査した後、`CheckAxioms.lean` で各定理が依存する公理を表示する。`propext`・`Classical.choice`・`Quot.sound`（Lean の標準公理）以外、特に `sorryAx` が現れたら失敗する。CI（`.github/workflows/lean.yml`）は `formal/` が変わったときだけ動き、下の TLA+ の検査も実行する。

## 定理と実装・試験の対応

| # | 仕様書の性質 | Lean の定理 | Rust 実装 | 実装側の試験 |
| --- | --- | --- | --- | --- |
| 1 | Exchange の総資産保存 $\sum b_i' = \sum b_i$ | `Exchange.total_conserved` | `Exchange::step`（`economy.rs`） | `properties.rs`、`economy.rs` |
| 2 | Exchange の非負性 $b_i' \ge \min(b_i, m-1)$、減算が切り捨てにならない | `Exchange.lower_bound` | 同上 | `properties.rs` |
| 3 | Schelling の整数判定 $100s < tn$ と有理数 $s/n < t/100$ の同値（$n>0$）、$n=0$ は満足、等号は満足 | `Schelling.unhappy_iff_ratio`、`isolated_satisfied`、`equal_ratio_satisfied` | `Schelling::unhappy`（`schelling.rs`） | `schelling_exhaustive.rs` |
| 4 | Schelling の人口保存（各属性と空きセルの数が移動の前後で不変） | `Schelling.count_applyMoves` | `Schelling::apply` の `cells.swap` | `properties.rs` |
| 5 | Schelling の移動先の一意性（1セルに勝者は1人、1人の移動先は1つ、走査順に依らない） | `Schelling.winner_unique`、`resolve_spec`、`winner_single_target` | `Schelling::resolve` | `reference.rs`、`schelling.rs`（並列一致） |
| 6 | Market の在庫保存 $\text{在庫} + \text{販売} = S_0 + \text{供給累計}$、処理件数 $=$ 販売 $+$ 欠品 $+$ 入荷件数 | `Market.inventory_conserved` | `Market::next_event`（`economy.rs`） | `properties.rs`、`market_reference.rs` |

| 7 | 市場エンジンの個別合理性: 売り手の留保価格 ≤ 成約価格 ≤ min(ask, 買い手の留保価格) | `Price.posted_bounds`、`Price.bargain_bounds` | `PriceRule::price`（`config.rs`） | `abmseed-market/tests/properties.rs` |
| 8–9 | 交渉が不成立となるのは買い手の留保価格 < 売り手の留保価格のときだけ、買い手の交渉力が増えても価格は上がらない | `Price.bargain_none_iff`、`bargain_antitone` | 同上 | `bargaining_prices_are_bounded_and_monotone` |
| 10–11 | 値下げで ask は増えず留保価格を下回らない、参照価格を一度に飛び越えない | `Price.markdown_bounds`、`markdown_stops_at_reference` | `markdown`（`engine.rs`） | `properties.rs` |
| 12 | 買い手の価格改定は下がらず上限を超えない | `Price.raise_bounds` | `SearchMarket::raise_buyers` | `properties.rs` |
| 13–14 | Voter の1の個数は期待値が保存され、全員一致は吸収状態 | `Voter.ones_martingale`、`consensus_absorbing` | `Voter::step`（`voter.rs`） | `analytic_models.rs` |
| 15 | 乱数の範囲変換に偏りがない: どの結果 $v <$ bound にも、受理される 32 ビット値がちょうど $\lfloor 2^{32}/\text{bound} \rfloor$ 個対応する | `Sample.accept_iff`、`Sample.uniform`、`Sample.uniform_window`、`Sample.result_lt` | `RandomStream::sample`（`abmseed-core`） | `lean_vectors.rs` |
| 16 | 定額返済額は最初の利息以上で、割引率の分母は 0 にならない | `Finance.discount_lt_one`、`interest_le_annuity` | `annuity_payment`（`finance.rs`） | `lean_vectors.rs`、`finance_properties.rs` |
| 17 | 返済で残高は元本ぶんだけ減り、`due()` は `pay()` の支払額と一致し、期間末に完済する | `Finance.Loan.pay_balance`、`due_eq_paid`、`covers_pay`、`repaid_after_term` | `Loan`（`finance.rs`） | 同上 |
| 18 | 借入額は所得で返せる上限と、価格に対する LTV 上限を超えない | `Finance.loan_within_limits` | `CreditPolicy::finance` | 同上 |
| 19 | 交通: 速度は車間と最高速度以下で、空きセル数は保存し、追い越しも衝突もない | `Traffic.speed_le_gap`、`speed_le_max`、`total_gap`、`positions_follow` | `Traffic::step`（`traffic.rs`） | `lean_vectors.rs`（models）、`traffic_foraging.rs` |
| 20 | 境界処理の結果は格子の中 | `Lattice.resolve_range` | `BoundaryCondition::resolve` | `lean_vectors.rs`（core） |
| 21 | トーラスの8近傍は範囲内で、自分を含めず相異なり、対称 | `Lattice.neighbors_range`、`neighbors_nodup`、`neighbors_symm` | `Grid::neighbors` | 同上 |
| 22 | ラングトンのアリの1手は戻せる（可逆） | `Lattice.unstep_step` | `LangtonsAnt::step` | `lean_vectors.rs`（models） |
| 23 | 砂山: 崩しは盤上の砂と失われた砂の合計を変えない | `Sandpile.topple_conserves` | `Sandpile::drop_grain`（`sandpile.rs`） | `lean_vectors.rs`（models） |
| 24 | 砂山のアーベル性: 安定状態に至る順序は、どれも同じ崩し回数と同じ状態（失われた砂を含む）になる | `Sandpile.stabilization_unique` | 同上 | 同上 |
| 25–28 | しきい値連鎖: 参加者は減らない、静止と不動点は同値、最小不動点に到達、n ステップ以内に静止 | `Cascade.step_mono`、`settled_iff_fixed`、`run_le_settled`、`settled_after` | `ThresholdCascade::step`（`cascade.rs`） | 同上 |
| 29–30 | ダブルオークション: 買値は売値より常に低い。予算制約があれば成約価格は原価以上、評価額以下 | `Auction.buy_not_crossed`、`sell_not_crossed`、`buy_within`、`sell_within` | `DoubleAuction::step`（`auction.rs`） | 同上 |
| 31–32 | 優先的選択: 次数は端点の一覧での出現回数（一様に引けば次数に比例）、次数の合計は辺の数の2倍 | `Attachment.counted_add`、`degrees_sum` | `PreferentialAttachment::step`（`preferential.rs`） | 同上 |
| 33 | 文化の伝播: 1回の交流は何も変えないか、共通の特徴を1つ増やす。共通が0か全部なら変化しない | `Culture.interact_shared`、`interact_frozen` | `CulturalDissemination::step`（`culture.rs`） | 同上 |
| 34 | 空間ジレンマ: 近傍が一様なら戦略は変わらない | `Social.imitate_uniform` | `SpatialDilemma::step`（`dilemma.rs`） | 同上 |
| 35 | 群集行動: 自発的な変化がなければ全員一致は吸収状態で、1の数が増える組と減る組は同数 | `Social.herding_consensus`、`herding_balanced` | `Herding::step`（`herding.rs`） | `economic_models.rs` |
| 36 | 感染症: 状態は3つに閉じ、感染者がいなければ新規感染はない | `Social.infect_lt`、`infect_none` | `Epidemic::step`（`epidemic.rs`） | `math_models.rs` |
| 37 | bulk の移動: 開始時の盤面で検査を通る移動は、どの順に適用しても同じ盤面になる | `Bulk.applyMoves_perm` | `_bulk_move`（`bulk.rs`） | `python_numpy.py` |
| 38 | bulk の移動: 各値（空きを含む）のセル数は変わらない | `Bulk.count_valid` | 同上 | 同上 |
| 39 | `AgentSet`: ID は一意で昇順のまま、追加で過去の ID を再利用しない | `Bulk.good_new`、`good_add`、`good_remove` | `AgentSet`（`bulk.py`） | 同上 |

補助として `Exchange.recipient_lt`・`recipient_ne`（受取人 $k + [k \ge i]$ が範囲内で自分以外）、`Schelling.swap_target`（移動した個体の値が移動先に入る）も証明している。

## Lean の定義と Rust の照合

`Vectors.lean` は、定理の対象と同じ Lean の定義を実行し、入力と出力の組（テストベクトル）を書き出す。各クレートの `tests/lean_vectors.rs` が Rust の結果と照合する。

```sh
formal/check-vectors.sh          # コミット済みのベクトルが Lean の定義と一致するか
formal/check-vectors.sh --write  # 定義を変えたら再生成する
```

| ベクトル | 照合する対象 |
| --- | --- |
| `abmseed-core/tests/lean_vectors.txt` | `sample`（SplitMix64 を含む）、境界処理、8近傍 |
| `abmseed-market/tests/lean_vectors.txt` | 掲示価格・交渉価格、値下げ、買い手の価格改定、返済予定、借入上限 |
| `abmseed-models/tests/lean_vectors.txt` | 交通、ラングトンのアリ、砂山、しきい値連鎖、ダブルオークション、優先的選択、文化の伝播、空間ジレンマの軌跡 |

照合は固定した入力に対するもので、全入力の一致を証明するものではない。

## モデル化の方針

- **乱数は任意の関数として扱う。** Exchange の受取人 $r$、Schelling の優先度 $\mathrm{draw}(\sigma, \tau, i, 3)$ は「範囲内」などの条件だけを課した任意の関数にした。定理はすべての乱数列で成り立つので、実装が引く特定の値でも成り立つ。
- **Market はイベント列に対して述べる。** 予約の順序、再予約、取消（`leave`）、`run_until` は「どのイベントが処理されるか」を決めるだけで、1件の処理による集計の更新は変えない。そこで定理は任意の有限イベント列について述べた。
- **Schelling の `resolve` は実装と同じ逐次走査を定義し**、それが順序に依らない仕様 `IsWinner`（提案した個体のうち優先度 $(\mathrm{draw}, -i)$ が最大）と一致することを証明した（`resolve_spec`）。並列版が直列版と同じ結果になる根拠になる。
- 盤面はセル値のリスト、残高は自然数の関数とした。64ビット整数のあふれは扱わない（実装側は個体数と残高の上限で防ぐ）。

## 証明していない範囲

Lean の証明はモデルの数学的仕様に対するもので、Rust 実装が Lean の定義どおりに動くことは自動的には保証しない。その対応は上の表の試験（Lean のベクトルとの照合、参照実装との照合、全数検査）で確かめている。次は証明の対象外である。

- SplitMix64 の出力の一様性（定理 15 は入力の32ビット値が一様な場合の話）
- 融資の `u64`・`u128` のあふれ（実装はエラーを返す）
- トーラス上の近隣数の計算（3×3 全配置の試験で確認）
- イベントキューの取り出し順序（参照キューとの照合で確認）
- Flock・Crowd・Random Walk・Ising・Percolation・BoundedConfidence の性質
- 群集行動と感染症の浮動小数の確率（定理 35・36 は乱数の結果を任意とした遷移について述べる）
- ダブルオークションの最大余剰（全数の割り当てとの照合で確認）

## TLA+ によるモデル検査

順序・途中失敗・やり直しがある箇所は、TLC で小さな範囲を全探索する（`tla/`）。Java 11 以降で次を実行する。

```sh
formal/check-tla.sh
```

| 仕様 | 対象 | 確かめる性質 |
| --- | --- | --- |
| `Release.tla` | `release.yml`（3つの公開ジョブは並列）と `pypi.yml` の途中失敗とやり直し | `SHA256SUMS` が添付物と一致する、PyPI のファイルは添付物と同じ、PyPI ジョブの成功は公開済みを意味する、失敗したジョブの再実行だけでも全レジストリへの公開が終わる |
| `EventQueue.tla` | `Schedule` と離散イベント版 `Market` | 過去のイベントが残らない、参加中の買い手の予約は1件、在庫保存、同時刻は入荷が先、`run_until` が境界まで処理しきる |
| `Ledger.tla` | 住宅市場（`HousingMarket`）と `SearchMarket` の台帳 | 住戸は「所有・未建設・保留・売出中」のどれか1つにある、市場の出品と売り手の記録が一致する、全件を見る掲示価格の買い手は成立可能な出品を逃さない |

`Release_old_checksums`、`Release_old_retry`、`Release_no_wait` は修正前の手順で、TLC が反例を出すことを CI で確かめる。反例は順に「やり直しで再ビルドした成果物と古い `SHA256SUMS` が混ざる」「PyPI が一部だけ公開された状態を公開済みとみなす」「PyPI ジョブが `pypi.yml` の結果を待たないため、失敗したジョブを再実行しても PyPI に公開されない」の3つ。`Release_rerun_only` は、修正後は再実行だけで公開が終わることを確かめる。

`Ledger_keep_sold`（売れた出品を市場に残す）と `Ledger_drop_expired`（期限切れの住戸を持ち主に戻さない）は、わざと壊した手順で TLC が反例を出すことを確かめる。

モデルはワークフローや Rust コードから自動生成したものではないので、対象を変えたら仕様も直す。`EventQueue` の Rust 側は `market_exhaustive.rs` が同じ操作の列を全列挙して照合する。
