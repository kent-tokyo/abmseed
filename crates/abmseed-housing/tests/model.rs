//! Reproducibility, accounting, and direction-of-effect tests for the
//! sample housing market.
//!
//! Random-configuration cases are reproduced with `ABMSEED_PROPERTY_SEED`
//! and `ABMSEED_PROPERTY_CASE`; `ABMSEED_PROPERTY_CASES` sets the number of
//! cases (default 10000, of which this file runs one in 100).
use abmseed_core::sample;
use abmseed_housing::{ANNUAL_RATE, DEMAND, HousingConfig, HousingMarket, INCOME};
use abmseed_market::population::IntDistribution;
use abmseed_market::scenario::{Path, Scenario};

fn env(name: &str) -> Option<u64> {
    std::env::var(name).ok().map(|v| v.parse().expect(name))
}

fn small_config(next: &mut dyn FnMut(u32) -> u32) -> HousingConfig {
    let mut config = HousingConfig::default();
    config.regions.truncate(1 + next(3) as usize);
    for region in &mut config.regions {
        region.initial_owners = next(400);
        region.initial_investor_share_bps = next(10_001);
        region.households_per_tick = next(30);
        region.investors_per_tick = next(8);
        region.new_builds_per_tick = next(10);
        region.construction_cost_bps = 1 + next(12_000);
    }
    config.market.search_breadth = 1 + next(8);
    config.market.markdown_bps = next(500);
    config.market.max_listing_age = (next(3) > 0).then(|| 1 + u64::from(next(12)));
    config.resale_hazard_bps = next(500);
    config.seller_discount_bps = next(3_000);
    config.list_markup_bps = next(2_000);
    config.expectation_weight_bps = next(20_000);
    config.expectation_cap_bps = next(3_000);
    config.patience = 1 + u64::from(next(12));
    config.switch_after = u64::from(next(12));
    config.index_window = 1 + u64::from(next(6));
    config
}

fn scenario(next: &mut dyn FnMut(u32) -> u32) -> Scenario {
    Scenario::new("random")
        .with(
            ANNUAL_RATE,
            Path::constant(u64::from(next(400))).step(u64::from(next(30)), u64::from(next(800))),
        )
        .with(
            DEMAND,
            Path::constant(10_000).ramp(
                u64::from(next(30)),
                u64::from(next(6)),
                u64::from(next(20_000)),
            ),
        )
        .with(
            INCOME,
            Path::constant(10_000).step(u64::from(next(30)), u64::from(5_000 + next(10_000))),
        )
}

#[test]
fn random_configurations_keep_their_accounts() {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_4855);
    let cases: Vec<u64> = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000) / 100).collect(),
    };
    for case in cases {
        let result = std::panic::catch_unwind(|| {
            let mut stream = 0;
            let mut next = |bound: u32| {
                stream += 1;
                sample(seed, case, 0, stream, bound)
            };
            let config = small_config(&mut next);
            let scenario = scenario(&mut next);
            let cap = i64::from(config.expectation_cap_bps);
            let mut model = HousingMarket::new(config.clone(), scenario, case).unwrap();
            let mut units: Vec<i64> = config
                .regions
                .iter()
                .map(|r| i64::from(r.initial_owners))
                .collect();
            for _ in 0..36 {
                // Every household purchase must be financeable; step errors
                // otherwise.
                let obs = model.step().unwrap().clone();
                for (r, o) in obs.regions.iter().enumerate() {
                    units[r] += i64::from(o.new_builds) - i64::from(o.held_back_builds);
                    // Every unit is held by an owner or listed for sale.
                    let market = model.market(r).unwrap();
                    assert_eq!(
                        units[r],
                        (model.owners_in(r) + market.listings().len()) as i64
                    );
                    assert_eq!(o.active_listings as usize, market.listings().len());
                    assert_eq!(o.sales, o.household_purchases + o.investor_purchases);
                    assert!(o.expectation_bps.abs() <= cap);
                    assert!(o.held_back_builds <= o.expirations);
                    for t in market.trades().iter().filter(|t| t.tick == obs.tick) {
                        assert!(t.seller_reservation <= t.price && t.price <= t.buyer_reservation);
                    }
                }
                let shifted_in: u32 = obs.regions.iter().map(|o| o.shifted_in).sum();
                let shifted_out: u32 = obs.regions.iter().map(|o| o.shifted_out).sum();
                assert_eq!(shifted_in, shifted_out);
            }
        });
        if let Err(panic) = result {
            eprintln!("reproduce: ABMSEED_PROPERTY_SEED={seed} ABMSEED_PROPERTY_CASE={case}");
            std::panic::resume_unwind(panic);
        }
    }
}

