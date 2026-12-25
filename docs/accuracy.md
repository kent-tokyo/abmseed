# 推定の精度

正解が分かっている問題で、区間推定と事後分布の推定を測った結果。再現するには次を実行する。

```sh
cargo run --release -p abmseed-calibration --features parallel --example accuracy
```

## 少ない試行数の信頼区間

平均の95%区間が真の平均を含む割合（4000標本）。

| 試行数 | 分布 | ブートストラップ | t 区間 |
| --- | --- | --- | --- |
| 5 | 正規 | 84.0% | 95.0% |
| 5 | 指数 | 78.3% | 87.7% |
| 10 | 正規 | 90.3% | 95.2% |
| 10 | 指数 | 85.9% | 90.3% |
| 20 | 正規 | 92.9% | 95.5% |
| 20 | 指数 | 91.0% | 92.5% |
| 50 | 正規 | 94.1% | 94.8% |
| 50 | 指数 | 93.4% | 94.1% |

試行数（seed の数）が30未満なら、`bootstrap_mean_interval` より `mean_t_interval` を使う。対応のある比較は `paired_t_interval`。t 区間は観測が独立でおおむね正規分布に従うことを仮定する。指数分布のように歪んだ値では、t 区間でも少ない試行数では95%に届かないので、試行数を増やす。

```python
import abmseed

abmseed.mean_t_interval([0.31, 0.35, 0.30, 0.33, 0.36], 0.95)
abmseed.paired_t_interval([0.31, 0.35, 0.30], [0.36, 0.39, 0.33], 0.95)
```

## ABC-SMC の回帰補正とカーネル

ABC は観測の近くにある要約統計量を受け入れるため、事後分布が真より広くなる。問題は `y = (a + b + 0.1z, b + 0.4z)`、観測 `(0.6, 0.2)` で、真の事後標準偏差は a が0.412、b が0.400。500粒子、40 seed の平均。

| 世代 | カーネル | 標準偏差の誤差（補正前、a / b） | 補正後（a / b） | モデル実行回数 | 最終許容誤差 |
| --- | --- | --- | --- | --- | --- |
| 3 | componentwise | +115% / +71% | +7.5% / +3.1% | 5375 | 1.116 |
| 3 | full | +117% / +73% | +6.6% / +2.2% | 4470 | 1.119 |
| 5 | componentwise | +36% / +20% | +0.8% / -0.2% | 13405 | 0.528 |
| 5 | full | +35% / +20% | +1.3% / +0.4% | 9658 | 0.525 |
| 8 | componentwise | +3% / +1% | -1.5% / -1.3% | 52504 | 0.180 |
| 8 | full | +4% / +2% | -0.8% / -0.8% | 28019 | 0.172 |

- **回帰補正**（`AbcGeneration::regression_adjusted`、Python は `calibration.regression_adjust`）は、受理した粒子を要約統計量の局所線形回帰で観測値の位置へ移す（Beaumont ら 2002）。この問題は線形なので補正がよく合う。非線形の強いモデルでは効果が小さく、まず世代を進めて受理範囲を狭くする。要約統計量が定数や互いに線形な場合はエラーになる。
- **`kernel: full`**（Python は `kernel="full"`）は、加重共分散の全体で粒子を動かす（Filippi ら 2013）。パラメータに相関があるとき、同じ許容誤差に達する実行回数がこの問題で最大47%減る。既定は `componentwise` で、同じ seed の結果はこれまでと変わらない。

```python
from abmseed import calibration

space = {"a": (-3, 3), "b": (-3, 3)}


def model(v, seed):
    import random
    r = random.Random(seed)
    return [v[0] + v[1] + 0.1 * r.gauss(0, 1), v[1] + 0.4 * r.gauss(0, 1)]


result = calibration.abc_smc(model, space, [0.6, 0.2], generations=5, kernel="full", seed=1)
adjusted = calibration.regression_adjust(result, space, [0.6, 0.2])
print(adjusted.mean(), adjusted.quantile("a", 0.05), adjusted.quantile("a", 0.95))
```
