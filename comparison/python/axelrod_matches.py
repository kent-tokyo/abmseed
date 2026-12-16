"""Optional deterministic cross-check with Axelrod 4.14.0."""
from itertools import product
import axelrod as axl
from abmseed import games

strategies = {
    "cooperate": axl.Cooperator, "defect": axl.Defector,
    "tit_for_tat": axl.TitForTat, "grim": axl.Grudger,
    "pavlov": axl.WinStayLoseShift, "two_tats": axl.TitFor2Tats,
    "suspicious": axl.SuspiciousTitForTat,
}
for left, right in product(strategies, repeat=2):
    match = axl.Match((strategies[left](), strategies[right]()), turns=100)
    actions = match.play()
    history = games.play(left, right, 100)
    assert [r.played for r in history] == [
        (x == axl.Action.D, y == axl.Action.D) for x, y in actions
    ], (left, right)
    assert [r.scores for r in history] == match.scores(), (left, right)
print(f"Axelrod {axl.__version__}: 49 matches, 4900 rounds agree")
