"""One-shot economic games for small reproducible agent experiments.

All returns are payoffs in the same units as inputs. Each function validates
its complete input before computing payoffs. They are mathematical models,
not claims about observed behavior or estimates of real-world outcomes.
"""
import math

MAX_AGENTS = 1000
MAX_VALUE = 1e100


def _num(value, name, *, nonnegative=True):
    if type(value) not in (int, float):
        raise ValueError(f'{name} must be a finite number')
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f'{name} is out of range') from None
    if not math.isfinite(value) or abs(value) > MAX_VALUE or (nonnegative and value < 0):
        raise ValueError(f'{name} is out of range')
    return value


def _vector(values, name):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= MAX_AGENTS:
        raise ValueError(f'{name} must contain 1 to {MAX_AGENTS} values')
    return [_num(value, name) for value in values]


def _probability(value, name):
    value = _num(value, name)
    if value > 1:
        raise ValueError(f'{name} must not exceed 1')
    return value


def _paired(a, b):
    x, y = _vector(a, 'values'), _vector(b, 'actions')
    if len(x) != len(y):
        raise ValueError('values and actions must have equal lengths')
    return x, y


def dictator(endowment, gift):
    """One participant gives a portion of their endowment to another."""
    e, g = _num(endowment, 'endowment'), _num(gift, 'gift')
    if g > e: raise ValueError('gift exceeds endowment')
    return e-g, g


def ultimatum(endowment, offer, minimum):
    """The responder accepts exactly when offer >= minimum; rejection pays zero."""
    e, o, m = _num(endowment, 'endowment'), _num(offer, 'offer'), _num(minimum, 'minimum')
    if o > e: raise ValueError('offer exceeds endowment')
    return (e-o, o) if o >= m else (0.0, 0.0)


def trust(endowment, sent, multiplier, returned):
    """Sent funds are multiplied; the receiver may return part of the proceeds."""
    e, s, m, r = (_num(v, n) for v, n in ((endowment, 'endowment'), (sent, 'sent'), (multiplier, 'multiplier'), (returned, 'returned')))
    if s > e or r > s*m: raise ValueError('transfer exceeds available funds')
    return e-s+r, s*m-r


def gift_exchange(wage, effort, benefit, effort_cost):
    """Employer receives benefit*effort less wage; worker receives wage less cost."""
    w, e, b, c = (_num(v, n) for v, n in ((wage, 'wage'), (effort, 'effort'), (benefit, 'benefit'), (effort_cost, 'effort_cost')))
    return b*e-w, w-c*e*e


def bilateral_trade(buyer_value, seller_cost, price):
    """Voluntary trade occurs when seller cost <= price <= buyer value."""
    v, c, p = _num(buyer_value, 'buyer_value'), _num(seller_cost, 'seller_cost'), _num(price, 'price')
    return (v-p, p-c) if c <= p <= v else (0.0, 0.0)


def nash_bargaining(surplus, row_weight, row_disagreement=0, column_disagreement=0):
    """Weighted Nash allocation of a nonnegative divisible surplus."""
    s, w = _num(surplus, 'surplus'), _probability(row_weight, 'row_weight')
    a, b = _num(row_disagreement, 'row_disagreement', nonnegative=False), _num(column_disagreement, 'column_disagreement', nonnegative=False)
    return a+w*s, b+(1-w)*s


def public_goods(endowments, contributions, multiplier):
    """Contributions are multiplied and the proceeds are shared equally."""
    e, c = _paired(endowments, contributions)
    m = _num(multiplier, 'multiplier')
    if any(x > y for x, y in zip(c, e)): raise ValueError('contribution exceeds endowment')
    share = m*math.fsum(c)/len(c)
    return [x-y+share for x, y in zip(e, c)]


def threshold_public_goods(endowments, contributions, threshold, reward):
    """Each participant receives reward if total contributions meet threshold."""
    e, c = _paired(endowments, contributions)
    t, r = _num(threshold, 'threshold'), _num(reward, 'reward')
    if any(x > y for x, y in zip(c, e)): raise ValueError('contribution exceeds endowment')
    bonus = r if math.fsum(c) >= t else 0.0
    return [x-y+bonus for x, y in zip(e, c)]


def volunteer(actions, benefit, cost):
    """A volunteer pays cost; everyone gets benefit if anyone volunteers."""
    if not isinstance(actions, (list, tuple)) or not 1 <= len(actions) <= MAX_AGENTS or any(type(a) is not bool for a in actions):
        raise ValueError('actions must be a nonempty boolean list')
    b, c = _num(benefit, 'benefit'), _num(cost, 'cost')
    provided = any(actions)
    return [(b if provided else 0.0) - (c if a else 0.0) for a in actions]


