//! The monthly step of the sample housing market.
use crate::config::MAX_ARRIVALS;
use crate::{ANNUAL_RATE, DEMAND, HousingConfig, INCOME, Observation, RegionObservation};
use abmseed_core::{draw, sample};
use abmseed_market::finance::{CreditPolicy, Loan, capitalized_value};
use abmseed_market::scenario::Scenario;
use abmseed_market::{Price, SearchMarket, Trade};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

const UNCHANGED: u64 = 10_000;
/// Quality is a unit's value relative to its region's typical unit, bps.
const QUALITY_SCALE: u128 = 10_000;
const DEVELOPER: u32 = u32::MAX;

// Random streams.
const S_HOUSEHOLD: u32 = 0x4855_0001;
const S_INVESTOR: u32 = 0x4855_0002;
const S_QUALITY: u32 = 0x4855_0003;
const S_RESALE: u32 = 0x4855_0004;
const S_ROUND: u32 = 0x4855_0005;
const S_INITIAL: u32 = 0x4855_0006;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
enum Kind {
    Household { income: Price, savings: Price },
    Investor { premium_ppm: u32 },
}

#[derive(Debug, Clone, Copy)]
struct Searcher {
    kind: Kind,
    region: usize,
    arrived_at: u64,
    switched: bool,
}

#[derive(Debug, Clone, Copy)]
struct Owner {
    region: usize,
    quality: u32,
    purchase_price: Price,
    loan: Option<Loan>,
    investor: Option<u32>,
}

/// Who is selling an active listing.
#[derive(Debug, Clone, Copy)]
struct Sale {
    owner: Option<(u32, Owner)>,
    quality: u32,
}

struct Region {
    market: SearchMarket,
    index: Price,
    history: Vec<Price>,
    listings: BTreeMap<u32, Sale>,
    trades_seen: usize,
    withdrawals_seen: usize,
    expectation_bps: i64,
    /// Quality-adjusted sale prices by tick, for the index window.
    window: Vec<(u64, Vec<Price>)>,
}

/// The sample housing market.
pub struct HousingMarket {
    config: HousingConfig,
    scenario: Scenario,
    seed: u64,
    tick: u64,
    regions: Vec<Region>,
    owners: BTreeMap<u32, Owner>,
    next_owner: u32,
    searchers: Vec<Searcher>,
    observations: Vec<Observation>,
}

/// The scenario's values for one month.
struct Month {
    tick: u64,
    annual_rate_bps: u64,
    rate_ppm: u32,
    demand_bps: u64,
    income_bps: u64,
}

fn scale(value: Price, bps: u64) -> Price {
    (u128::from(value) * u128::from(bps) / u128::from(UNCHANGED)) as Price
}

fn with_expectation(value: Price, expectation_bps: i64) -> Price {
    scale(value, (UNCHANGED as i64 + expectation_bps).max(0) as u64)
}

fn monthly_ppm(annual_bps: u64) -> u32 {
    u32::try_from(annual_bps.saturating_mul(100) / 12)
        .unwrap_or(u32::MAX)
        .min(1_000_000)
}

/// Integer part of `count * bps / 10000`, plus one with the probability of
/// the fractional part.
fn stochastic_count(count: u32, bps: u64, seed: u64, tick: u64, id: u32) -> u32 {
    let scaled = u64::from(count).saturating_mul(bps);
    let whole = scaled / UNCHANGED;
    let fraction = scaled % UNCHANGED;
    let extra = u64::from(sample(seed, tick, id, S_ROUND, 10_000)) < fraction;
    (whole + u64::from(extra)).min(u64::from(MAX_ARRIVALS)) as u32
}

/// Fill the price and time-on-market statistics of one month's sales.
fn summarize_trades(trades: &[Trade], o: &mut RegionObservation) {
    o.sales = trades.len() as u32;
    if trades.is_empty() {
        return;
    }
    let k = trades.len() as f64;
    o.mean_price = Some(trades.iter().map(|t| t.price as f64).sum::<f64>() / k);
    o.mean_time_on_market = Some(trades.iter().map(|t| t.time_on_market as f64).sum::<f64>() / k);
    o.mean_sale_to_list = Some(
        trades
            .iter()
            .map(|t| t.price as f64 / t.initial_ask.max(1) as f64)
            .sum::<f64>()
            / k,
    );
    o.marked_down_share = Some(trades.iter().filter(|t| t.ask < t.initial_ask).count() as f64 / k);
}

