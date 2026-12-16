//! Domain-neutral finance for economic agents: amortizing loans, a cash and
//! debt balance sheet, credit-constrained purchase limits, and capitalized
//! values for income-producing assets.
//!
//! Interest rates and required returns are integers in parts per million
//! **per period** (a tick; see [`RATE_SCALE`]), ratios are basis points, and
//! money is an integer in the smallest currency unit, so schedules are exact
//! and identical on every platform. Fixed-point discounting uses 10^12 as
//! one.
//! Country- or product-specific rules (tax relief, regulatory ratios,
//! annual-to-monthly conventions) belong in application models, which pass
//! the resulting numbers here.
use serde::{Deserialize, Serialize};

use crate::{BASIS_POINTS, Price};

const ONE: u128 = 1_000_000_000_000;
const BPS: u128 = BASIS_POINTS as u128;
/// Denominator of interest rates and required returns: parts per million
/// per period, fine enough for monthly rates (1 ppm a month is about
/// 0.0012% a year).
pub const RATE_SCALE: u32 = 1_000_000;
const RATE: u128 = RATE_SCALE as u128;

fn validate_terms(rate_ppm: u32, periods: u32) -> Result<(), &'static str> {
    if rate_ppm > RATE_SCALE {
        return Err("rate must not exceed 1000000 ppm (100%) per period");
    }
    if periods == 0 {
        return Err("loan term must be positive");
    }
    Ok(())
}

/// `ONE * (1 + r)^-n`, rounded down, without overflow.
fn discount(rate_ppm: u32, periods: u32) -> u128 {
    let growth = ONE + ONE * u128::from(rate_ppm) / RATE;
    let mut base = ONE * ONE / growth;
    let mut result = ONE;
    let mut n = periods;
    while n > 0 {
        if n & 1 == 1 {
            result = result * base / ONE;
        }
        base = base * base / ONE;
        n >>= 1;
    }
    result
}

/// Level payment that repays `principal` over `periods` at `rate_ppm` per
/// period (the annuity formula), rounded up. A loan built from it repays
/// exactly, with the final payment absorbing rounding.
pub fn annuity_payment(
    principal: Price,
    rate_ppm: u32,
    periods: u32,
) -> Result<Price, &'static str> {
    validate_terms(rate_ppm, periods)?;
    if rate_ppm == 0 {
        return Ok(principal.div_ceil(Price::from(periods)));
    }
    let denominator = RATE * (ONE - discount(rate_ppm, periods));
    let numerator = u128::from(principal) * u128::from(rate_ppm) * ONE;
    Price::try_from(numerator.div_ceil(denominator)).map_err(|_| "payment overflow")
}

/// Largest principal whose annuity payment over `periods` at `rate_ppm` is
/// at most `payment` (the present value of the payments), rounded down.
pub fn max_principal(payment: Price, rate_ppm: u32, periods: u32) -> Result<Price, &'static str> {
    validate_terms(rate_ppm, periods)?;
    if rate_ppm == 0 {
        return payment
            .checked_mul(Price::from(periods))
            .ok_or("principal overflow");
    }
    let numerator = u128::from(payment) * (ONE - discount(rate_ppm, periods)) * RATE;
    let mut principal = Price::try_from(numerator / (u128::from(rate_ppm) * ONE))
        .map_err(|_| "principal overflow")?;
    // Fixed-point rounding may overshoot by a few units; step back until the
    // payment fits.
    while principal > 0 && annuity_payment(principal, rate_ppm, periods)? > payment {
        principal -= 1;
    }
    Ok(principal)
}

/// Value of a perpetual net income stream at a required return, both per
/// period: `income / required_return`, rounded down. Investors can use it as
/// a reservation price, with the required return set to their funding cost
/// plus a risk premium.
pub fn capitalized_value(
    net_income: Price,
    required_return_ppm: u32,
) -> Result<Price, &'static str> {
    if required_return_ppm == 0 {
        return Err("required return must be positive");
    }
    let value = u128::from(net_income) * RATE / u128::from(required_return_ppm);
    Price::try_from(value).map_err(|_| "value overflow")
}

/// One loan payment, split into interest and principal.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct LoanPayment {
    pub interest: Price,
    pub principal: Price,
}

impl LoanPayment {
    pub fn total(&self) -> Price {
        self.interest + self.principal
    }
}

/// Fully amortizing loan with level payments. Interest each period is the
/// outstanding balance times the rate, rounded down; the final payment
/// clears the balance exactly.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct Loan {
    pub balance: Price,
    pub rate_ppm: u32,
    pub remaining_periods: u32,
    pub payment: Price,
}

