# One-shot economic games

These pure Python experiment functions compute payoffs from supplied actions. They do not choose actions, update agent state, simulate time, solve equilibria, or infer real behavior. They are repository tools and are not included in the published Python wheel. Parameters and return values use the caller's chosen consistent payoff units.

```python
from tools.experiment import economic_games as games

assert games.public_goods([10, 8], [4, 2], multiplier=2) == [12, 12]
assert games.second_price_auction([10, 9], [7, 4]) == [6, 0]
```

| Function | Model and return convention |
| --- | --- |
| `dictator` | Sender divides their endowment between two participants |
| `ultimatum` | A responder accepts an offer at or above the stated minimum; otherwise both receive zero |
| `trust` | The receiver obtains a multiplied transfer and returns a specified part |
| `gift_exchange` | Employer payoff is benefit × effort − wage; worker payoff is wage − cost × effort² |
| `bilateral_trade` | Buyer and seller trade only when cost ≤ price ≤ buyer value |
| `nash_bargaining` | Weighted division of a supplied nonnegative surplus above two disagreement payoffs |
| `public_goods` | Contributions are multiplied and the proceeds are split equally |
| `threshold_public_goods` | Each participant receives a fixed reward when total contributions meet the threshold |
| `volunteer` | Everyone gets a benefit if any participant volunteers; volunteers pay a cost |
| `common_pool` | Extraction is proportionally rationed to fixed capacity |
| `nonlinear_public_goods` | Total return is multiplier × contributions / (1 + saturation × contributions) |
| `club_good` | Members divide a fixed benefit equally and each pays a cost |
| `first_price_auction` | Highest qualifying bidder wins and pays its bid |
| `second_price_auction` | Highest qualifying bidder pays the next qualifying bid, or the reserve |
| `all_pay_auction` | Highest qualifying bidder wins; all participants pay their bids |
| `uniform_price_auction` | Unit-demand winners pay the highest losing qualifying bid, or the reserve |
| `proportional_allocation` | Each pays its bid and receives its proportional share of one divisible item |
| `cournot` | Firms sell chosen quantities at max(0, intercept − slope × total quantity) |
| `bertrand` | Lowest-price firms divide a fixed demand equally, without a capacity constraint |
| `tullock_contest` | Expected prize share is proportional to effort; zero total effort divides the prize equally |

Auction ties are resolved by the lowest input index. A bid equal to reserve qualifies. Auctions return participant utilities rather than seller revenue. The common-pool model has no extraction cost. The contest returns expectations rather than drawing a stochastic winner. The bargaining formula is interpreted continuously at weights 0 and 1. Negative payoffs are allowed where a cost or bid exceeds a benefit. These choices should be adapted when a research model assumes different rules.

All nonnegative quantities and actions must be finite and at most 1e100. Nash disagreement payoffs may be negative. Lists contain at most 1,000 participants. Float rounding applies. Run `python -m unittest discover -s tests/experiment -p test_economic_games.py` from the repository root.
