# Deterministic repeated-game strategies

This repository experiment tool offers 20 additional deterministic strategies for repeated binary-action games. They use realized action histories, with `False` for cooperation and `True` for defection. The caller maintains independent histories for each participant, applies any action noise, and passes equal-length histories to `decide` before each simultaneous round.

```python
from tools.experiment.iterated_strategies import decide
assert decide('hard_tit_for_tat', [False, False], [True, False]) is True
```

The strategies are `anti_tit_for_tat`, `appeaser`, `bully`, `aggravater`, `doubler`, `fool_me_once`, `forgiver`, `forgiving_tit_for_tat`, `grudger_alternator`, `hard_tit_for_tat`, `hard_tit_for_two_tats`, `opposite_grudger`, `sneaky_tit_for_tat`, `spiteful_tit_for_tat`, `majority`, `hard_majority`, `alternator`, `cycler_ccd`, `cycler_ddc` and `cycler_cccd`. Majority ties cooperate except under hard majority. Hard Tit-for-Tat remembers the last three opponent actions. The cyclers repeat their named action sequences. Forgiver and forgiving Tit-for-Tat use a 10% defection threshold.

`decide` validates and scans histories on each call. Its cost is linear in the history length, so this reference implementation is intended for small experiments. It does not supply a match runner, calculate payoffs, or integrate with the separately proposed Rust games crate. For comparison with Axelrod 4.14.0, install it separately and run `PYTHONPATH=. python tools/experiment/check_iterated_strategies.py`. The comparison covers 160 deterministic matches of 100 rounds, including eight opponents for every strategy.
