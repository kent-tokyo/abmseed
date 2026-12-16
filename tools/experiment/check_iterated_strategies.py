"""Optional independent match-history comparison against Axelrod 4.14.0."""
import axelrod as axl
from tools.experiment.iterated_strategies import STRATEGIES, decide

mapping = dict(zip(STRATEGIES, (
    axl.AntiTitForTat, axl.Appeaser, axl.Bully, axl.Aggravater, axl.Doubler,
    axl.FoolMeOnce, axl.Forgiver, axl.ForgivingTitForTat, axl.GrudgerAlternator,
    axl.HardTitForTat, axl.HardTitFor2Tats, axl.OppositeGrudger,
    axl.SneakyTitForTat, axl.SpitefulTitForTat, axl.GoByMajority, axl.HardGoByMajority,
    axl.Alternator, axl.CyclerCCD, axl.CyclerDDC, axl.CyclerCCCD,
)))
opponents = (axl.Cooperator, axl.Defector, axl.TitForTat, axl.Alternator,
             axl.CyclerCCD, axl.Grudger, axl.SuspiciousTitForTat, axl.WinStayLoseShift)
for name, strategy in mapping.items():
    for opponent in opponents:
        moves = axl.Match((strategy(), opponent()), turns=100).play()
        own, other = [], []
        for tick, (a, b) in enumerate(moves):
            expected = a == axl.Action.D
            actual = decide(name, own, other)
            assert actual == expected, (name, opponent.__name__, tick)
            own.append(expected)
            other.append(b == axl.Action.D)
print(f'{len(mapping) * len(opponents)} matches and {len(mapping) * len(opponents) * 100} decisions match Axelrod {axl.__version__}')
