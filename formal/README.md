# Lean による形式証明

[数学的仕様書](../docs/model-specifications.md)のうち、Exchange・Schelling・Market の中心となる性質を Lean 4 で証明する。Lean 本体（`lean-toolchain` で固定）だけを使い、Mathlib などの外部依存はない。

```sh
# elan をインストール済みなら
formal/check-axioms.sh
```

`lake build` で全証明を検査した後、`CheckAxioms.lean` で各定理が依存する公理を表示する。`propext`・`Classical.choice`・`Quot.sound`（Lean の標準公理）以外、特に `sorryAx` が現れたら失敗する。CI（`.github/workflows/lean.yml`）は `formal/` が変わったときだけ動く。

## 定理と実装・試験の対応

| # | 仕様書の性質 | Lean の定理 | Rust 実装 | 実装側の試験 |
| --- | --- | --- | --- | --- |
| 1 | Exchange の総資産保存 $\sum b_i' = \sum b_i$ | `Exchange.total_conserved` | `Exchange::step`（`economy.rs`） | `properties.rs`、`economy.rs` |
| 2 | Exchange の非負性 $b_i' \ge \min(b_i, m-1)$、減算が切り捨てにならない | `Exchange.lower_bound` | 同上 | `properties.rs` |
| 3 | Schelling の整数判定 $100s < tn$ と有理数 $s/n < t/100$ の同値（$n>0$）、$n=0$ は満足、等号は満足 | `Schelling.unhappy_iff_ratio`、`isolated_satisfied`、`equal_ratio_satisfied` | `Schelling::unhappy`（`schelling.rs`） | `schelling_exhaustive.rs` |
| 4 | Schelling の人口保存（各属性と空きセルの数が移動の前後で不変） | `Schelling.count_applyMoves` | `Schelling::apply` の `cells.swap` | `properties.rs` |
| 5 | Schelling の移動先の一意性（1セルに勝者は1人、1人の移動先は1つ、走査順に依らない） | `Schelling.winner_unique`、`resolve_spec`、`winner_single_target` | `Schelling::resolve` | `reference.rs`、`schelling.rs`（並列一致） |
| 6 | Market の在庫保存 $\text{在庫} + \text{販売} = S_0 + \text{供給累計}$、処理件数 $=$ 販売 $+$ 欠品 $+$ 入荷件数 | `Market.inventory_conserved` | `Market::next_event`（`economy.rs`） | `properties.rs`、`market_reference.rs` |

補助として `Exchange.recipient_lt`・`recipient_ne`（受取人 $k + [k \ge i]$ が範囲内で自分以外）、`Schelling.swap_target`（移動した個体の値が移動先に入る）も証明している。

## モデル化の方針

- **乱数は任意の関数として扱う。** Exchange の受取人 $r$、Schelling の優先度 $\mathrm{draw}(\sigma, \tau, i, 3)$ は「範囲内」などの条件だけを課した任意の関数にした。定理はすべての乱数列で成り立つので、実装が引く特定の値でも成り立つ。
- **Market はイベント列に対して述べる。** 予約の順序、再予約、取消（`leave`）、`run_until` は「どのイベントが処理されるか」を決めるだけで、1件の処理による集計の更新は変えない。そこで定理は任意の有限イベント列について述べた。
- **Schelling の `resolve` は実装と同じ逐次走査を定義し**、それが順序に依らない仕様 `IsWinner`（提案した個体のうち優先度 $(\mathrm{draw}, -i)$ が最大）と一致することを証明した（`resolve_spec`）。並列版が直列版と同じ結果になる根拠になる。
- 盤面はセル値のリスト、残高は自然数の関数とした。64ビット整数のあふれは扱わない（実装側は個体数と残高の上限で防ぐ）。

## 証明していない範囲

Lean の証明はモデルの数学的仕様に対するもので、Rust 実装が Lean の定義どおりに動くことは自動的には保証しない。その対応は上の表の試験（参照実装との照合と全数検査）で確かめている。次は証明の対象外である。

- 乱数関数 `draw`・`sample` の一様性と偏りのなさ
- トーラス上の近隣数の計算（3×3 全配置の試験で確認）
- イベントキューの取り出し順序（参照キューとの照合で確認）
- Flock・Crowd・Random Walk・Voter・Ising・Percolation の性質