impl Loan {
    pub fn new(principal: Price, rate_ppm: u32, periods: u32) -> Result<Self, &'static str> {
        Ok(Self {
            balance: principal,
            rate_ppm,
            remaining_periods: periods,
            payment: annuity_payment(principal, rate_ppm, periods)?,
        })
    }

    pub fn is_repaid(&self) -> bool {
        self.remaining_periods == 0 || self.balance == 0
    }

    /// Interest due this period.
    pub fn interest(&self) -> Price {
        (u128::from(self.balance) * u128::from(self.rate_ppm) / RATE) as Price
    }

    /// Total payment due this period: the level payment, or less when it
    /// would overpay the balance, or the whole balance in the final period.
    pub fn due(&self) -> Price {
        if self.is_repaid() {
            return 0;
        }
        let payoff = self.balance + self.interest();
        if self.remaining_periods == 1 {
            payoff
        } else {
            self.payment.min(payoff)
        }
    }

    /// Make this period's payment. A repaid loan pays nothing.
    pub fn pay(&mut self) -> LoanPayment {
        if self.is_repaid() {
            return LoanPayment::default();
        }
        let interest = self.interest();
        let principal = if self.remaining_periods == 1 {
            self.balance
        } else {
            self.payment.saturating_sub(interest).min(self.balance)
        };
        self.balance -= principal;
        self.remaining_periods -= 1;
        LoanPayment {
            interest,
            principal,
        }
    }

    /// Reset the rate for the remaining term, as when a variable-rate loan
    /// reprices, and recompute the level payment.
    pub fn reset_rate(&mut self, rate_ppm: u32) -> Result<(), &'static str> {
        if self.is_repaid() {
            validate_terms(rate_ppm, 1)?;
            self.rate_ppm = rate_ppm;
            return Ok(());
        }
        self.payment = annuity_payment(self.balance, rate_ppm, self.remaining_periods)?;
        self.rate_ppm = rate_ppm;
        Ok(())
    }
}

/// Lending terms that cap what a borrower can pay for an item.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct CreditPolicy {
    pub rate_ppm: u32,
    pub periods: u32,
    /// Largest share of income per period that may go to the payment.
    pub max_payment_share_bps: u32,
    /// Largest loan as a share of the purchase price; 0 means no credit.
    pub max_loan_to_value_bps: u32,
}

impl CreditPolicy {
    pub fn validate(&self) -> Result<(), &'static str> {
        validate_terms(self.rate_ppm, self.periods)?;
        if self.max_payment_share_bps > BASIS_POINTS || self.max_loan_to_value_bps > BASIS_POINTS {
            return Err("credit ratios must not exceed 10000 basis points");
        }
        Ok(())
    }

    /// Largest loan the income supports.
    pub fn max_loan(&self, income: Price) -> Result<Price, &'static str> {
        let payment = (u128::from(income) * u128::from(self.max_payment_share_bps) / BPS) as Price;
        max_principal(payment, self.rate_ppm, self.periods)
    }

    /// Highest price a buyer with `cash` for the down payment and `income`
    /// per period can pay: cash plus the largest loan the income supports,
    /// further capped so the loan stays within the loan-to-value limit.
    pub fn max_price(&self, cash: Price, income: Price) -> Result<Price, &'static str> {
        self.validate()?;
        let by_income = cash.saturating_add(self.max_loan(income)?);
        let ltv = u128::from(self.max_loan_to_value_bps);
        if ltv == BPS {
            return Ok(by_income);
        }
        let by_ltv = u128::from(cash) * BPS / (BPS - ltv);
        Ok(by_income.min(Price::try_from(by_ltv).unwrap_or(Price::MAX)))
    }

    /// Loan needed to pay `price` with `cash` on hand, if these terms allow
    /// it for a borrower with `income`.
    pub fn finance(
        &self,
        price: Price,
        cash: Price,
        income: Price,
    ) -> Result<Option<Loan>, &'static str> {
        if price > self.max_price(cash, income)? {
            return Ok(None);
        }
        let principal = price.saturating_sub(cash);
        Ok(Some(Loan::new(principal, self.rate_ppm, self.periods)?))
    }
}

/// Cash flows of one period for a [`BalanceSheet`].
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct CashFlow {
    pub income: Price,
    pub expenses: Price,
    pub interest: Price,
    pub principal: Price,
}

impl CashFlow {
    /// Change in cash over the period.
    pub fn net(&self) -> i128 {
        i128::from(self.income)
            - i128::from(self.expenses)
            - i128::from(self.interest)
            - i128::from(self.principal)
    }
}

/// Cash and debts of one agent. Assets other than cash are valued by the
/// caller, who knows what the agent owns and at which market price.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct BalanceSheet {
    /// May be negative after a shortfall.
    pub cash: i128,
    pub loans: Vec<Loan>,
}

