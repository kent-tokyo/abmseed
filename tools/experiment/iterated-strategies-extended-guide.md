# Additional repeated-game strategies

This repository experiment tool provides 20 deterministic policies for binary repeated games. `False` means cooperation and `True` means defection. Supply equal-length lists or tuples of realized moves. Execute each player's decision against the same pre-round histories, then apply any noise before appending the actual moves.

```python
from tools.experiment.iterated_strategies_extended import decide
assert decide('cooperator_hunter', [False] * 4, [False] * 4)
```

The independent policies are `cooperator_hunter`, `defector_hunter`, `double_resurrection`, `easy_go`, `handshake`, `hard_prober`, `level_punisher`, `prober`, `prober2`, `prober3`, `resurrection`, `short_memory`, `slow_tit_for_two_tats`, `thue_morse`, `tricky_cooperator`, `tricky_defector`, `fortress3`, `fortress4`, `grumpy`, and `soft_grudger`. Some are related probing or finite-state variants, but have distinct decision rules. Fortress and punishment policies replay their state from the opponent's history on each call.

This is a Python reference implementation intended for short experiments. It scans the history for each decision, does not supply a match runner or payoffs, and is not yet integrated into the pending Rust games crate. Install Axelrod 4.14.0 separately and run `PYTHONPATH=. python tools/experiment/check_iterated_strategies_extended.py` to compare 200 deterministic matches against ten opponents. The comparison is optional and is not part of PR CI.
