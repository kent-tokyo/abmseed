# 実データ較正と感度分析（Phase 6）

2026年12月16日案。住宅市場サンプルモデル（[housing-model.md](housing-model.md)）を公開統計に合わせるための道具立て。汎用部分は新しいクレート `abmseed-calibration` に置き、住宅固有の部分（パラメータ名、系列の作り方、国土交通省 CSV の取り込み）は `abmseed-housing::calibration` に置いた。

**現状**: 道具立てと、合成データでの識別性の検証まで。実データでの較正はまだ行っていない（下の「実データで較正するには」を参照）。

## 構成

| クレート | API | 内容 |
| --- | --- | --- |
| `abmseed-calibration`（汎用） | `ParameterSpace`、`Parameter` | 範囲付きの名前付きパラメータ。`latin_hypercube` は各軸の n 区間に1点ずつ置く再現可能な計画 |
| | `TargetSet`、`TargetSeries`、`Normalization` | 観測系列（系列名 → 期 → 値）。長形式 CSV `series,period,value[,weight]` で読み書きする。`Level` は値そのものを比べ、`Mean` は各系列を自身の平均で割って形だけを比べる（モデルの規模が実市場と違う件数系列向け） |
| | `TargetSet::loss` | 系列ごとの RMSE ÷ 観測値の平均絶対値（単位の違う系列を並べられる）の重み付き平均 |
| | `calibrate` | ラテン超方格で全体を探索した後、最良点からコンパス型パターン探索（または進化戦略、[推定の精度](accuracy.md#較正の探索方法)）で詰める。候補の評価は `abmseed::sweep` 経由で、`parallel` 機能で並列化しても結果は同じ |
| | `morris` | Morris 法の要素効果。μ*（重要度）、σ（非線形性・交互作用）、μ（符号）。効果は各パラメータの範囲あたりなので、単位の違うパラメータを比べられる |
| | `sobol`、`SobolDesign`、`sobol_from_outputs` | Sobol 指数（1次・全効果）と行の再標本化による95%区間。Saltelli 計画で $n(k+2)$ 回評価する。推定式は `scipy.stats.sobol_indices` と同じ（[下記](#sobol-指数と-abc-smc)） |
| | `abc_smc`、`AbcOptions` | ABC-SMC による事後分布の近似。一様事前分布、許容誤差は距離の分位点で自動的に縮める |
| `abmseed-market` | `IntDistribution::from_histogram` | 階級別度数（e-Stat の所得・貯蓄分布など）から分位点表を作る。階級内は一様と仮定 |
| `abmseed-housing::calibration` | `apply`、`configure`、`default_space` | 名前で行動パラメータを設定する。既定の探索範囲を11パラメータ分用意した |
| | `series`、`simulate`、`Periods` | 観測値を公開統計と同じ形の系列 `{地域}.{指標}` にまとめ、複数 seed で平均する。助走期間、1期の月数（月次1、四半期3）、期数を指定する |
| | `mlit::price_index_targets` | 国土交通省の不動産取引価格情報 CSV から、地域別・四半期別の㎡単価の中央値 × 標準面積を `{地域}.price_index` の目標にする。種類（`中古マンション等` など）で絞り、市区町村 → モデル地域の対応は呼び出し側が渡す。読み飛ばした行は `ImportReport` に件数で残す。標準面積は有限の正の数、開始四半期は 1〜4 でなければエラー。価格や面積が有限の正の数にならない行は読み取れない行に数える |

### 合わせる指標とデータ源

| モデルの系列 | 集計 | 比べ方 | 想定するデータ源 |
| --- | --- | --- | --- |
| `{地域}.price_index` | 期内平均 | Level | 国土交通省 不動産情報ライブラリ（取引価格、四半期）。REINS の成約㎡単価（月次）も可 |
| `{地域}.sales` | 期内合計 | Mean | REINS 月例速報の成約件数 |
| `{地域}.new_listings` | 期内合計 | Mean | REINS の新規登録件数 |
| `{地域}.inventory` | 期内平均 | Mean | REINS の在庫件数 |
| `{地域}.sale_to_list` | 成約件数で加重平均 | Level | 東京カンテイなどの価格乖離率（公表値を転記） |
| `{地域}.time_on_market` | 成約件数で加重平均 | Level | 東京カンテイなどの売却期間（公表値を転記） |

件数系列を Mean で比べるのは、サンプルモデルの世帯数が実市場より少ないため。水準を合わせたい場合は、地域ごとの到着数を実数に近づけてから Level にする。所得・貯蓄の分布は e-Stat の階級別度数から `from_histogram` で作り、`HousingConfig` の `income`・`savings` に入れる（較正対象ではなく入力として扱う）。

これらは選びやすく変えやすい既定として置いたもので、系列名を足すか重みを変えるだけで差し替えられる。

## 手順

1. 入力分布を作る（e-Stat → `from_histogram`）
2. 目標系列を作る（`mlit::price_index_targets`、REINS などを転記した長形式 CSV → `TargetSet::from_csv`）
3. 観測期間の金利をシナリオにする（日本銀行の統計 → `Path`）
4. **合成データで識別性を確認する**（下記）。復元できないパラメータは、実データでも決まらない
5. Morris 法で損失に効くパラメータを絞る
6. 絞ったパラメータを `calibrate` で推定する。1候補あたり複数 seed で平均し、乱数のばらつきが探索を左右しないようにする
7. 推定値を `HousingConfig` に入れて、Phase 4 のシナリオ比較と Phase 7 のバックテストに使う

## 合成データでの検証

`cargo run --release -p abmseed-housing --features parallel --example calibrate_housing`

既知の値（需要 ×1.15、転居売却 110bps/月、売り手の値引き幅 500bps、買い手の交渉力 4000bps）で、較正に使わない6 seed から四半期系列を作った。それを、別の3 seed の平均で較正した結果（104回評価、この環境の並列実行で約8秒）:

| パラメータ | 真値 | 推定値 | 誤差（範囲に対する割合） |
| --- | --- | --- | --- |
| demand_scale | 1.15 | 1.08 | 6.5% |
| resale_hazard_bps | 110 | 108.7 | 0.8% |
| seller_discount_bps | 500 | 563.7 | 3.5% |
| buyer_power_bps | 4000 | 4150.8 | 1.5% |

損失は既定値 0.090、真値 0.038、推定値 0.036。推定値の損失が真値より小さいのは、較正に使った seed のばらつきに合わせ込んでいるため。Morris 法では、転居売却率・需要・交渉力の順に損失への影響が大きく、価格期待の重みや値下げ率はこの期間・この指標ではほとんど効かなかった（識別しにくい）。

`tests/calibration.rs` は小さな設定で同じ復元を CI で確認する（2パラメータ、範囲の15%以内、既定値より損失が小さいこと）。汎用部分は `abmseed-calibration/tests/properties.rs` で、ラテン超方格の層化、二次関数の最小点の発見、線形モデルでの Morris 効果が傾きに一致すること、Mean 正規化の尺度不変性を確認している。

## Sobol 指数と ABC-SMC

Morris 法で絞ったパラメータについて、出力の分散のうち各パラメータが説明する割合を `sobol` で定量化し、観測に合うパラメータの分布を `abc_smc` で推定する。どちらもモデルを関数として受け取るので、住宅モデル以外にも使える。

```rust
use abmseed_calibration::{AbcOptions, Parameter, ParameterSpace, abc_smc, sobol};

let space = ParameterSpace::new(vec![
    Parameter::new("a", 0.0, 1.0),
    Parameter::new("b", 0.0, 1.0),
])?;
// 1024 × (2 + 2) 回評価、区間は200回の再標本化
let indices = sobol(&space, 1024, 200, 7, |x| vec![x[0] + x[0] * x[1]])?;
// 観測された要約統計量 [0.6] に合う (a, b) の事後分布
let result = abc_smc(&space, &[0.6], &[0.1], &AbcOptions { particles: 500, seed: 1, ..Default::default() },
    |x, seed| vec![x[0] + x[0] * x[1]])?; // 確率的なモデルは seed を使う
let posterior = result.posterior();
println!("{:?} {:?}", posterior.mean(), posterior.quantile(0, 0.975));
println!("{indices:?}");
```

**Sobol 指数**　A・B の2行列（各 $n$ 点、一様乱数）と、A の第 $i$ 列を B に替えた $AB^{(i)}$ で評価する。出力を平均で中心化したうえで、1次効果は Saltelli (2010)、全効果は Jansen の推定式で求める。これは `scipy.stats.sobol_indices(method="saltelli_2010")` と同じ式で、CI では同じモデル出力を SciPy に渡して $10^{-10}$ 以内で一致することを確かめる（`examples/sobol_scipy.rs`、`scripts/check-sobol-scipy.py`）。試験では Ishigami 関数の解析値と0.02以内、線形モデルで1次効果と全効果が $a_i^2 / \sum a^2$ に一致することを確認する。

**ABC-SMC**　第0世代は事前分布から $N$ 粒子を引く。以後の世代は、前の世代の距離の分位点（既定は中央値）を許容誤差とし、重みに従って選んだ祖先を分散が加重分散の2倍のガウス核で動かし、範囲内かつ許容誤差以内の提案を受け入れる（Beaumont et al. 2009）。重みは一様事前分布のもとで $1 / \sum_j w_j K(\theta \mid \theta_j)$。世代数、最小許容誤差、最小受理率、総実行回数の上限で止まり、理由を `stopped` に残す。試験では、一様事前分布と正規モデルで事後分布 $N(1.2, 0.2^2)$ の平均・標準偏差・95%点を再現することを確認する。

推定の誤差の実測と、回帰補正・全共分散カーネルは[推定の精度](accuracy.md)を参照。

**再現性**　乱数はすべて seed・世代・提案番号から決まり、各提案のモデル実行にも固有の seed を渡す。評価は `abmseed::sweep` で一括して行い提案順に受理するので、`parallel` 機能の有無で結果は変わらない。

Python 版の参照実装（`tools/experiment/sobol_sensitivity.py`、`tools/experiment/abc_smc.py`）は Schelling 専用・標準ライブラリのみの実験ツールで、このクレートとは独立している。

## Python から使う

v0.2.1 から、同じ関数を `abmseed.calibration` と `abmseed.housing` で使える。パラメータは `{名前: (下限, 上限)}` の辞書、モデルは値のリストを受け取って数値（または数値の列）を返す普通の関数。評価は Rayon のスレッドで行い、abmseed のシミュレーション（GIL を解放する）を呼ぶモデルは並列に走る。結果は計画の順に並べるので、スレッド数によらず同じ。スレッドセーフでないモデルには `threads=1` を渡す。

```python
import math
import random
from abmseed import calibration

PI = math.pi
space = {"x1": (-PI, PI), "x2": (-PI, PI), "x3": (-PI, PI)}

def ishigami(x):
    return math.sin(x[0]) + 7 * math.sin(x[1]) ** 2 + 0.1 * x[2] ** 4 * math.sin(x[0])

for s in calibration.sobol(ishigami, space, n=4096, resamples=100, seed=1):
    print(s.parameter, round(s.first, 2), round(s.total, 2), s.total_interval)

def mean_of_draws(values, seed):  # ABC-SMC は提案ごとに seed を渡す
    rng = random.Random(seed)
    return [sum(rng.gauss(values[0], 1.0) for _ in range(20)) / 20]

posterior = calibration.abc_smc(mean_of_draws, {"mu": (-3, 3)}, [0.8],
                                particles=200, generations=4, seed=2)
print(posterior.mean(), posterior.quantile("mu", 0.05), posterior.quantile("mu", 0.95))
```

住宅モデルの合成データ復元（`examples/calibrate_housing.rs` の縮小版）:

```python
from abmseed import housing

shock = housing.scenario(annual_rate_bps=housing.path(150, (30, 250)))
truth = housing.configure({"demand_scale": 1.15, "seller_discount_bps": 500})
observed = calibration.targets_from_series(
    housing.simulate(truth, shock, seeds=[1001, 1002, 1003], periods=8),
    mean_normalized=[])
space = {k: housing.default_space()[k] for k in ("demand_scale", "seller_discount_bps")}

def loss(values):
    config = housing.configure(dict(zip(space, values)))
    return calibration.target_loss(observed, housing.simulate(config, shock, seeds=[1, 2, 3],
                                                              periods=8)).total

fit = calibration.calibrate(loss, space, initial_points=8, refinement_rounds=4)
print(fit.best, fit.loss)
```

観測 CSV（`series,period,value[,weight]`）は `calibration.targets_from_csv`、国土交通省の取引価格 CSV は `housing.mlit_targets` で読み込む。

## 実データで較正するには

この環境からは国土交通省・REINS・e-Stat のサイトに接続できない（ネットワーク設定で許可されていない）ため、実データの取得は手元か、ホストを許可した環境で行う。

- **不動産情報ライブラリの API**: 利用申請で API キーが必要。取得した CSV または JSON を UTF-8 の CSV にして `mlit::price_index_targets` に渡す。列名は `mlit::DEFAULT_COLUMNS` で、実ファイルの見出しと照合してから使う（提供元が形式を変えたことがある）
- **REINS**: 月例速報は PDF/Excel なので、必要な系列を長形式 CSV に転記する
- **e-Stat**: 所得・貯蓄の階級別度数を `from_histogram` に渡す。API を使う場合は appId が必要
- **利用条件**: 各データの利用規約（出典の表示など）を確認し、リポジトリにデータを含めるかどうかを決める

## 未実装

- 較正・感度分析の Wasm バインディング（Python は v0.2.1 で対応）
- ABC-SMC の事後分布を住宅モデルの実データ較正に使うこと（実データがない）
- 実データの取得スクリプトと、地域の対応表（東京の市区町村 → 地域）。Phase 8 の東京モデルで用意する
- 10万世帯規模での較正時間の計測
