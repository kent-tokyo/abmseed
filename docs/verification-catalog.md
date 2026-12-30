# 検証状況カタログ

組み込みモデルごとに、何をどの方法で確かめたか、何を確かめていないかを一覧にする。各項目は[数学的仕様書](model-specifications.md)の性質、`crates/abmseed-models/tests/` の試験、[Lean の定理](../formal/README.md)に辿れる。試験は `ファイル::関数名` で示す。

この文書の試験名・定理名・リンク先は `python3 scripts/verification-catalog.py --check` が実在を確かめる（CI で実行）。[実験記録](#実験記録)の表は `docs/verification/records.json` から生成する。

## 検証の種類

| 記号 | 種類 | 内容 |
| --- | --- | --- |
| 仕様 | 数学的仕様 | 前提・状態・更新式・性質を[仕様書](model-specifications.md)に記載 |
| 参照 | 参照実装との照合 | 独立に書いた参照実装と、1万件の生成ケースで毎ステップ一致 |
| 全数 | 全数検査・厳密解 | 小さな状態空間を全列挙し、整数または有理数で厳密に照合 |
| 証明 | 形式証明 | Lean 4 で `sorry` なし、標準公理のみ |
| 3環境 | Rust・Python・Wasm の照合 | `examples/reference.rs` の出力と各バインディングの結果が完全一致（CI） |
| 理論値 | 理論値との統計的比較 | 事前に固定した基準（4標準誤差または有限サイズの許容幅） |

## モデル別の一覧

| モデル | 仕様 | 参照 | 全数 | 証明 | 3環境 | 理論値 |
| --- | --- | --- | --- | --- | --- | --- |
| Schelling | ✓ | ✓ | ✓ | ✓（判定式・人口・移動先） | ✓ | — |
| Exchange | ✓ | ✓ | — | ✓（総資産・非負性） | ✓ | — |
| Market | ✓ | ✓ | — | ✓（在庫保存） | ✓ | — |
| Flock | ✓ | ✓ | — | — | — | — |
| Crowd | ✓ | ✓ | — | — | ✓ | — |
| Random Walk | ✓ | ✓ | ✓ | — | ✓ | ✓ |
| Voter | ✓ | ✓ | ✓ | ✓（期待値の保存・吸収） | ✓ | ✓ |
| Ising | ✓ | ✓ | ✓ | — | ✓ | ✓ |
| Percolation | ✓ | ✓ | ✓ | — | ✓ | ✓ |
| Sandpile | ✓ | — | ✓ | ✓（砂の保存・順序非依存） | ✓ | ✓ |
| Epidemic | ✓ | — | ✓ | ✓（流行の終息・状態の範囲） | ✓ | ✓ |
| PreferentialAttachment | ✓ | — | — | ✓（次数と辺の端点） | ✓ | ✓ |
| CulturalDissemination | ✓ | — | — | ✓（共通特徴の増加） | ✓ | ✓ |
| BoundedConfidence | ✓ | — | — | — | ✓ | ✓ |
| ThresholdCascade | ✓ | — | ✓ | ✓（最小不動点・停止） | ✓ | — |
| DoubleAuction | ✓ | — | ✓ | ✓（板・予算制約） | ✓ | — |
| Herding | ✓ | — | ✓ | ✓（吸収・偏りなし） | ✓ | ✓ |
| SpatialDilemma | ✓ | ✓ | — | ✓（一様な近傍） | ✓ | ✓ |

— は未検証。下の各節に、検証した性質と試験・定理の対応、検証していない範囲を記す。

### Schelling

[仕様](model-specifications.md#schelling-分居モデル)

| 性質 | 試験・定理 |
| --- | --- |
| 整数判定 $100s < tn$ と有理数の定義が一致し、等号は満足 | `schelling_exhaustive.rs::all_4545_neighbor_and_threshold_combinations_match_definition`、`schelling_exhaustive.rs::rational_oracle_agrees_with_floating_definition`、`Schelling.unhappy_iff_ratio`、`Schelling.equal_ratio_satisfied`、`Schelling.isolated_satisfied` |
| 近隣数が座標計算と一致 | `reference.rs::all_3_by_3_configurations_match_independent_neighbors`、`reference.rs::rectangular_periodic_boundaries_match_independent_neighbors` |
| 参照遷移と毎ステップ一致、人口保存 | `properties.rs::schelling_matches_reference_and_conserves_population`、`reference.rs::independent_transition_matches_full_trajectories`、`Schelling.count_applyMoves` |
| 移動先の一意性、走査順に依らない衝突解決 | `reference.rs::traced_moves_reconstruct_multiple_steps_and_preserve_ids`、`Schelling.winner_unique`、`Schelling.resolve_spec`、`Schelling.winner_single_target` |
| 並列実行が直列と同じ軌跡 | `reference.rs::large_parallel_vacancy_scan_preserves_trajectories` |
| チェックポイントからの再開 | `checkpoint.rs::checkpoint_round_trip_preserves_agent_ids_and_trajectory`、`checkpoint.rs::malformed_checkpoints_are_rejected` |

検証していない範囲: 分居指標の理論値（解析解がない）。

### Exchange

[仕様](model-specifications.md#exchange-資産交換モデル)

| 性質 | 試験・定理 |
| --- | --- |
| 総資産保存、非負性 $b_i' \ge \min(b_i, m-1)$、参照遷移との一致、ジニ係数 | `properties.rs::exchange_conserves_wealth_and_stays_non_negative`、`Exchange.total_conserved`、`Exchange.lower_bound` |
| 受取人が範囲内で自分以外 | `Exchange.recipient_lt`、`Exchange.recipient_ne` |
| チェックポイントからの再開 | `exchange_checkpoint.rs::checkpoint_preserves_balances_and_future_steps`、`exchange_checkpoint.rs::rejects_invalid_checkpoints` |

検証していない範囲: 定常分布（指数分布に近づくとされる）との比較。

### Market

[仕様](model-specifications.md#market-離散イベント市場)

| 性質 | 試験・定理 |
| --- | --- |
| 在庫保存、処理件数の内訳 | `properties.rs::market_matches_reference_queue_and_balances_inventory`、`market_reference.rs::event_stream_and_inventory_match_reference`、`Market.inventory_conserved` |
| 短い操作列（入荷・取消・`run_until`）の全列挙で参照キューと一致 | `market_exhaustive.rs::all_short_operation_sequences_match_reference` |
| イベント列が参照キューと一致（取消・同時刻入荷を含む） | `properties.rs::market_matches_reference_queue_and_balances_inventory`、`market_reference.rs::event_stream_and_inventory_match_reference` |
| `run_until` の境界 | `market_reference.rs::run_until_matches_reference_trace_at_cutoffs`、`market_reference.rs::run_until_leaves_run_events_unchanged` |

検証していない範囲: 時刻が `u64` の上限に近い場合。待ち行列理論の値との比較。

### Flock

[仕様](model-specifications.md#flock-群れモデル)

| 性質 | 試験・定理 |
| --- | --- |
| 全探索の参照実装と一致、トーラス上に留まる | `properties.rs::flock_matches_brute_force_reference_and_stays_on_torus` |
| チェックポイントで軌跡と浮動小数のビットを保存 | `flock_checkpoint.rs::checkpoint_preserves_trajectory_and_observations`、`flock_checkpoint.rs::checkpoint_json_preserves_float_bits` |

検証していない範囲: 異なる環境・最適化設定の間での浮動小数の一致。Rust・Python・Wasm の照合（Python は同一環境内の一致だけを確認）。整列度などの理論値。

### Crowd

[仕様](model-specifications.md#crowd-群集避難モデル)

| 性質 | 試験・定理 |
| --- | --- |
| 参照実装と一致、重なりと壁の通り抜けがない | `properties.rs::crowd_matches_reference_without_overlap_or_wall_crossing`、`crowd.rs::wall_crossing_and_high_speed_pedestrian_crossing_are_blocked` |
| 経由点をたどって退出 | `crowd.rs::two_pedestrians_follow_route_and_exit` |

検証していない範囲: 異なる環境・最適化設定の間での浮動小数の一致。実測の避難時間との比較。

### Random Walk

[仕様](model-specifications.md#random-walk-単純ランダムウォーク)

| 性質 | 試験・定理 |
| --- | --- |
| 参照遷移と一致 | `analytic_models.rs::random_walk_matches_reference_transition` |
| 全経路列挙による厳密なモーメント | `analytic_models.rs::random_walk_exact_moments_by_enumeration` |
| 分布の適合、平均二乗変位 | `analytic_models.rs::random_walk_distribution_matches_exact_law`、`analytic_models.rs::random_walk_moments_match_theory` |

検証していない範囲: 長時間（$t > 100$）の比較。再帰性などの漸近的性質。

### Voter

[仕様](model-specifications.md#voter-投票者モデル)

| 性質 | 試験・定理 |
| --- | --- |
| 参照遷移と一致、一致は吸収 | `analytic_models.rs::voter_matches_reference_transition` |
| 3×3 全512状態でマルチンゲール性 | `analytic_models.rs::voter_density_is_an_exact_martingale_on_3x3`、`Voter.ones_martingale`、`Voter.consensus_absorbing` |
| 一致確率 $=\rho_0$ | `analytic_models.rs::voter_consensus_probability_equals_initial_density` |

検証していない範囲: 一致までの時間の理論値。近傍の選び方の一様性と、Rust 実装が Lean の定義どおりに動くことの証明。

### Ising

[仕様](model-specifications.md#ising-イジングモデル)

| 性質 | 試験・定理 |
| --- | --- |
| 参照遷移と一致 | `analytic_models.rs::ising_matches_reference_transition` |
| 詳細つり合い、ボルツマン分布の不変性 | `analytic_models.rs::ising_heat_bath_satisfies_detailed_balance`、`analytic_models.rs::ising_sweep_leaves_boltzmann_distribution_invariant` |
| 4×4 の厳密平均、Yang の自発磁化 | `analytic_models.rs::ising_4x4_averages_match_exact_enumeration`、`analytic_models.rs::ising_spontaneous_magnetization_matches_yang` |

検証していない範囲: 臨界点付近の大きな格子（自己相関が長い）。臨界指数。

### Percolation

[仕様](model-specifications.md#percolation-サイトパーコレーション)

| 性質 | 試験・定理 |
| --- | --- |
| クラスターが幅優先探索と一致 | `analytic_models.rs::percolation_matches_breadth_first_clusters` |
| 4×4 全配置の貫通数 | `analytic_models.rs::percolation_spanning_matches_exact_enumeration` |
| 臨界点 $p_c$ | `analytic_models.rs::percolation_threshold_is_near_known_value` |

検証していない範囲: 有限サイズ補正による $p_c$ の外挿。

### Sandpile

[仕様](model-specifications.md#sandpile-砂山モデル)

| 性質 | 試験・定理 |
| --- | --- |
| 2×2 の再帰状態数 | `math_models.rs::sandpile_recurrent_states_match_the_matrix_tree_count` |
| アーベル性と砂の保存 | `math_models.rs::sandpile_is_abelian_and_conserves_grains` |
| 平均雪崩サイズ | `math_models.rs::sandpile_mean_avalanche_matches_dhar` |
| 砂の保存、崩す順序によらない安定状態と崩し回数 | `Sandpile.topple_conserves`、`Sandpile.stabilization_unique` |
| Lean の定義と同じ軌跡 | `lean_vectors.rs::models_match_lean` |

検証していない範囲: 雪崩サイズ分布の臨界指数。

### Epidemic

[仕様](model-specifications.md#epidemic-感染症モデルsir--sirs)

| 性質 | 試験・定理 |
| --- | --- |
| Reed–Frost の最終規模分布 | `math_models.rs::epidemic_final_size_matches_reed_frost` |
| 状態の順序と人数の保存 | `math_models.rs::epidemic_counts_and_waning_are_consistent` |
| 3状態が閉じている、感染者がいなければ新規感染なし | `Social.infect_lt`、`Social.infect_none` |

検証していない範囲: 大きな格子での流行の閾値、SIRS の定常状態。

### PreferentialAttachment

[仕様](model-specifications.md#preferentialattachment-優先的選択)

| 性質 | 試験・定理 |
| --- | --- |
| $m=1$ の次数分布の期待値 | `math_models.rs::preferential_attachment_degrees_follow_the_exact_recursion` |
| 単純グラフと次数の合計 | `math_models.rs::preferential_attachment_builds_a_simple_graph` |
| 次数は端点の一覧での出現回数、次数の合計 | `Attachment.counted_add`、`Attachment.degrees_sum` |
| Lean の定義と同じネットワーク | `lean_vectors.rs::models_match_lean` |

検証していない範囲: $m>1$ の次数分布の冪指数。

### CulturalDissemination

[仕様](model-specifications.md#culturaldissemination-文化の伝播axelrod)

| 性質 | 試験・定理 |
| --- | --- |
| 2セルの合意確率 | `social_models.rs::two_sites_agree_exactly_when_they_start_with_a_shared_trait` |
| 吸収状態 | `social_models.rs::culture_freezes_when_no_bond_is_active` |
| 1回の交流で共通の特徴が1つ増えるか変化なし | `Culture.shared_set`、`Culture.interact_shared`、`Culture.interact_frozen` |
| Lean の定義と同じ軌跡 | `lean_vectors.rs::models_match_lean` |

検証していない範囲: 格子全体の相転移点 $q_c$。

### BoundedConfidence

[仕様](model-specifications.md#boundedconfidence-有界信頼の意見形成deffuant)

| 性質 | 試験・定理 |
| --- | --- |
| 合計の保存と幅の単調性 | `social_models.rs::bounded_confidence_conserves_the_sum_and_never_widens` |
| 合意と凍結 | `social_models.rs::open_confidence_reaches_consensus_at_the_initial_mean` |

検証していない範囲: 閾値と派閥数の関係。

### ThresholdCascade

[仕様](model-specifications.md#thresholdcascade-閾値モデルgranovetter)

| 性質 | 試験・定理 |
| --- | --- |
| Granovetter の例 | `social_models.rs::granovetter_one_changed_threshold_stops_the_riot` |
| 最小不動点 | `social_models.rs::cascade_ends_at_the_least_fixed_point_for_every_small_society` |
| 参加者は減らない、静止と不動点が同値、最小不動点に n ステップ以内で到達 | `Cascade.step_mono`、`Cascade.settled_iff_fixed`、`Cascade.run_le_settled`、`Cascade.settled_after` |
| Lean の定義と同じ状態 | `lean_vectors.rs::models_match_lean` |

検証していない範囲: ネットワーク上の伝播（全員が全体を見る場合だけを扱う）。

### DoubleAuction

[仕様](model-specifications.md#doubleauction-連続ダブルオークションgodesunder)

| 性質 | 試験・定理 |
| --- | --- |
| 最大余剰 | `economic_models.rs::auction_maximum_surplus_matches_exhaustive_matching` |
| 予算制約の効果 | `economic_models.rs::budget_constrained_zero_intelligence_traders_are_efficient` |
| 板は交差しない、予算制約下の取引は原価と評価額の間 | `Auction.buy_not_crossed`、`Auction.sell_not_crossed`、`Auction.buy_within`、`Auction.sell_within` |
| Lean の定義と同じ取引 | `lean_vectors.rs::models_match_lean` |

検証していない範囲: 価格の時系列の性質。人間の実験との比較。

### Herding

[仕様](model-specifications.md#herding-群集行動kirman)

| 性質 | 試験・定理 |
| --- | --- |
| 厳密な分布 | `economic_models.rs::herding_follows_the_exact_birth_death_chain` |
| 自発的な変化がなければ全員一致は吸収状態、増える組と減る組は同数 | `Social.herding_consensus`、`Social.herding_balanced` |

検証していない範囲: 大きな $N$ の定常分布の形。

### SpatialDilemma

[仕様](model-specifications.md#spatialdilemma-空間囚人のジレンマnowakmay)

| 性質 | 試験・定理 |
| --- | --- |
| 素朴な実装との一致 | `economic_models.rs::dilemma_matches_the_reference_update` |
| 協力者の割合 | `economic_models.rs::dilemma_cooperation_settles_near_the_nowak_may_value` |
| 近傍が一様なら戦略は変わらない | `Social.imitate_uniform` |
| Lean の定義と同じ軌跡 | `lean_vectors.rs::models_match_lean` |

検証していない範囲: 他の $b$ の範囲、非同期更新。

## 実験記録

理論値と統計的に比べた実験の一覧。各実験の定義、版、パラメータ、seed、生データ、理論値との差、基準、再現コマンド、検証範囲は [records.json](verification/records.json) に保存した。値は `tests/analytic_models.rs` の同名の試験と同じパラメータと seed で計算している。

再現:

```sh
cargo run --release -p abmseed-models --example verification_records > docs/verification/records.json
python3 scripts/verification-catalog.py
```

CI（Linux x86_64）は記録を再計算し、コミット済みのファイルと一致すること、この表が最新であることを確かめる。乱数は seed から決まるので、同じ環境では毎回同じ値になる。他の環境では、浮動小数の計算（Ising の `exp`、平均の和）の最後の桁が異なりうる。

<!-- records:begin -->
| 実験 | 定義 | パラメータ | seed | 理論値 | 推定値 | 差 | 基準 | 結果 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `random-walk-msd-d1` | Mean squared displacement after t = 100 steps on Z^1 | dimensions=1, steps=100, walkers=20000 | 8 | 100 | 99.2004 ± 0.975457 | -0.7996 | ±3.90183 | 合格 |
| `random-walk-msd-d2` | Mean squared displacement after t = 100 steps on Z^2 | dimensions=2, steps=100, walkers=20000 | 9 | 100 | 99.1848 ± 0.702596 | -0.8152 | ±2.81038 | 合格 |
| `random-walk-msd-d3` | Mean squared displacement after t = 100 steps on Z^3 | dimensions=3, steps=100, walkers=20000 | 10 | 100 | 99.6156 ± 0.570814 | -0.3844 | ±2.28326 | 合格 |
| `voter-consensus-3x3` | Probability of consensus on opinion 1 on a 3x3 torus | density_percent=34, height=3, runs=4000, width=3 | 0–3999 | 0.333333 | 0.3425 ± 0.00745356 | 0.00916667 | ±0.0298142 | 合格 |
| `voter-consensus-4x4` | Probability of consensus on opinion 1 on a 4x4 torus | density_percent=25, height=4, runs=2000, width=4 | 0–1999 | 0.25 | 0.2525 ± 0.00968246 | 0.0025 | ±0.0387298 | 合格 |
| `voter-consensus-5x5` | Probability of consensus on opinion 1 on a 5x5 torus | density_percent=40, height=5, runs=1000, width=5 | 0–999 | 0.4 | 0.414 ± 0.0154919 | 0.014 | ±0.0619677 | 合格 |
| `ising-4x4-energy-T1.5` | <energy> per spin on a 4x4 torus at T = 1.5, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=1.5, width=4 | 1 | -1.95064 | -1.95049 ± 0.000678836 | 0.000157561 | ±0.00271534 | 合格 |
| `ising-4x4-abs-magnetization-T1.5` | <abs-magnetization> per spin on a 4x4 torus at T = 1.5, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=1.5, width=4 | 1 | 0.986173 | 0.986251 ± 0.000222705 | 7.79522e-05 | ±0.00089082 | 合格 |
| `ising-4x4-energy-T2.269` | <energy> per spin on a 4x4 torus at T = 2.269, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=2.269, width=4 | 2 | -1.56577 | -1.5647 ± 0.00291751 | 0.00106643 | ±0.01167 | 合格 |
| `ising-4x4-abs-magnetization-T2.269` | <abs-magnetization> per spin on a 4x4 torus at T = 2.269, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=2.269, width=4 | 2 | 0.84392 | 0.843324 ± 0.00142093 | -0.000596503 | ±0.00568372 | 合格 |
| `ising-4x4-energy-T3.5` | <energy> per spin on a 4x4 torus at T = 3.5, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=3.5, width=4 | 3 | -0.77615 | -0.78231 ± 0.00248242 | -0.00615995 | ±0.00992967 | 合格 |
| `ising-4x4-abs-magnetization-T3.5` | <abs-magnetization> per spin on a 4x4 torus at T = 3.5, h = 0 | burn_in_sweeps=1000, field=0.0, height=4, sweeps=100000, temperature=3.5, width=4 | 3 | 0.488437 | 0.491999 ± 0.00134034 | 0.00356157 | ±0.00536138 | 合格 |
| `ising-yang-T1.5` | <|m|> on a 32x32 torus at T = 1.5, all spins up at start | burn_in_sweeps=200, field=0.0, height=32, sweeps=1000, temperature=1.5, width=32 | 11 | 0.9865 | 0.986668 ± 0.000200652 | 0.000168366 | ±0.01 | 合格 |
| `ising-yang-T1.8` | <|m|> on a 32x32 torus at T = 1.8, all spins up at start | burn_in_sweeps=200, field=0.0, height=32, sweeps=1000, temperature=1.8, width=32 | 11 | 0.956857 | 0.956652 ± 0.000457195 | -0.000204673 | ±0.01 | 合格 |
| `percolation-threshold-48` | Mean occupation at first top-bottom spanning on a 48x48 square lattice | height=48, runs=200, width=48 | 0–199 | 0.592746 | 0.593885 ± 0.00197744 | 0.00113855 | ±0.02 | 合格 |
<!-- records:end -->

## 検証していない共通の範囲

- 乱数関数 `draw`・`sample` の統計的品質は、既知のベクトルとの一致（`random_vectors.rs`）だけを確かめ、検定はしていない。
- 統計的比較は固定 seed での1回の評価である。seed を変えた長時間の探索はしていない。
- Lean の証明はモデルの数学的仕様に対するもので、Rust 実装との対応は試験で確かめる（[formal/README.md](../formal/README.md#証明していない範囲)）。価格規則・融資・乱数・格子・交通・ラングトンのアリと、砂山・しきい値連鎖・ダブルオークション・優先的選択・文化の伝播・空間ジレンマは、Lean の定義から生成したベクトルとも照合する（[formal/README.md](../formal/README.md#lean-の定義と-rust-の照合)）。
- `abmseed-market`・`abmseed-housing` などの応用クレートは、このカタログの対象外。各設計文書（[market-engine.md](market-engine.md)、[housing-model.md](housing-model.md)）を参照。
