//! Continuous double auction with the zero-intelligence traders of Gode and
//! Sunder. Each buyer wants one unit and each seller has one unit.
use abmseed_core::{Model, sample};
use serde::Serialize;

/// Random streams: who quotes, the quoted price and the private values.
const TRADER_STREAM: u32 = 26;
const PRICE_STREAM: u32 = 126;
const INIT_STREAM: u32 = 226;
const MAX_SIDE: usize = 1 << 20;

#[derive(Debug, Clone)]
pub struct DoubleAuction {
    values: Vec<u32>,
    costs: Vec<u32>,
    max_price: u32,
    /// Whether traders refuse to quote at a loss.
    budget: bool,
    /// Traders still in the market, buyers before sellers.
    waiting: Vec<u32>,
    bid: Option<(u32, u32)>,
    ask: Option<(u32, u32)>,
    prices: Vec<u32>,
    surplus: i64,
    max_surplus: u64,
    seed: u64,
    tick: u64,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct AuctionStats {
    pub tick: u64,
    pub trades: u32,
    pub last_price: Option<u32>,
    /// Sum of value minus cost over all trades.
    pub surplus: i64,
    /// Surplus of the competitive equilibrium, the most any matching can reach.
    pub max_surplus: u64,
    /// `surplus / max_surplus`, or 0 when no trade can gain.
    pub efficiency: f64,
}

impl DoubleAuction {
    /// Values and costs drawn uniformly from 1 to `max_price`. With
    /// `budget`, buyers never bid above their value and sellers never ask
    /// below their cost.
    pub fn new(
        buyers: u32,
        sellers: u32,
        max_price: u32,
        budget: bool,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if buyers as usize > MAX_SIDE || sellers as usize > MAX_SIDE {
            return Err("at most 2^20 buyers and sellers");
        }
        if !(1..=1_000_000).contains(&max_price) {
            return Err("max price out of range");
        }
        let draw = |i| 1 + sample(seed, 0, i, INIT_STREAM, max_price);
        let values = (0..buyers).map(draw).collect();
        let costs = (buyers..buyers + sellers).map(draw).collect();
        Self::from_values(values, costs, max_price, budget, seed)
    }
    pub fn from_values(
        values: Vec<u32>,
        costs: Vec<u32>,
        max_price: u32,
        budget: bool,
        seed: u64,
    ) -> Result<Self, &'static str> {
        if values.is_empty()
            || costs.is_empty()
            || values.len() > MAX_SIDE
            || costs.len() > MAX_SIDE
        {
            return Err("need 1 to 2^20 buyers and sellers");
        }
        if !(1..=1_000_000).contains(&max_price)
            || values.iter().chain(&costs).any(|&p| p < 1 || p > max_price)
        {
            return Err("values and costs must be 1 to the max price");
        }
        let mut demand = values.clone();
        demand.sort_unstable_by(|a, b| b.cmp(a));
        let mut supply = costs.clone();
        supply.sort_unstable();
        let max_surplus = demand
            .iter()
            .zip(&supply)
            .map(|(&v, &c)| u64::from(v.saturating_sub(c)))
            .sum();
        Ok(Self {
            waiting: (0..(values.len() + costs.len()) as u32).collect(),
            values,
            costs,
            max_price,
            budget,
            bid: None,
            ask: None,
            prices: Vec::new(),
            surplus: 0,
            max_surplus,
            seed,
            tick: 0,
        })
    }
    pub fn values(&self) -> &[u32] {
        &self.values
    }
    pub fn costs(&self) -> &[u32] {
        &self.costs
    }
    /// Price of every trade so far.
    pub fn prices(&self) -> &[u32] {
        &self.prices
    }
    fn trade(&mut self, buyer: u32, seller: u32, price: u32) {
        let value = self.values[buyer as usize];
        let cost = self.costs[seller as usize - self.values.len()];
        self.surplus += i64::from(value) - i64::from(cost);
        self.prices.push(price);
        self.waiting.retain(|&t| t != buyer && t != seller);
        self.bid = None;
        self.ask = None;
    }
}

impl Model for DoubleAuction {
    type Output = AuctionStats;
    /// One random trader still in the market quotes a random price. A quote
    /// that crosses the best opposite quote trades at that standing price and
    /// clears the book; a better quote replaces the best one on its side.
    fn step(&mut self) {
        let tick = self.tick;
        self.tick += 1;
        if self.waiting.is_empty() {
            return;
        }
        let pick = sample(self.seed, tick, 0, TRADER_STREAM, self.waiting.len() as u32);
        let trader = self.waiting[pick as usize];
        let buyers = self.values.len() as u32;
        let price =
            |low: u32, high: u32| low + sample(self.seed, tick, 0, PRICE_STREAM, high - low + 1);
        if trader < buyers {
            let limit = if self.budget {
                self.values[trader as usize]
            } else {
                self.max_price
            };
            let bid = price(1, limit);
            match self.ask {
                Some((seller, ask)) if bid >= ask => self.trade(trader, seller, ask),
                _ if self.bid.is_none_or(|(_, best)| bid > best) => self.bid = Some((trader, bid)),
                _ => {}
            }
        } else {
            let limit = if self.budget {
                self.costs[(trader - buyers) as usize]
            } else {
                1
            };
            let ask = price(limit, self.max_price);
            match self.bid {
                Some((buyer, bid)) if ask <= bid => self.trade(buyer, trader, bid),
                _ if self.ask.is_none_or(|(_, best)| ask < best) => self.ask = Some((trader, ask)),
                _ => {}
            }
        }
    }
    fn observe(&self) -> AuctionStats {
        AuctionStats {
            tick: self.tick,
            trades: self.prices.len() as u32,
            last_price: self.prices.last().copied(),
            surplus: self.surplus,
            max_surplus: self.max_surplus,
            efficiency: if self.max_surplus == 0 {
                0.0
            } else {
                self.surplus as f64 / self.max_surplus as f64
            },
        }
    }
}
