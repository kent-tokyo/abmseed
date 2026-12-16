//! Property tests for agent attributes and finance.
//!
//! Reproduce a failure with `ABMSEED_PROPERTY_SEED=<seed>
//! ABMSEED_PROPERTY_CASE=<case>`; `ABMSEED_PROPERTY_CASES` sets the number of
//! cases (default 10000).
use abmseed_core::{draw, sample};
use abmseed_market::Price;
use abmseed_market::finance::{BalanceSheet, CreditPolicy, Loan, annuity_payment, max_principal};
use abmseed_market::population::IntDistribution;

fn env(name: &str) -> Option<u64> {
    std::env::var(name).ok().map(|v| v.parse().expect(name))
}

fn for_cases(check: impl Fn(&mut dyn FnMut(u32) -> u32, u64)) {
    let seed = env("ABMSEED_PROPERTY_SEED").unwrap_or(0x5eed_f1a7);
    let cases: Vec<u64> = match env("ABMSEED_PROPERTY_CASE") {
        Some(case) => vec![case],
        None => (0..env("ABMSEED_PROPERTY_CASES").unwrap_or(10_000)).collect(),
    };
    for case in cases {
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let mut stream = 0;
            let mut next = |bound: u32| {
                stream += 1;
                sample(seed, case, 0, stream, bound)
            };
            check(&mut next, draw(seed, case, 1, 0));
        }));
        if let Err(panic) = result {
            eprintln!("reproduce: ABMSEED_PROPERTY_SEED={seed} ABMSEED_PROPERTY_CASE={case}");
            std::panic::resume_unwind(panic);
        }
    }
}

/// Rates are mostly realistic per-period values, sometimes extreme.
fn rate(next: &mut dyn FnMut(u32) -> u32) -> u32 {
    match next(4) {
        0 => 0,
        1 => next(1_000_001),
        _ => next(20_000),
    }
}

fn money(next: &mut dyn FnMut(u32) -> u32) -> Price {
    Price::from(next(1 << 20)) << next(24)
}

#[test]
fn loans_amortize_exactly_with_level_payments() {
    for_cases(|next, _| {
        let principal = money(next);
        let rate = rate(next);
        let periods = 1 + next(600);
        let mut loan = Loan::new(principal, rate, periods).unwrap();
        let level = loan.payment;
        assert!(u128::from(level) * u128::from(periods) >= u128::from(principal));
        assert!(level >= loan.interest());
        let mut repaid = 0;
        let mut balance = principal;
        for period in 1..=periods {
            let p = loan.pay();
            assert_eq!(loan.balance, balance - p.principal);
            balance = loan.balance;
            repaid += p.principal;
            if period < periods {
                assert!(
                    p.total() == level || loan.balance == 0,
                    "irregular payment in period {period}"
                );
            }
        }
        assert_eq!((repaid, loan.balance), (principal, 0));
        assert!(loan.is_repaid());
        assert_eq!(loan.pay().total(), 0);
    });
}

#[test]
fn max_principal_is_the_tight_inverse_of_the_payment() {
    for_cases(|next, _| {
        let payment = money(next) >> 8;
        let rate = rate(next);
        let periods = 1 + next(600);
        let principal = max_principal(payment, rate, periods).unwrap();
        assert!(annuity_payment(principal, rate, periods).unwrap() <= payment);
        assert!(annuity_payment(principal + 1, rate, periods).unwrap() > payment);
        // Higher rates and shorter terms never allow a larger loan.
        let higher = rate + next(1_000_001 - rate);
        assert!(max_principal(payment, higher, periods).unwrap() <= principal);
        let shorter = 1 + next(periods);
        assert!(max_principal(payment, rate, shorter).unwrap() <= principal);
    });
}

#[test]
fn credit_limits_are_monotone_and_respected() {
    for_cases(|next, _| {
        let policy = CreditPolicy {
            rate_ppm: rate(next),
            periods: 1 + next(600),
            max_payment_share_bps: next(10_001),
            max_loan_to_value_bps: if next(4) == 0 { 10_000 } else { next(10_001) },
        };
        let (cash, income) = (money(next) >> 4, money(next) >> 8);
        let limit = policy.max_price(cash, income).unwrap();
        assert!(limit >= cash);
        assert!(
            policy
                .max_price(cash + Price::from(next(1_000)), income)
                .unwrap()
                >= limit
        );
        assert!(
            policy
                .max_price(cash, income + Price::from(next(1_000)))
                .unwrap()
                >= limit
        );
        let tighter = CreditPolicy {
            rate_ppm: policy.rate_ppm + next(1_000_001 - policy.rate_ppm),
            ..policy
        };
        assert!(tighter.max_price(cash, income).unwrap() <= limit);
        let loan = policy
            .finance(limit, cash, income)
            .unwrap()
            .expect("limit must be financeable");
        assert_eq!(loan.balance, limit - cash);
        let share = u128::from(income) * u128::from(policy.max_payment_share_bps) / 10_000;
        assert!(u128::from(loan.payment) <= share);
        let ltv = u128::from(limit) * u128::from(policy.max_loan_to_value_bps) / 10_000;
        assert!(u128::from(loan.balance) <= ltv + 1);
        assert_eq!(policy.finance(limit + 1, cash, income), Ok(None));
    });
}