impl HousingMarket {
    pub fn new(config: HousingConfig, scenario: Scenario, seed: u64) -> Result<Self, &'static str> {
        config.validate()?;
        scenario.validate()?;
        if scenario
            .paths
            .keys()
            .any(|key| ![ANNUAL_RATE, DEMAND, INCOME].contains(&key.as_str()))
        {
            return Err("unknown scenario key: use annual_rate_bps, demand_bps or income_bps");
        }
        let mut model = Self {
            regions: Vec::new(),
            owners: BTreeMap::new(),
            next_owner: 0,
            searchers: Vec::new(),
            observations: Vec::new(),
            tick: 0,
            seed,
            scenario,
            config,
        };
        let rate = monthly_ppm(model.scenario.value_or(
            ANNUAL_RATE,
            0,
            model.config.base_annual_rate_bps,
        ));
        for (r, rc) in model.config.regions.clone().iter().enumerate() {
            let market =
                SearchMarket::new(model.config.market, draw(seed, 0, r as u32, 0x4855_0100))?;
            model.regions.push(Region {
                market,
                index: rc.typical_value,
                history: vec![rc.typical_value],
                listings: BTreeMap::new(),
                trades_seen: 0,
                withdrawals_seen: 0,
                expectation_bps: 0,
                window: Vec::new(),
            });
            for _ in 0..rc.initial_owners {
                let id = model.next_owner;
                let quality = rc.quality_bps.at(draw(seed, 0, id, S_INITIAL)) as u32;
                let price = model.value(r, quality);
                let investor = (sample(seed, 0, id, S_INITIAL + 1, 10_000)
                    < rc.initial_investor_share_bps)
                    .then(|| {
                        model
                            .config
                            .investor_premium_ppm
                            .at(draw(seed, 0, id, S_INVESTOR)) as u32
                    });
                let loan = if investor.is_some() {
                    None
                } else {
                    let age = sample(seed, 0, id, S_INITIAL + 2, model.config.mortgage_months);
                    let principal = scale(price, u64::from(model.config.max_loan_to_value_bps));
                    let mut loan = Loan::new(principal, rate, model.config.mortgage_months)?;
                    // Approximate a seasoned loan by paying it down.
                    for _ in 0..age.min(120) {
                        loan.pay();
                    }
                    Some(loan)
                };
                model.owners.insert(
                    id,
                    Owner {
                        region: r,
                        quality,
                        purchase_price: price,
                        loan,
                        investor,
                    },
                );
                model.next_owner += 1;
            }
        }
        Ok(model)
    }

    pub fn config(&self) -> &HousingConfig {
        &self.config
    }
    pub fn tick(&self) -> u64 {
        self.tick
    }
    pub fn observations(&self) -> &[Observation] {
        &self.observations
    }
    /// The regional market, for inspecting listings, buyers, and trades.
    pub fn market(&self, region: usize) -> Option<&SearchMarket> {
        self.regions.get(region).map(|r| &r.market)
    }
    /// Owners currently holding a unit in `region` (not listed).
    pub fn owners_in(&self, region: usize) -> usize {
        self.owners.values().filter(|o| o.region == region).count()
    }

    /// Current estimated value of a unit of `quality` in region `r`.
    fn value(&self, r: usize, quality: u32) -> Price {
        (u128::from(self.regions[r].index) * u128::from(quality) / QUALITY_SCALE) as Price
    }

    fn credit(&self, rate_ppm: u32) -> CreditPolicy {
        CreditPolicy {
            rate_ppm,
            periods: self.config.mortgage_months,
            max_payment_share_bps: self.config.max_payment_share_bps,
            max_loan_to_value_bps: self.config.max_loan_to_value_bps,
        }
    }

    fn reservation(&self, kind: Kind, region: usize, rate_ppm: u32, income_bps: u64) -> Price {
        let expectation = self.regions[region].expectation_bps;
        match kind {
            Kind::Household { income, savings } => {
                let limit = self
                    .credit(rate_ppm)
                    .max_price(savings, scale(income, income_bps))
                    .unwrap_or(0);
                // Expected falls hold households back; credit caps the rest.
                limit.min(with_expectation(limit, expectation))
            }
            Kind::Investor { premium_ppm } => with_expectation(
                self.investor_value(region, premium_ppm, rate_ppm),
                expectation,
            ),
        }
    }

    /// What a unit's rent is worth to an investor in region `r`.
    fn investor_value(&self, r: usize, premium_ppm: u32, rate_ppm: u32) -> Price {
        let rent = u128::from(self.regions[r].index)
            * u128::from(self.config.regions[r].rent_yield_ppm)
            / 1_000_000;
        capitalized_value(rent as Price, rate_ppm.saturating_add(premium_ppm).max(1)).unwrap_or(0)
    }

    /// Advance one month.
    pub fn step(&mut self) -> Result<&Observation, &'static str> {
        let month = self.month();
        let mut obs = vec![RegionObservation::default(); self.regions.len()];
        self.update_expectations();
        self.leave_and_switch(month.tick, &mut obs)?;
        self.reprice_buyers(&month)?;
        self.list_resales(&month, &mut obs)?;
        self.list_new_builds(&month, &mut obs)?;
        self.add_new_buyers(&month, &mut obs)?;
        self.clear_markets(&month, &mut obs)?;
        self.pay_loans();
        self.update_indices(month.tick, &mut obs);
        self.tick += 1;
        self.observations.push(Observation {
            tick: month.tick,
            annual_rate_bps: month.annual_rate_bps,
            regions: obs,
        });
        Ok(self.observations.last().unwrap())
    }

    /// Read this month's values from the scenario.
    fn month(&self) -> Month {
        let tick = self.tick;
        let annual_rate_bps =
            self.scenario
                .value_or(ANNUAL_RATE, tick, self.config.base_annual_rate_bps);
        Month {
            tick,
            annual_rate_bps,
            rate_ppm: monthly_ppm(annual_rate_bps),
            demand_bps: self.scenario.value_or(DEMAND, tick, UNCHANGED),
            income_bps: self.scenario.value_or(INCOME, tick, UNCHANGED),
        }
    }

    /// Set expectations from the recent index trend.
    fn update_expectations(&mut self) {
        for region in &mut self.regions {
            let len = region.history.len() as u64;
            let past = region.history
                [len.saturating_sub(self.config.expectation_lookback.saturating_add(1)) as usize];
            let growth =
                (i128::from(region.index) - i128::from(past)) * 10_000 / i128::from(past.max(1));
            let weighted = growth * i128::from(self.config.expectation_weight_bps) / 10_000;
            let cap = i128::from(self.config.expectation_cap_bps);
            region.expectation_bps = weighted.clamp(-cap, cap) as i64;
        }
    }

    /// Remove buyers who ran out of patience and move households who switch
    /// their search to the cheapest region.
    fn leave_and_switch(
        &mut self,
        tick: u64,
        obs: &mut [RegionObservation],
    ) -> Result<(), &'static str> {
        let n = self.regions.len();
        let cheapest = (0..n).min_by_key(|&r| (self.regions[r].index, r)).unwrap();
        for r in 0..n {
            let waiting: Vec<u32> = self.regions[r].market.buyers().map(|b| b.id).collect();
            for id in waiting {
                let s = self.searchers[id as usize];
                if !matches!(s.kind, Kind::Household { .. }) {
                    if s.arrived_at.saturating_add(self.config.patience) <= tick {
                        self.regions[r].market.remove_buyer(id);
                    }
                    continue;
                }
                if s.arrived_at.saturating_add(self.config.patience) <= tick {
                    self.regions[r].market.remove_buyer(id);
                    obs[r].departures += 1;
                } else if !s.switched
                    && s.arrived_at.saturating_add(self.config.switch_after) <= tick
                    && cheapest != r
                    && self.regions[cheapest].index < self.regions[r].index
                {
                    let buyer = self.regions[r].market.remove_buyer(id).unwrap();
                    self.regions[cheapest]
                        .market
                        .add_buyer(id, buyer.reservation)?;
                    self.searchers[id as usize].region = cheapest;
                    self.searchers[id as usize].switched = true;
                    obs[r].shifted_out += 1;
                    obs[cheapest].shifted_in += 1;
                }
            }
        }
        Ok(())
    }

    /// Reset every waiting buyer's reservation to this month's conditions.
    fn reprice_buyers(&mut self, month: &Month) -> Result<(), &'static str> {
        for r in 0..self.regions.len() {
            let prices: Vec<Price> = self.regions[r]
                .market
                .buyers()
                .map(|b| {
                    let kind = self.searchers[b.id as usize].kind;
                    self.reservation(kind, r, month.rate_ppm, month.income_bps)
                })
                .collect();
            let mut prices = prices.into_iter();
            self.regions[r].market.update_buyers(|_| {
                let p = prices.next().unwrap();
                (p, p)
            })?;
        }
        Ok(())
    }

    /// List the units of owners who move and of investors who exit.
    fn list_resales(
        &mut self,
        month: &Month,
        obs: &mut [RegionObservation],
    ) -> Result<(), &'static str> {
        let owner_ids: Vec<u32> = self.owners.keys().copied().collect();
        for id in owner_ids {
            let owner = self.owners[&id];
            let r = owner.region;
            let exits = owner.investor.is_some_and(|premium| {
                self.investor_value(r, premium, month.rate_ppm)
                    < scale(
                        self.regions[r].index,
                        UNCHANGED - u64::from(self.config.investor_exit_margin_bps),
                    )
            });
            let moves =
                sample(self.seed, month.tick, id, S_RESALE, 10_000) < self.config.resale_hazard_bps;
            if !(exits || moves) {
                continue;
            }
            self.owners.remove(&id);
            let value = self.value(r, owner.quality);
            let debt = owner.loan.map_or(0, |l| l.balance);
            let ask = scale(value, UNCHANGED + u64::from(self.config.list_markup_bps)).max(debt);
            let reservation = scale(
                value,
                UNCHANGED - u64::from(self.config.seller_discount_bps),
            )
            .max(debt)
            .min(ask);
            let listing = self.regions[r].market.list_with_reference(
                id,
                ask,
                reservation,
                owner.purchase_price,
            )?;
            self.regions[r].listings.insert(
                listing,
                Sale {
                    owner: Some((id, owner)),
                    quality: owner.quality,
                },
            );
            obs[r].resale_listings += 1;
            obs[r].investor_exits += u32::from(exits);
        }
        Ok(())
    }

    /// List developers' new units, more of them the higher prices stand above cost.
    fn list_new_builds(
        &mut self,
        month: &Month,
        obs: &mut [RegionObservation],
    ) -> Result<(), &'static str> {
        for (r, o) in obs.iter_mut().enumerate() {
            let rc = &self.config.regions[r];
            let cost = scale(rc.typical_value, u64::from(rc.construction_cost_bps));
            let margin = (u128::from(self.regions[r].index) * 10_000 / u128::from(cost.max(1)))
                .saturating_sub(9_000);
            let builds = (u128::from(rc.new_builds_per_tick) * margin.min(1_000) / 1_000) as u32;
            for b in 0..builds {
                let key = (r as u32) << 16 | b;
                let quality =
                    rc.quality_bps
                        .at(draw(self.seed, month.tick, key, S_QUALITY)) as u32;
                let value = self.value(r, quality);
                let unit_cost = (u128::from(cost) * u128::from(quality) / QUALITY_SCALE) as Price;
                let ask =
                    scale(value, UNCHANGED + u64::from(self.config.list_markup_bps)).max(unit_cost);
                let listing = self.regions[r].market.list_with_reference(
                    DEVELOPER,
                    ask,
                    unit_cost.min(ask),
                    unit_cost,
                )?;
                self.regions[r].listings.insert(
                    listing,
                    Sale {
                        owner: None,
                        quality,
                    },
                );
            }
            o.new_builds = builds;
        }
        Ok(())
    }

    /// Add this month's arriving households and investors.
    fn add_new_buyers(
        &mut self,
        month: &Month,
        obs: &mut [RegionObservation],
    ) -> Result<(), &'static str> {
        let (seed, tick) = (self.seed, month.tick);
        for r in 0..obs.len() {
            let rc = &self.config.regions[r];
            let households = stochastic_count(
                rc.households_per_tick,
                month.demand_bps,
                seed,
                tick,
                2 * r as u32,
            );
            let investors = stochastic_count(
                rc.investors_per_tick,
                month.demand_bps,
                seed,
                tick,
                2 * r as u32 + 1,
            );
            for i in 0..households + investors {
                let id = u32::try_from(self.searchers.len()).map_err(|_| "too many buyers")?;
                let kind = if i < households {
                    let u = draw(seed, 0, id, S_HOUSEHOLD);
                    Kind::Household {
                        income: self.config.income.at(u),
                        savings: self.config.savings.at(u),
                    }
                } else {
                    Kind::Investor {
                        premium_ppm: self
                            .config
                            .investor_premium_ppm
                            .at(draw(seed, 0, id, S_INVESTOR))
                            as u32,
                    }
                };
                self.searchers.push(Searcher {
                    kind,
                    region: r,
                    arrived_at: tick,
                    switched: false,
                });
                let reservation = self.reservation(kind, r, month.rate_ppm, month.income_bps);
                self.regions[r].market.add_buyer(id, reservation)?;
            }
        }
        Ok(())
    }

    /// Match buyers with listings in every region and settle the results.
    fn clear_markets(
        &mut self,
        month: &Month,
        obs: &mut [RegionObservation],
    ) -> Result<(), &'static str> {
        for (r, o) in obs.iter_mut().enumerate() {
            self.regions[r].market.step()?;
            let region = &mut self.regions[r];
            let trades = region.market.trades()[region.trades_seen..].to_vec();
            region.trades_seen += trades.len();
            let adjusted = self.settle_trades(r, &trades, month, o)?;
            self.settle_withdrawals(r, o);
            let region = &mut self.regions[r];
            region.window.push((month.tick, adjusted));
            summarize_trades(&trades, o);
            o.active_listings = region.market.listings().len() as u32;
            o.waiting_buyers = region.market.buyers().len() as u32;
            o.expectation_bps = region.expectation_bps;
        }
        Ok(())
    }

    /// Transfer sold units to their buyers. Returns the quality-adjusted prices.
    fn settle_trades(
        &mut self,
        r: usize,
        trades: &[Trade],
        month: &Month,
        o: &mut RegionObservation,
    ) -> Result<Vec<Price>, &'static str> {
        let credit = self.credit(month.rate_ppm);
        let mut adjusted = Vec::new();
        for t in trades {
            let sale = self.regions[r]
                .listings
                .remove(&t.listing)
                .expect("every listing is tracked");
            adjusted.push(
                (u128::from(t.price) * QUALITY_SCALE / u128::from(sale.quality.max(1))) as Price,
            );
            let searcher = self.searchers[t.buyer as usize];
            let (loan, investor) = match searcher.kind {
                Kind::Household { income, savings } => {
                    let income = scale(income, month.income_bps);
                    // Credit approval at today's rate; the buyer's
                    // reservation never exceeds the limit, so it passes.
                    let loan = credit
                        .finance(t.price, savings, income)?
                        .filter(|l| l.balance > 0);
                    o.household_purchases += 1;
                    (loan, None)
                }
                Kind::Investor { premium_ppm } => {
                    o.investor_purchases += 1;
                    (None, Some(premium_ppm))
                }
            };
            let id = self.next_owner;
            self.next_owner += 1;
            self.owners.insert(
                id,
                Owner {
                    region: r,
                    quality: sale.quality,
                    purchase_price: t.price,
                    loan,
                    investor,
                },
            );
        }
        Ok(adjusted)
    }

    /// Return expired listings to their owners.
    fn settle_withdrawals(&mut self, r: usize, o: &mut RegionObservation) {
        let region = &mut self.regions[r];
        let withdrawals = &region.market.withdrawals()[region.withdrawals_seen..];
        region.withdrawals_seen += withdrawals.len();
        for w in withdrawals {
            let sale = region
                .listings
                .remove(&w.listing.id)
                .expect("every listing is tracked");
            o.expirations += 1;
            // Unsold owners stay put; unsold new builds are held back.
            match sale.owner {
                Some((id, owner)) => {
                    self.owners.insert(id, owner);
                }
                None => o.held_back_builds += 1,
            }
        }
    }

    fn pay_loans(&mut self) {
        for owner in self.owners.values_mut() {
            if let Some(loan) = &mut owner.loan {
                loan.pay();
            }
        }
    }

    /// Set each region's index to the median price of its recent window.
    fn update_indices(&mut self, tick: u64, obs: &mut [RegionObservation]) {
        for (region, o) in self.regions.iter_mut().zip(obs) {
            let start = tick.saturating_sub(self.config.index_window - 1);
            region.window.retain(|(t, _)| *t >= start);
            let mut prices: Vec<Price> = region
                .window
                .iter()
                .flat_map(|(_, p)| p.iter().copied())
                .collect();
            if !prices.is_empty() {
                prices.sort_unstable();
                region.index = prices[prices.len() / 2];
            }
            region.history.push(region.index);
            o.index = region.index;
        }
    }

    /// Advance `months` months.
    pub fn run(&mut self, months: u64) -> Result<(), &'static str> {
        for _ in 0..months {
            self.step()?;
        }
        Ok(())
    }
}
