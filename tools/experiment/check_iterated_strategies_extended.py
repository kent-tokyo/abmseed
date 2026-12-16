"""Optional history comparison with Axelrod 4.14.0."""
import axelrod as axl
from tools.experiment.iterated_strategies_extended import POLICIES, decide

mapping = dict(zip(POLICIES, (axl.CooperatorHunter, axl.DefectorHunter,
    axl.DoubleResurrection, axl.EasyGo, axl.Handshake, axl.HardProber,
    axl.LevelPunisher, axl.Prober, axl.Prober2, axl.Prober3, axl.Resurrection,
    axl.ShortMem, axl.SlowTitForTwoTats2, axl.ThueMorse, axl.TrickyCooperator,
    axl.TrickyDefector, axl.Fortress3, axl.Fortress4, axl.Grumpy, axl.SoftGrudger)))
opponents = (axl.Cooperator, axl.Defector, axl.TitForTat, axl.Alternator,
             axl.CyclerCCD, axl.Grudger, axl.SuspiciousTitForTat, axl.WinStayLoseShift,
             lambda: axl.Cycler(cycle="D" * 30 + "C" * 30),
             lambda: axl.Cycler(cycle="DDCCCD"))
for name, strategy in mapping.items():
    for opponent in opponents:
        own, other = [], []
        for tick, (a, b) in enumerate(axl.Match((strategy(), opponent()), turns=100).play()):
            expected = a == axl.Action.D
            actual = decide(name, own, other)
            assert actual == expected, (name, opponent.__name__, tick)
            own.append(expected)
            other.append(b == axl.Action.D)
print(f'{len(mapping)*len(opponents)} matches and {len(mapping)*len(opponents)*100} decisions match Axelrod {axl.__version__}')
