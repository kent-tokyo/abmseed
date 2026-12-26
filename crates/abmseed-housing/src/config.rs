//! Model parameters.
use abmseed_market::population::IntDistribution;
use abmseed_market::{MarketConfig, Price, PriceRule};
use serde::{Deserialize, Serialize};

/// Size limits, so that a configuration from untrusted input cannot exhaust
/// memory.
const MAX_REGIONS: usize = 1_000;
const MAX_INITIAL_OWNERS: u64 = 10_000_000;
/// Most households or investors arriving in one region in one month.
pub(crate) const MAX_ARRIVALS: u32 = 1_000_000;
/// Listings of new builds are keyed by a 16-bit index.
const MAX_BUILDS: u32 = u16::MAX as u32;
const MAX_ANNUAL_RATE_BPS: u64 = 100_000;

/// One region, such as a city centre or a suburb.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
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
#[serde(deny_unknown_fields)]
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
        if self.regions.len() > MAX_REGIONS
            || self
                .regions
                .iter()
                .map(|r| u64::from(r.initial_owners))
                .sum::<u64>()
                > MAX_INITIAL_OWNERS
            || self.regions.iter().any(|r| {
                r.households_per_tick > MAX_ARRIVALS
                    || r.investors_per_tick > MAX_ARRIVALS
                    || r.new_builds_per_tick > MAX_BUILDS
            })
        {
            return Err("too many regions, owners, arrivals, or new builds");
        }
        if self.base_annual_rate_bps > MAX_ANNUAL_RATE_BPS {
            return Err("annual rate must not exceed 100000 basis points");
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
