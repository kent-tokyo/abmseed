//! Sample housing-market model built on `abmseed-market`.
//!
//! This crate is an application of the domain-neutral engine, not part of
//! it: everything housing-specific (regions, mortgages, owner resales,
//! developers, investor yields, price expectations) lives here. It is a
//! teaching and experimentation model with illustrative defaults, not a
//! calibrated forecast of any real market.
//!
//! One tick is one month. Each region has its own [`SearchMarket`]. Per
//! tick the model, in order:
//!
//! 1. reads the scenario (annual mortgage/funding rate, demand and income
//!    multipliers);
//! 2. updates each region's price expectation from its recent index trend;
//! 3. lets households who have searched too long leave, and moves those who
//!    have searched for a while to the cheapest other region (demand shift);
//! 4. recomputes every waiting buyer's reservation price from the current
//!    rate, income, and expectation;
//! 5. lists resales (random moves of owner-occupiers, and investors whose
//!    yield no longer covers funding cost plus premium) and new builds
//!    (developers build less when prices fall toward construction cost);
//! 6. adds new households and investors;
//! 7. clears every regional market, settles trades into new owners with
//!    mortgages, returns expired listings to their owners, pays down loans,
//!    and updates the quality-adjusted price index.
//!
//! All money is integer, all randomness comes from `abmseed_core::draw`, so
//! a run is reproducible from its configuration, scenario, and seed.
#![forbid(unsafe_code)]

use std::collections::BTreeMap;

pub mod calibration;

use abmseed_core::{draw, sample};
use abmseed_market::finance::{CreditPolicy, Loan, capitalized_value};
use abmseed_market::population::IntDistribution;
use abmseed_market::scenario::Scenario;
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};
use serde::{Deserialize, Serialize};

/// Scenario key: annual mortgage and investor funding rate, basis points.
pub const ANNUAL_RATE: &str = "annual_rate_bps";
/// Scenario key: household and investor arrivals, basis points of the
/// configured rate (10000 = unchanged).
pub const DEMAND: &str = "demand_bps";
/// Scenario key: household income, basis points of the drawn income.
pub const INCOME: &str = "income_bps";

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

/// One region, such as a city centre or a suburb.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RegionConfig {
    pub name: String,
    /// Value of a typical unit at the start.
    pub typical_value: Price,
    /// Unit quality relative to the typical unit, basis points.
    pub quality_bps: IntDistribution,
    /// Monthly net rent as parts per million of value.
    pub rent_yield_ppm: u32,
    pub initial_owners: u32,
    /// Share of initial owners who are investors, basis points.
    pub initial_investor_share_bps: u32,
    pub households_per_tick: u32,
    pub investors_per_tick: u32,
    pub new_builds_per_tick: u32,
    /// Developer cost per typical unit as a share of `typical_value`, bps.
    /// Building stops when the index falls to 90% of cost.
    pub construction_cost_bps: u32,
}

/// Model parameters. [`Default`] gives a three-region illustration.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct HousingConfig {
    pub regions: Vec<RegionConfig>,
    pub market: MarketConfig,
    /// Monthly household income and savings, drawn with one shared draw so
    /// richer households also hold more savings.
    pub income: IntDistribution,
    pub savings: IntDistribution,
    /// Investor risk premium over the funding rate, ppm per month.
    pub investor_premium_ppm: IntDistribution,
    pub base_annual_rate_bps: u64,
    pub mortgage_months: u32,
    pub max_payment_share_bps: u32,
    pub max_loan_to_value_bps: u32,
    /// Asking price above the estimated value, basis points.
    pub list_markup_bps: u32,
    /// Seller reservation below the estimated value, basis points; never
    /// below the outstanding mortgage.
    pub seller_discount_bps: u32,
    /// Monthly probability that an owner-occupier moves, basis points.
    pub resale_hazard_bps: u32,
    /// Investors sell when their capitalized value falls this far below the
    /// index, basis points.
    pub investor_exit_margin_bps: u32,
    /// Months of index history behind the price expectation.
    pub expectation_lookback: u64,
    /// Weight of the recent trend in the expectation, basis points.
    pub expectation_weight_bps: u32,
    /// Largest expected move either way, basis points.
    pub expectation_cap_bps: u32,
    /// Months a household searches before leaving the market.
    pub patience: u64,
    /// Months after which an unsuccessful household looks in the cheapest
    /// other region.
    pub switch_after: u64,
    /// Months of trades behind the price index.
    pub index_window: u64,
}

