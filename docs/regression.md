# 実験結果の回帰分析: `abmseed.regression`

多くの run の結果を「どの条件が、どれだけ結果を動かしたか」にまとめます。計算は Rust（`abmseed-calibration` の `ols`、`logit`、`partial_correlation`）で、追加の依存はありません。

```python
import math
import random

from abmseed import regression as reg

# 1行が1観測。experiment.DataCollector.model_rows() や abmseed.table.Table もそのまま渡せる。
r = random.Random(1)
seed_effect = [r.gauss(0, 2) for _ in range(20)]
rows = []
for price in (1.0, 2.0, 3.0, 4.0):
    for policy in ("none", "subsidy"):
        for seed in range(20):
            sales = 30 - 4 * price + (5 if policy == "subsidy" else 0) + seed_effect[seed] + r.gauss(0, 1)
            rows.append({"seed": seed, "price": price, "policy": policy, "sales": sales,
                         "sold_out": r.random() < 1 / (1 + math.exp(-(sales - 20) / 3))})

fit = reg.ols(rows, "sales", ["price", reg.dummies("policy", base="none")], fixed_effects="seed")
for line in fit.table():
    print(line)
print(fit.r_squared, fit.vif)
print(fit.marginal_effect("price", rows))
```

## 項

| 書き方 | 列 |
| --- | --- |
| `"x"` | x |
| `reg.square("x")`、`reg.log("x")` | x²、ln x（x は正） |
| `reg.dummies("kind", base=...)` | 基準以外の水準ごとの定数項ダミー。基準を省くと最小の水準 |
| `reg.interaction(reg.dummies("kind"), "x")` | 係数ダミー（水準ごとの傾きの差）。元の項も一緒に指定する |

式の文字列（`y ~ x`）は受け付けません。

## 推定方法

- **`ols`** は最小二乗法です。標準誤差は既定で不均一分散に頑健な HC1、`covariance="classical"` で通常の式になります。`slopes_test` はすべての傾きが0という検定、`fit.test([...])` は指定した係数の同時検定です。
- **`fixed_effects="seed"`** はグループごとに切片を1つずつ置きます。全条件で同じ seed を使う実験では、seed ごとの差が取り除かれ、誤差が小さくなります。ダミー変数をすべて入れた回帰と同じ結果です。`r_squared` はグループ内の値です。
- **`cluster="..."`** は、同じグループの誤差が相関してよい標準誤差です。1つの run の複数の時点を観測にする場合、それらは独立ではないので run をクラスターにします。クラスターが少ない（目安として30未満）と区間は狭くなりがちです。
- **`logit`** は結果が0か1の場合です。`odds_ratios` はオッズ比、確率の変化は `marginal_effect` を使います。ある項で結果が完全に分かれる場合は、有限の推定値がないのでエラーになります。
- **`partial_correlation`** は、他の変数の線形な影響を除いた相関です。`rank=True` は順位に直してから計算する PRCC で、単調だが直線でない関係に向きます。

```python
logit = reg.logit(rows, "sold_out", ["price", reg.dummies("policy", base="none")], cluster="seed")
print(logit.odds_ratios)
print(logit.marginal_effect("price", rows))
print(reg.partial_correlation(rows, "price", "sales", rank=True))
```

## 読み方の注意

- 相関は因果ではありません。ただしシミュレーションの実験では、パラメータを自分で割り当て、他の条件と無関係に変えていれば、そのパラメータの係数はモデル内の因果効果と読めます。モデルが出力した値（価格や在庫など）を説明変数にした係数は、因果とは読めません。
- 結果が言えるのはモデルの中と、試したパラメータの範囲の中だけです。
- p 値は seed の数を増やせばいくらでも小さくなります。効果の大きさと区間を先に見てください。
- 2次項や交差項を入れたら、係数を単独で読まずに `marginal_effect` を使います。
- VIF が10を超える列は他の列とほぼ重なっていて、係数が不安定です（2次項とその元の列では普通に大きくなります）。

## 制限

- 100,000観測、64列まで。値は有限で、大きさ 1e100 以下。欠損は扱いません。
- 列が定数、または他の列の組み合わせで表せる場合は、列名を示してエラーにします。黙って落とすことはありません。
- 順序ロジット、多項ロジット、プロビット、操作変数法はありません。必要な場合は結果を pandas に渡して statsmodels などを使ってください。

## 検証

`crates/abmseed-calibration/tests/regression.rs` で、statsmodels 0.15 の値（`scripts/regression-reference.py`）との一致、固定効果とダミー変数の回帰の一致、クラスター標準誤差の区間の被覆率（40クラスターで94%）を確かめています。ロジットの HC1 と `ols` は同じく n/(n−k) を掛けます（statsmodels の Logit は掛けません）。

`scripts/check-regression-statsmodels.py`（CI で実行）は、インストールした wheel を次の参照実装と照合します。

- statsmodels 0.15: 乱数データ40組の OLS と logit（ダミー、交互作用、2乗、対数の項、3種類の標準誤差、同時 Wald 検定の統計量・自由度・p 値）、不均衡な地域×時点パネル10組の固定効果。
- 偏相関と順位偏相関: 相関行列の逆行列から求めた値と SciPy の順位・p 値（60組）。
- NIST StRD の悪条件データの認定値: Longley は係数13.5桁・標準誤差14.5桁、Wampler1 は9.1桁、Wampler2 は13.0桁が一致しました（Linux x86_64 で測定）。
- logit の完全分離と準完全分離はエラー、分離に近いデータは statsmodels と一致。

次数10の Filip は対象外です。