#[test]
fn balance_sheet_cash_follows_the_cash_flow() {
    for_cases(|next, _| {
        let mut sheet = BalanceSheet::new(money(next));
        for _ in 0..next(4) {
            sheet.borrow(Loan::new(money(next), rate(next), 1 + next(24)).unwrap());
        }
        for _ in 0..30 {
            let (cash, debt, due) = (sheet.cash, sheet.debt(), sheet.debt_service());
            let flow = sheet.step(money(next) >> 4, money(next) >> 6);
            assert_eq!(sheet.cash, cash + flow.net());
            assert_eq!(sheet.debt(), debt - flow.principal);
            assert_eq!(flow.interest + flow.principal, due);
        }
        assert!(sheet.loans.is_empty());
    });
}

#[test]
fn distributions_are_monotone_and_stay_in_range() {
    for_cases(|next, seed| {
        let k = 2 + next(11) as usize;
        let mut values: Vec<u64> = (0..k).map(|_| money(next)).collect();
        values.sort_unstable();
        let weights: Vec<u32> = (0..k).map(|i| if i == 0 { 1 } else { next(5) }).collect();
        let (lo, hi) = (values[0], values[k - 1]);
        let tables = [
            IntDistribution::Uniform { min: lo, max: hi },
            IntDistribution::Quantiles {
                values: values.clone(),
            },
            IntDistribution::Categorical {
                values: values.clone(),
                weights: weights.clone(),
            },
        ];
        let (a, b) = (draw(seed, 0, 0, 1), draw(seed, 0, 0, 2));
        let (a, b) = (a.min(b), a.max(b));
        for table in &tables {
            table.validate().unwrap();
            let (x, y) = (table.at(a), table.at(b));
            assert!(x <= y, "{table:?} not monotone");
            assert!(
                (lo..=hi).contains(&x) && (lo..=hi).contains(&y),
                "{table:?} out of range"
            );
            assert_eq!(table.at(0), lo);
            assert_eq!(table.sample(seed, 7, 3), table.at(draw(seed, 0, 7, 3)));
        }
        let pick = tables[2].at(a);
        assert!(
            values
                .iter()
                .zip(&weights)
                .any(|(&v, &w)| v == pick && w > 0)
        );
    });
}

#[test]
fn histogram_quantiles_invert_the_grouped_cdf() {
    for_cases(|next, _| {
        let n = 1 + next(8) as usize;
        let mut edges = vec![u64::from(next(1_000))];
        for _ in 0..n {
            let last = *edges.last().unwrap();
            edges.push(last + 1 + u64::from(next(10_000)));
        }
        let mut counts: Vec<u64> = (0..n).map(|_| u64::from(next(1_000))).collect();
        counts[next(n as u32) as usize] += 1;
        let k = 1 + next(20) as usize;
        let IntDistribution::Quantiles { values } =
            IntDistribution::from_histogram(&edges, &counts, k).unwrap()
        else {
            panic!("expected a quantile table");
        };
        assert_eq!(values.len(), k + 1);
        assert!(values.windows(2).all(|w| w[0] <= w[1]));
        let total: f64 = counts.iter().sum::<u64>() as f64;
        // Share of the mass below x, with values uniform within a class.
        let cdf = |x: f64| -> f64 {
            let mut below = 0.0;
            for (i, &c) in counts.iter().enumerate() {
                let (a, b) = (edges[i] as f64, edges[i + 1] as f64);
                if x >= b {
                    below += c as f64;
                } else if x > a {
                    below += c as f64 * (x - a) / (b - a);
                }
            }
            below / total
        };
        for (q, &v) in values.iter().enumerate() {
            let p = q as f64 / k as f64;
            assert!(cdf(v as f64) <= p + 1e-9 || q == 0, "q {q} value {v}");
            assert!(cdf(v as f64 + 1.0) >= p - 1e-9, "q {q} value {v}");
        }
    });
}
