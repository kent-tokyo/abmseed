# 利用検証の手順

対象はRustまたはPythonでモデルを扱う利用者5人。実装担当者は観察に回り、参加者から求められた補助とその時刻を記録する。ツールの試行順と課題の割当を交互に変え、同じ答えを覚えた状態で2回目を行わないようにする。参加者の実名は計測表に含めない。

| 課題 | 操作 | 提出内容 |
| --- | --- | --- |
| A | 満足条件30%・40%、seed 0〜99、100ステップを実行し、評価者が指定したseed 75を調べる | 平均差と区間、最初の判断差と移動差のステップ・個体ID・根拠 |
| B | 満足条件25%・45%、seed 100〜199、100ステップを実行し、評価者が指定するseed 175を調べる | Aと同じ項目 |

盤面は256×256で入居率80%。各ツールが同じ同期更新、空き区画の選択規則、競合の解決規則を実装した状態から始め、セットアップ時間は別に計測する。乱数と個体IDが異なる実装を使う場合は、各ツールの結果に固有の正答をあらかじめ作る。同一仕様を用意できない場合は製品間の時間比を算出せず、使用上の障害を記録する。

評価者は回答を伏せたまま、対比較の結果と個体トレースを保存する。条件の取り違え、試行数、集計値、判定と実際の移動の区別を採点する。1件の計測に参加者ID、ツール・版、課題、実施順、所要秒数、回答の正誤、介助の有無、つまずいた操作を残す。中断した試行も集計対象に載せ、完了者の時間と中断件数を報告する。

合格の目安は5人中4人以上が15分以内に正答し、両方を完了した参加者の所要時間の中央値がModelly比で30%以上短いこと。5人の結果は予備評価として扱う。現時点で参加者による計測は未実施。

評価者はPythonのwheelをインストールした環境で次を実行し、abmseedの正答を作成できる。両課題で、指定seedの一括結果と個別の再生結果が一致することを確認してから、集計と行動差を出力する。別ライブラリを採点するときは、その実装から得た正答を使う。

```sh
python comparison/python/evaluation_reference.py A > answers-a.json
python comparison/python/evaluation_reference.py B > answers-b.json
```

測定表はCSVで保存する。列は `participant,tool,version,case,order,seconds,outcome,assistance,notes` とし、ツール名は `abmseed` と `modelly`、結果は `pass`・`fail`・`abandoned` を使う。各参加者について、結果が中断でも両方の試行を記録する。中央値による時間比較には、両方の課題に正答した参加者を含める。中断件数も別途報告する。

```sh
python comparison/python/score_evaluation.py trials.csv
```

## 開発者による事前確認

Modellyの標準分居モデルは個体をランダムな順で動かす。評価では同期更新の条件を揃えるため、Modelly 1.5.2の実行ループ上で独立したNumPy版の同じルールを動かす。初期配置とキー付き乱数は同じものを使用した。Modellyの標準例の使いやすさや描画性能は、この試験の測定対象に含めない。

```sh
python -m pip install 'modelly-abm==1.5.2'
python comparison/python/modelly_evaluation.py A --verify --output modelly-a.json
python comparison/python/modelly_evaluation.py B --verify --output modelly-b.json
```

Macの開発環境では両課題で、各200試行の最終統計、平均差と信頼区間、指定seedの最初の判断差と移動差がabmseedの値と一致した。浮動小数点の集計値は絶対誤差10⁻¹²以内とした。この確認に参加者は含まれず、所要時間の短縮や合格率は未検証。