impl Default for HousingConfig {
    fn default() -> Self {
        let region =
            |name: &str, value: Price, households, investors, builds, owners, yield_ppm| {
                RegionConfig {
                    name: name.into(),
                    typical_value: value,
                    quality_bps: IntDistribution::Quantiles {
                        values: vec![6_000, 8_500, 10_000, 11_500, 16_000],
                    },
                    rent_yield_ppm: yield_ppm,
                    initial_owners: owners,
                    initial_investor_share_bps: 2_000,
                    households_per_tick: households,
                    investors_per_tick: investors,
                    new_builds_per_tick: builds,
                    construction_cost_bps: 8_500,
                }
            };
        Self {
            regions: vec![
                region("center", 900_000, 22, 6, 6, 2_000, 3_300),
                region("inner", 600_000, 30, 4, 8, 3_000, 3_800),
                region("suburb", 380_000, 22, 2, 10, 3_000, 4_300),
            ],
            market: MarketConfig {
                search_breadth: 6,
                markdown_bps: 150,
                markdown_interval: 1,
                max_listing_age: Some(12),
                price_rule: PriceRule::Bargaining {
                    buyer_power_bps: 3_000,
                },
                markdown_below_reference_bps: Some(40),
                buyer_raise_bps: 0,
            },
            income: IntDistribution::Quantiles {
                values: vec![2_500, 4_500, 6_000, 7_500, 10_000, 20_000],
            },
            savings: IntDistribution::Quantiles {
                values: vec![0, 20_000, 60_000, 120_000, 250_000, 900_000],
            },
            investor_premium_ppm: IntDistribution::Uniform {
                min: 1_000,
                max: 2_500,
            },
            base_annual_rate_bps: 150,
            mortgage_months: 420,
            max_payment_share_bps: 2_500,
            max_loan_to_value_bps: 9_000,
            list_markup_bps: 500,
            seller_discount_bps: 700,
            resale_hazard_bps: 80,
            investor_exit_margin_bps: 1_000,
            expectation_lookback: 6,
            expectation_weight_bps: 5_000,
            expectation_cap_bps: 1_000,
            patience: 9,
            switch_after: 4,
            index_window: 3,
        }
    }
}

impl HousingConfig {
    pub fn validate(&self) -> Result<(), &'static str> {
        if self.regions.is_empty() {
            return Err("at least one region is required");
        }
        self.market.validate()?;
        for d in [&self.income, &self.savings, &self.investor_premium_ppm] {
            d.validate()?;
        }
        for r in &self.regions {
            r.quality_bps.validate()?;
            if r.typical_value == 0 || r.construction_cost_bps == 0 || r.rent_yield_ppm == 0 {
                return Err("regions need a positive value, cost, and rent yield");
            }
        }
        if self.mortgage_months == 0 || self.expectation_lookback == 0 || self.index_window == 0 {
            return Err("mortgage term, expectation lookback, and index window must be positive");
        }
        let shares = [
            self.max_payment_share_bps,
            self.max_loan_to_value_bps,
            self.seller_discount_bps,
            self.resale_hazard_bps,
            self.investor_exit_margin_bps,
            self.expectation_cap_bps,
        ];
        if shares.iter().any(|&s| s > 10_000) {
            return Err("shares must not exceed 10000 basis points");
        }
        Ok(())
    }
}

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

/// What happened in one region during one month.
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct RegionObservation {
    /// Quality-adjusted price index of a typical unit.
    pub index: Price,
    pub sales: u32,
    pub mean_price: Option<f64>,
    pub mean_time_on_market: Option<f64>,
    /// Mean sale price / first asking price.
    pub mean_sale_to_list: Option<f64>,
    /// Share of sales whose ask had been cut.
    pub marked_down_share: Option<f64>,
    pub resale_listings: u32,
    pub new_builds: u32,
    pub expirations: u32,
    /// Expired new builds that developers take off the market.
    pub held_back_builds: u32,
    pub active_listings: u32,
    pub waiting_buyers: u32,
    pub household_purchases: u32,
    pub investor_purchases: u32,
    /// Listings by investors whose yield no longer covers funding cost plus
    /// premium. An investor whose listing expires may list again.
    pub investor_exits: u32,
    /// Households who moved their search into / out of this region.
    pub shifted_in: u32,
    pub shifted_out: u32,
    /// Households who gave up searching.
    pub departures: u32,
    /// Expected price move applied to reservations, basis points.
    pub expectation_bps: i64,
}

