//! Compares the implementation with vectors computed by the Lean definitions
//! that `formal/` proves theorems about (`formal/Vectors.lean`).
use abmseed_market::finance::{CreditPolicy, Loan};
use abmseed_market::{MarketConfig, Price, PriceRule, SearchMarket};

/// The ask after the first tick of a market with one listing and no buyers.
fn markdown(
    bps: u32,
    below: Option<u32>,
    ask: Price,
    reservation: Price,
    reference: Price,
) -> Price {
    let config = MarketConfig {
        markdown_bps: bps,
        markdown_below_reference_bps: below,
        markdown_interval: 1,
        max_listing_age: None,
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, 0).unwrap();
    market
        .list_with_reference(1, ask, reservation, reference)
        .unwrap();
    market.step().unwrap();
    market.listings()[0].ask
}

/// A buyer's reservation after one unmatched tick.
fn raise(bps: u32, reservation: Price, limit: Price) -> Price {
    let config = MarketConfig {
        buyer_raise_bps: bps,
        ..Default::default()
    };
    let mut market = SearchMarket::new(config, 0).unwrap();
    market.add_buyer_with_limit(1, reservation, limit).unwrap();
    market.step().unwrap();
    market.buyer(1).unwrap().reservation
}

#[test]
fn prices_loans_and_credit_limits_match_lean() {
    let mut counts = [0; 6];
    for line in include_str!("lean_vectors.txt").lines() {
        if line.starts_with('#') {
            continue;
        }
        let f: Vec<&str> = line.split(' ').collect();
        let n = |i: usize| f[i].parse::<u64>().unwrap();
        let small = |i: usize| u32::try_from(n(i)).unwrap();
        let maybe = |i: usize| f[i].parse::<u64>().ok();
        let kind = match f[0] {
            "posted" => {
                // The seller's reservation does not enter a posted price.
                let got = PriceRule::PostedPrice.price(n(1), n(2), n(3));
                assert_eq!(got, maybe(4), "{line}");
                0
            }
            "bargain" => {
                let rule = PriceRule::Bargaining {
                    buyer_power_bps: small(1),
                };
                assert_eq!(rule.price(n(2), n(3), n(4)), maybe(5), "{line}");
                1
            }
            "markdown" => {
                let below = maybe(2).map(|v| u32::try_from(v).unwrap());
                let got = markdown(small(1), below, n(3), n(4), n(5));
                assert_eq!(got, n(6), "{line}");
                2
            }
            "raise" => {
                assert_eq!(raise(small(1), n(2), n(3)), n(4), "{line}");
                3
            }
            "loan" => {
                let periods = small(3);
                let mut loan = Loan::new(n(1), small(2), periods).unwrap();
                assert_eq!(loan.payment, n(4), "{line}");
                for period in 0..periods as usize {
                    let at = 5 + 3 * period;
                    assert_eq!(loan.due(), n(at), "period {period}: {line}");
                    let paid = loan.pay();
                    assert_eq!(paid.interest, n(at + 1), "period {period}: {line}");
                    assert_eq!(paid.principal, n(at + 2), "period {period}: {line}");
                }
                assert!(loan.is_repaid(), "{line}");
                4
            }
            "credit" => {
                let policy = CreditPolicy {
                    rate_ppm: small(1),
                    periods: small(2),
                    max_payment_share_bps: small(3),
                    max_loan_to_value_bps: small(4),
                };
                assert_eq!(policy.max_price(n(5), n(6)), Ok(n(7)), "{line}");
                5
            }
            other => panic!("unknown vector {other}"),
        };
        counts[kind] += 1;
    }
    assert!(counts.iter().all(|&c| c > 0), "{counts:?}");
}