impl BalanceSheet {
    pub fn new(cash: Price) -> Self {
        Self {
            cash: i128::from(cash),
            loans: Vec::new(),
        }
    }

    pub fn debt(&self) -> Price {
        self.loans.iter().map(|l| l.balance).sum()
    }

    /// Scheduled loan payments due next period.
    pub fn debt_service(&self) -> Price {
        self.loans.iter().map(Loan::due).sum()
    }

    /// Cash plus `other_assets` minus debt.
    pub fn net_worth(&self, other_assets: Price) -> i128 {
        self.cash + i128::from(other_assets) - i128::from(self.debt())
    }

    /// Spend `amount` of cash, for example a down payment.
    pub fn spend(&mut self, amount: Price) {
        self.cash -= i128::from(amount);
    }

    /// Add a loan; its principal is paid out to the seller, not to cash.
    pub fn borrow(&mut self, loan: Loan) {
        self.loans.push(loan);
    }

    /// Receive income, pay expenses and every loan payment, and drop repaid
    /// loans.
    pub fn step(&mut self, income: Price, expenses: Price) -> CashFlow {
        let mut flow = CashFlow {
            income,
            expenses,
            ..Default::default()
        };
        for loan in &mut self.loans {
            let payment = loan.pay();
            flow.interest += payment.interest;
            flow.principal += payment.principal;
        }
        self.loans.retain(|l| !l.is_repaid());
        self.cash += flow.net();
        flow
    }

    /// True when cash is negative after meeting obligations.
    pub fn is_distressed(&self) -> bool {
        self.cash < 0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn annuity_matches_textbook_values() {
        // 1,000,000 over 12 periods at 1% per period: 88,848.79 → 88,849.
        assert_eq!(annuity_payment(1_000_000, 10_000, 12), Ok(88_849));
        assert_eq!(annuity_payment(1_000, 0, 3), Ok(334));
        // The rounded-up payment supports slightly more than the original.
        assert_eq!(max_principal(88_849, 10_000, 12), Ok(1_000_002));
        assert_eq!(max_principal(100, 0, 12), Ok(1_200));
        assert!(annuity_payment(1, 1_000_001, 1).is_err());
        assert!(annuity_payment(1, 1, 0).is_err());
    }

    #[test]
    fn loan_repays_exactly_and_reprices() {
        let mut loan = Loan::new(1_000_000, 10_000, 12).unwrap();
        let payments: Vec<LoanPayment> = (0..12).map(|_| loan.pay()).collect();
        assert!(loan.is_repaid());
        assert_eq!(
            payments.iter().map(|p| p.principal).sum::<Price>(),
            1_000_000
        );
        assert_eq!(
            payments[0],
            LoanPayment {
                interest: 10_000,
                principal: 78_849
            }
        );
        let mut loan = Loan::new(1_000_000, 10_000, 12).unwrap();
        loan.pay();
        let before = loan.payment;
        loan.reset_rate(20_000).unwrap();
        assert!(loan.payment > before);
    }

    #[test]
    fn credit_policy_caps_price_by_income_and_loan_to_value() {
        let policy = CreditPolicy {
            rate_ppm: 0,
            periods: 10,
            max_payment_share_bps: 5_000,
            max_loan_to_value_bps: 8_000,
        };
        // Income allows a loan of 50 * 10 = 500; LTV allows 100 / 0.2 = 500.
        assert_eq!(policy.max_price(100, 100), Ok(500));
        assert_eq!(policy.max_price(200, 100), Ok(700));
        assert_eq!(policy.max_price(50, 100), Ok(250));
        let loan = policy.finance(500, 100, 100).unwrap().unwrap();
        assert_eq!((loan.balance, loan.payment), (400, 40));
        assert_eq!(policy.finance(501, 100, 100), Ok(None));
        let cash_only = CreditPolicy {
            max_loan_to_value_bps: 0,
            ..policy
        };
        assert_eq!(cash_only.max_price(100, 1_000), Ok(100));
    }

    #[test]
    fn balance_sheet_tracks_cash_and_debt() {
        let mut sheet = BalanceSheet::new(1_000);
        sheet.spend(300);
        sheet.borrow(Loan::new(1_200, 0, 2).unwrap());
        assert_eq!((sheet.debt(), sheet.debt_service()), (1_200, 600));
        let flow = sheet.step(500, 100);
        assert_eq!((flow.principal, flow.net(), sheet.cash), (600, -200, 500));
        sheet.step(0, 0);
        assert!(sheet.loans.is_empty());
        assert!(sheet.is_distressed());
        assert_eq!(sheet.net_worth(150), 50);
        assert_eq!(capitalized_value(50, 4_000), Ok(12_500));
    }
}