def common_pool(extractions, capacity, unit_value):
    """Over-extraction is proportionally rationed to a fixed renewable capacity."""
    x = _vector(extractions, 'extractions')
    c, v = _num(capacity, 'capacity'), _num(unit_value, 'unit_value')
    total = math.fsum(x)
    factor = min(1.0, c/total) if total else 0.0
    return [v*a*factor for a in x]


def nonlinear_public_goods(endowments, contributions, multiplier, saturation):
    """Benefits saturate at multiplier*total/(1 + saturation*total)."""
    e, c = _paired(endowments, contributions)
    m, s = _num(multiplier, 'multiplier'), _num(saturation, 'saturation')
    if any(x > y for x, y in zip(c, e)): raise ValueError('contribution exceeds endowment')
    total = math.fsum(c)
    share = (m * total / (1 + s * total)) / len(c)
    return [x-y+share for x, y in zip(e, c)]


def club_good(members, benefit, cost):
    """Members receive benefit shared among members and each pays cost."""
    if not isinstance(members, (list, tuple)) or not 1 <= len(members) <= MAX_AGENTS or any(type(x) is not bool for x in members):
        raise ValueError('members must be a nonempty boolean list')
    b, c = _num(benefit, 'benefit'), _num(cost, 'cost')
    count = sum(members)
    return [(b/count-c if member else 0.0) for member in members]


def _auction(values, bids, reserve):
    values, bids = _paired(values, bids)
    reserve = _num(reserve, 'reserve')
    eligible = [i for i in range(len(bids)) if bids[i] >= reserve]
    # Lower index wins ties; this is explicit and reproducible.
    ranking = sorted(eligible, key=lambda i: (-bids[i], i))
    return values, bids, reserve, ranking


def first_price_auction(values, bids, reserve=0):
    """Highest eligible bidder pays its own bid, with index tie-breaking."""
    values, bids, _, ranking = _auction(values, bids, reserve)
    payoffs = [0.0]*len(bids)
    if ranking: payoffs[ranking[0]] = values[ranking[0]]-bids[ranking[0]]
    return payoffs


def second_price_auction(values, bids, reserve=0):
    """Highest eligible bidder pays max(reserve, second-highest eligible bid)."""
    values, bids, reserve, ranking = _auction(values, bids, reserve)
    payoffs = [0.0]*len(bids)
    if ranking:
        price = bids[ranking[1]] if len(ranking)>1 else reserve
        payoffs[ranking[0]] = values[ranking[0]]-price
    return payoffs


def all_pay_auction(values, bids, reserve=0):
    """All bidders pay their bids even when no bid meets reserve."""
    values, bids, _, ranking = _auction(values, bids, reserve)
    payoffs = [-b for b in bids]
    if ranking: payoffs[ranking[0]] += values[ranking[0]]
    return payoffs


def uniform_price_auction(values, bids, units, reserve=0):
    """Unit-demand bidders win up to units and pay the highest losing bid or reserve."""
    values, bids, reserve, ranking = _auction(values, bids, reserve)
    if type(units) is not int or not 1 <= units <= len(bids): raise ValueError('invalid units')
    price = bids[ranking[units]] if len(ranking) > units else reserve
    payoffs = [0.0]*len(bids)
    for i in ranking[:units]: payoffs[i] = values[i]-price
    return payoffs


def proportional_allocation(values, bids):
    """Each pays its bid and receives a share proportional to that bid."""
    values, bids = _paired(values, bids)
    total = math.fsum(bids)
    return [v*b/total-b if total else 0.0 for v, b in zip(values, bids)]


def cournot(quantities, intercept, slope, unit_costs):
    """Homogeneous firms share price max(0, intercept - slope * total quantity)."""
    q, c = _paired(quantities, unit_costs)
    a, b = _num(intercept, 'intercept'), _num(slope, 'slope')
    price = max(0.0, a-b*math.fsum(q))
    return [(price-cost)*quantity for quantity, cost in zip(q, c)]


def bertrand(prices, unit_costs, demand):
    """Lowest-price firms share fixed demand equally; higher prices sell nothing."""
    prices, costs = _paired(prices, unit_costs)
    d = _num(demand, 'demand')
    low = min(prices)
    count = prices.count(low)
    return [(price-cost)*d/count if price == low else 0.0 for price, cost in zip(prices, costs)]


def tullock_contest(efforts, prize):
    """Expected payoffs with win probability proportional to effort.

    If all efforts are zero the prize is split in expectation equally.
    """
    efforts = _vector(efforts, 'efforts')
    prize = _num(prize, 'prize')
    total = math.fsum(efforts)
    return [prize*(e/total if total else 1/len(efforts))-e for e in efforts]