fn run(scenario: Scenario, seed: u64, months: u64) -> HousingMarket {
    let mut model = HousingMarket::new(HousingConfig::default(), scenario, seed).unwrap();
    model.run(months).unwrap();
    model
}

#[test]
fn runs_are_reproducible_from_the_seed() {
    let s = Scenario::new("a").with(ANNUAL_RATE, Path::constant(150).step(6, 250));
    let a = run(s.clone(), 3, 18);
    let b = run(s.clone(), 3, 18);
    assert_eq!(a.observations(), b.observations());
    let c = run(s, 4, 18);
    assert_ne!(a.observations(), c.observations());
}

#[test]
fn config_round_trips_and_rejects_invalid_values() {
    let config = HousingConfig::default();
    let json = serde_json::to_string(&config).unwrap();
    assert_eq!(
        serde_json::from_str::<HousingConfig>(&json).unwrap(),
        config
    );
    let mut bad = config.clone();
    bad.regions.clear();
    assert!(bad.validate().is_err());
    let mut bad = config.clone();
    bad.income = IntDistribution::Quantiles { values: vec![2, 1] };
    assert!(bad.validate().is_err());
    let mut bad = config;
    bad.seller_discount_bps = 10_001;
    assert!(bad.validate().is_err());
}

#[test]
fn higher_rates_lower_prices_and_push_out_investors() {
    // Paired seeds; the effect is summed so a single seed cannot flip it.
    let flat = Scenario::new("flat").with(ANNUAL_RATE, Path::constant(150));
    let shock = Scenario::new("shock").with(ANNUAL_RATE, Path::constant(150).step(12, 350));
    let (mut index, mut exits, mut shifted) = (0i128, 0i64, 0i64);
    for seed in 0..6 {
        let a = run(flat.clone(), seed, 48);
        let b = run(shock.clone(), seed, 48);
        let (la, lb) = (
            &a.observations()[47].regions[0],
            &b.observations()[47].regions[0],
        );
        index += i128::from(lb.index) - i128::from(la.index);
        let sum = |m: &HousingMarket,
                   f: fn(&abmseed_housing::RegionObservation) -> u32,
                   r: usize|
         -> i64 {
            m.observations()
                .iter()
                .map(|o| i64::from(f(&o.regions[r])))
                .sum()
        };
        exits += sum(&b, |o| o.investor_exits, 0) - sum(&a, |o| o.investor_exits, 0);
        shifted += sum(&b, |o| o.shifted_in, 2) - sum(&a, |o| o.shifted_in, 2);
    }
    assert!(index < 0, "centre index should fall: {index}");
    assert!(exits > 0, "investors should exit: {exits}");
    assert!(shifted > 0, "demand should shift to the suburb: {shifted}");
}

#[test]
fn falling_demand_lengthens_time_on_market() {
    let flat = Scenario::new("flat");
    let weak = Scenario::new("weak").with(DEMAND, Path::constant(10_000).step(12, 5_000));
    let (mut active, mut sales) = (0i64, 0i64);
    for seed in 0..4 {
        let a = run(flat.clone(), seed, 36);
        let b = run(weak.clone(), seed, 36);
        for r in 0..3 {
            active += i64::from(b.observations()[35].regions[r].active_listings)
                - i64::from(a.observations()[35].regions[r].active_listings);
            for t in 12..36 {
                sales += i64::from(b.observations()[t].regions[r].sales)
                    - i64::from(a.observations()[t].regions[r].sales);
            }
        }
    }
    assert!(active > 0 && sales < 0, "inventory {active}, sales {sales}");
}