/// One month of the whole model.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Observation {
    pub tick: u64,
    pub annual_rate_bps: u64,
    pub regions: Vec<RegionObservation>,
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

fn scale(value: Price, bps: u64) -> Price {
    (u128::from(value) * u128::from(bps) / u128::from(UNCHANGED)) as Price
}

fn with_expectation(value: Price, expectation_bps: i64) -> Price {
    scale(value, (UNCHANGED as i64 + expectation_bps).max(0) as u64)
}

fn monthly_ppm(annual_bps: u64) -> u32 {
    u32::try_from(annual_bps * 100 / 12)
        .unwrap_or(u32::MAX)
        .min(1_000_000)
}

/// Integer part of `count * bps / 10000`, plus one with the probability of
/// the fractional part.
fn stochastic_count(count: u32, bps: u64, seed: u64, tick: u64, id: u32) -> u32 {
    let scaled = u64::from(count) * bps;
    let whole = scaled / UNCHANGED;
    let fraction = scaled % UNCHANGED;
    let extra = u64::from(sample(seed, tick, id, S_ROUND, 10_000)) < fraction;
    (whole + u64::from(extra)) as u32
}

impl HousingMarket {
    pub fn new(config: HousingConfig, scenario: Scenario, seed: u64) -> Result<Self, &'static str> {
        config.validate()?;
        scenario.validate()?;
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
            Kind::Investor { premium_ppm } => {
                let r = &self.config.regions[region];
                let rent = u128::from(self.regions[region].index) * u128::from(r.rent_yield_ppm)
                    / 1_000_000;
                let value =
                    capitalized_value(rent as Price, rate_ppm.saturating_add(premium_ppm).max(1))
                        .unwrap_or(0);
                with_expectation(value, expectation)
            }
        }
    }

    /// Advance one month.
    pub fn step(&mut self) -> Result<&Observation, &'static str> {
        let tick = self.tick;
        let seed = self.seed;
        let annual = self
            .scenario
            .value_or(ANNUAL_RATE, tick, self.config.base_annual_rate_bps);
        let rate = monthly_ppm(annual);
        let demand = self.scenario.value_or(DEMAND, tick, UNCHANGED);
        let income_bps = self.scenario.value_or(INCOME, tick, UNCHANGED);
        let n = self.regions.len();
        let mut obs = vec![RegionObservation::default(); n];

        // 2. Expectations from the recent index trend.
        for region in &mut self.regions {
            let len = region.history.len() as u64;
            let past =
                region.history[len.saturating_sub(1 + self.config.expectation_lookback) as usize];
            let growth =
                (i128::from(region.index) - i128::from(past)) * 10_000 / i128::from(past.max(1));
            let weighted = growth * i128::from(self.config.expectation_weight_bps) / 10_000;
            let cap = i128::from(self.config.expectation_cap_bps);
            region.expectation_bps = weighted.clamp(-cap, cap) as i64;
        }

        // 3. Departures and demand shifts.
        let cheapest = (0..n).min_by_key(|&r| (self.regions[r].index, r)).unwrap();
        for r in 0..n {
            let waiting: Vec<u32> = self.regions[r].market.buyers().map(|b| b.id).collect();
            for id in waiting {
                let s = self.searchers[id as usize];
                if !matches!(s.kind, Kind::Household { .. }) {
                    if s.arrived_at + self.config.patience <= tick {
                        self.regions[r].market.remove_buyer(id);
                    }
                    continue;
                }
                if s.arrived_at + self.config.patience <= tick {
                    self.regions[r].market.remove_buyer(id);
                    obs[r].departures += 1;
                } else if !s.switched
                    && s.arrived_at + self.config.switch_after <= tick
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

        // 4. Reprice waiting buyers.
        for r in 0..n {
            let prices: Vec<Price> = self.regions[r]
                .market
                .buyers()
                .map(|b| self.reservation(self.searchers[b.id as usize].kind, r, rate, income_bps))
                .collect();
            let mut prices = prices.into_iter();
            self.regions[r].market.update_buyers(|_| {
                let p = prices.next().unwrap();
                (p, p)
            })?;
        }

        // 5. Supply: resales, investor exits, and new builds.
        let owner_ids: Vec<u32> = self.owners.keys().copied().collect();
        for id in owner_ids {
            let owner = self.owners[&id];
            let r = owner.region;
            let exits = owner.investor.is_some_and(|premium| {
                let rc = &self.config.regions[r];
                let rent =
                    u128::from(self.regions[r].index) * u128::from(rc.rent_yield_ppm) / 1_000_000;
                let value = capitalized_value(rent as Price, rate.saturating_add(premium).max(1))
                    .unwrap_or(0);
                value
                    < scale(
                        self.regions[r].index,
                        UNCHANGED - u64::from(self.config.investor_exit_margin_bps),
                    )
            });
            let moves = sample(seed, tick, id, S_RESALE, 10_000) < self.config.resale_hazard_bps;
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
        for (r, o) in obs.iter_mut().enumerate() {
            let rc = &self.config.regions[r];
            let cost = scale(rc.typical_value, u64::from(rc.construction_cost_bps));
            let margin = (u128::from(self.regions[r].index) * 10_000 / u128::from(cost.max(1)))
                .saturating_sub(9_000);
            let builds = (u128::from(rc.new_builds_per_tick) * margin.min(1_000) / 1_000) as u32;
            for b in 0..builds {
                let key = (r as u32) << 16 | b;
                let quality = rc.quality_bps.at(draw(seed, tick, key, S_QUALITY)) as u32;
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

        // 6. New buyers.
        for r in 0..n {
            let rc = self.config.regions[r].clone();
            let households =
                stochastic_count(rc.households_per_tick, demand, seed, tick, 2 * r as u32);
            let investors =
                stochastic_count(rc.investors_per_tick, demand, seed, tick, 2 * r as u32 + 1);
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
                let reservation = self.reservation(kind, r, rate, income_bps);
                self.regions[r].market.add_buyer(id, reservation)?;
            }
        }

        // 7. Clear markets and settle.
        let credit = self.credit(rate);
        for (r, o) in obs.iter_mut().enumerate() {
            self.regions[r].market.step()?;
            let region = &mut self.regions[r];
            let trades = region.market.trades()[region.trades_seen..].to_vec();
            region.trades_seen += trades.len();
            let mut adjusted = Vec::new();
            for t in &trades {
                let sale = region
                    .listings
                    .remove(&t.listing)
                    .expect("every listing is tracked");
                adjusted.push(
                    (u128::from(t.price) * QUALITY_SCALE / u128::from(sale.quality.max(1)))
                        as Price,
                );
                let searcher = self.searchers[t.buyer as usize];
                let (loan, investor) = match searcher.kind {
                    Kind::Household { income, savings } => {
                        let income = scale(income, income_bps);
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
            let withdrawals = region.market.withdrawals()[region.withdrawals_seen..].to_vec();
            region.withdrawals_seen += withdrawals.len();
            for w in &withdrawals {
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
            region.window.push((tick, adjusted));
            o.sales = trades.len() as u32;
            let k = trades.len() as f64;
            if !trades.is_empty() {
                o.mean_price = Some(trades.iter().map(|t| t.price as f64).sum::<f64>() / k);
                o.mean_time_on_market =
                    Some(trades.iter().map(|t| t.time_on_market as f64).sum::<f64>() / k);
                o.mean_sale_to_list = Some(
                    trades
                        .iter()
                        .map(|t| t.price as f64 / t.initial_ask.max(1) as f64)
                        .sum::<f64>()
                        / k,
                );
                o.marked_down_share =
                    Some(trades.iter().filter(|t| t.ask < t.initial_ask).count() as f64 / k);
            }
            o.active_listings = region.market.listings().len() as u32;
            o.waiting_buyers = region.market.buyers().len() as u32;
            o.expectation_bps = region.expectation_bps;
        }
        for owner in self.owners.values_mut() {
            if let Some(loan) = &mut owner.loan {
                loan.pay();
            }
        }
        for (r, o) in obs.iter_mut().enumerate() {
            let region = &mut self.regions[r];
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
        self.tick += 1;
        self.observations.push(Observation {
            tick,
            annual_rate_bps: annual,
            regions: obs,
        });
        Ok(self.observations.last().unwrap())
    }

    /// Advance `months` months.
    pub fn run(&mut self, months: u64) -> Result<(), &'static str> {
        for _ in 0..months {
            self.step()?;
        }
        Ok(())
    }
}
