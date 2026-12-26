/-!
# Amortizing loans and credit limits

Mirrors `crates/abmseed-market/src/finance.rs`. Money is a natural number; the
`u64`/`u128` overflow errors are not modelled.
-/

namespace Abmseed.Finance

/-- Fixed-point one used for discounting. -/
def one : Nat := 1000000000000
/-- Denominator of rates (parts per million per period). -/
def rateScale : Nat := 1000000
/-- Basis points. -/
def bps : Nat := 10000

/-- The square-and-multiply loop of `discount`. -/
def powLoop (result base n : Nat) : Nat :=
  if n = 0 then result
  else powLoop (if n % 2 = 1 then result * base / one else result) (base * base / one) (n / 2)
termination_by n

/-- `(1 + r)^-periods` in fixed point. -/
def discount (rate periods : Nat) : Nat :=
  powLoop one (one * one / (one + one * rate / rateScale)) periods

/-- `annuity_payment`. -/
def annuity (principal rate periods : Nat) : Nat :=
  if rate = 0 then (principal + periods - 1) / periods
  else
    let den := rateScale * (one - discount rate periods)
    (principal * rate * one + den - 1) / den

theorem mul_div_one_le {a b : Nat} (h : b ≤ one) : a * b / one ≤ a := by
  have h1 : a * b / one ≤ a * one / one := Nat.div_le_div_right (Nat.mul_le_mul_left _ h)
  rwa [Nat.mul_div_cancel _ (by decide : 0 < one)] at h1

theorem sq_lt_one {b : Nat} (h : b < one) : b * b / one < one := by
  have := mul_div_one_le (a := b) (Nat.le_of_lt h)
  omega

theorem powLoop_le (result base n : Nat) (hb : base ≤ one) : powLoop result base n ≤ result := by
  induction n using Nat.strongRecOn generalizing result base with
  | ind n ih =>
    unfold powLoop
    split
    · exact Nat.le_refl _
    · have hb' : base * base / one ≤ one := Nat.le_trans (mul_div_one_le hb) hb
      refine Nat.le_trans (ih (n / 2) (by omega) _ _ hb') ?_
      split
      · exact mul_div_one_le hb
      · exact Nat.le_refl _

theorem powLoop_lt_one (result base n : Nat) (hr : result ≤ one) (hb : base < one) (hn : 0 < n) :
    powLoop result base n < one := by
  induction n using Nat.strongRecOn generalizing result base with
  | ind n ih =>
    unfold powLoop
    have hb' := sq_lt_one hb
    rw [ite_eq_right (by omega)]
    split
    · refine Nat.lt_of_le_of_lt (powLoop_le _ _ _ (Nat.le_of_lt hb')) ?_
      have : result * base / one ≤ base := by
        rw [Nat.mul_comm]; exact mul_div_one_le hr
      omega
    · exact ih (n / 2) (by omega) _ _ hr hb' (by omega)

/-- A positive rate discounts by a factor strictly below one, so the annuity
formula never divides by zero. -/
theorem discount_lt_one {rate periods : Nat} (hr : 0 < rate) (hp : 0 < periods) :
    discount rate periods < one := by
  unfold discount
  apply powLoop_lt_one _ _ _ (Nat.le_refl _) _ hp
  have hg : 0 < one * rate / rateScale := by
    apply Nat.div_pos _ (by decide)
    have : one * 1 ≤ one * rate := Nat.mul_le_mul_left _ hr
    have : rateScale ≤ one * 1 := by decide
    omega
  rw [Nat.div_lt_iff_lt_mul (by omega)]
  exact Nat.mul_lt_mul_of_pos_left (by omega) (by decide)

/-- **Theorem 16 (the level payment covers the interest).** -/
theorem interest_le_annuity (principal rate periods : Nat) (hp : 0 < periods) :
    principal * rate / rateScale ≤ annuity principal rate periods := by
  unfold annuity
  split
  · rename_i h; simp [h]
  · rename_i h
    simp only
    have hd := discount_lt_one (rate := rate) (by omega) hp
    have hden : 0 < rateScale * (one - discount rate periods) :=
      Nat.mul_pos (by decide) (by omega)
    have h1 : principal * rate / rateScale = principal * rate * one / (rateScale * one) :=
      (Nat.mul_div_mul_right _ _ (by decide : 0 < one)).symm
    have h2 : principal * rate * one / (rateScale * one)
        ≤ principal * rate * one / (rateScale * (one - discount rate periods)) :=
      Nat.div_le_div_left (Nat.mul_le_mul_left _ (Nat.sub_le _ _)) hden
    have h3 : principal * rate * one / (rateScale * (one - discount rate periods))
        ≤ (principal * rate * one + rateScale * (one - discount rate periods) - 1)
          / (rateScale * (one - discount rate periods)) :=
      Nat.div_le_div_right (by omega)
    omega

structure Loan where
  balance : Nat
  rate : Nat
  remaining : Nat
  payment : Nat
deriving Repr, DecidableEq

def Loan.new (principal rate periods : Nat) : Loan :=
  ⟨principal, rate, periods, annuity principal rate periods⟩

def Loan.repaid (l : Loan) : Bool := l.remaining == 0 || l.balance == 0

def Loan.interest (l : Loan) : Nat := l.balance * l.rate / rateScale

def Loan.due (l : Loan) : Nat :=
  if l.repaid then 0
  else if l.remaining = 1 then l.balance + l.interest
  else min l.payment (l.balance + l.interest)

/-- Principal repaid by the next `pay`. -/
def Loan.principal (l : Loan) : Nat :=
  if l.repaid then 0
  else if l.remaining = 1 then l.balance
  else min (l.payment - l.interest) l.balance

/-- Interest charged by the next `pay`. -/
def Loan.charged (l : Loan) : Nat := if l.repaid then 0 else l.interest

def Loan.pay (l : Loan) : Loan :=
  if l.repaid then l
  else { l with balance := l.balance - l.principal, remaining := l.remaining - 1 }

/-- The payment covers the interest; true of new loans and kept by `pay`. -/
def Loan.Covers (l : Loan) : Prop := l.interest ≤ l.payment

theorem Loan.covers_new (principal rate periods : Nat) (hp : 0 < periods) :
    (Loan.new principal rate periods).Covers :=
  interest_le_annuity principal rate periods hp

theorem Loan.principal_le (l : Loan) : l.principal ≤ l.balance := by
  unfold principal; split
  · omega
  · split <;> omega

/-- **Theorem 17a (nothing is lost).** A payment lowers the balance by exactly the
principal it reports. -/
theorem Loan.pay_balance (l : Loan) : l.pay.balance + l.principal = l.balance := by
  unfold pay
  split
  · rename_i h; simp [principal, h]
  · have := l.principal_le
    simp only
    omega

theorem Loan.covers_pay {l : Loan} (h : l.Covers) : l.pay.Covers := by
  unfold pay
  split
  · exact h
  · refine Nat.le_trans ?_ h
    unfold interest
    exact Nat.div_le_div_right (Nat.mul_le_mul_right _ (Nat.sub_le _ _))

/-- **Theorem 17b (`due` is what `pay` takes).** -/
theorem Loan.due_eq_paid {l : Loan} (h : l.Covers) : l.due = l.charged + l.principal := by
  unfold due charged principal
  split
  · rfl
  · split
    · omega
    · unfold Covers at h; omega

/-- `n` payments in a row. -/
def Loan.after : Nat → Loan → Loan
  | 0, l => l
  | n + 1, l => Loan.after n l.pay

theorem Loan.after_of_repaid : ∀ (n : Nat) (l : Loan), l.repaid = true → Loan.after n l = l
  | 0, _, _ => rfl
  | n + 1, l, h => by
    have : l.pay = l := by simp [pay, h]
    simp only [after, this]
    exact after_of_repaid n l h

/-- **Theorem 17c (the term repays the loan).** After the remaining periods the
balance is zero. -/
theorem Loan.repaid_after_term (l : Loan) (h : 0 < l.remaining) :
    (Loan.after l.remaining l).balance = 0 := by
  suffices ∀ n (l : Loan), l.remaining = n + 1 → (Loan.after (n + 1) l).balance = 0 by
    have e : l.remaining = (l.remaining - 1) + 1 := by omega
    rw [e]; exact this _ l e
  intro n
  induction n with
  | zero =>
    intro l hr
    show l.pay.balance = 0
    by_cases hp : l.repaid = true
    · have : l.pay = l := by simp [pay, hp]
      rw [this]
      simpa [repaid, hr] using hp
    · have := l.pay_balance
      have : l.principal = l.balance := by simp [principal, hp, hr]
      omega
  | succ n ih =>
    intro l hr
    by_cases hp : l.repaid = true
    · rw [after_of_repaid _ l hp]
      simpa [repaid, hr] using hp
    · show (Loan.after (n + 1) l.pay).balance = 0
      apply ih
      simp [pay, hp, hr]

/-- `CreditPolicy::max_price` once the largest loan from income is known. -/
def maxPrice (ltv cash maxLoan : Nat) : Nat :=
  if ltv = bps then cash + maxLoan
  else min (cash + maxLoan) (cash * bps / (bps - ltv))

/-- **Theorem 18 (credit limits).** A financed purchase borrows no more than the
income allows and no more than the loan-to-value share of the price. -/
theorem loan_within_limits {ltv cash maxLoan price : Nat} (hl : ltv ≤ bps)
    (h : price ≤ maxPrice ltv cash maxLoan) :
    price - cash ≤ maxLoan ∧ (price - cash) * bps ≤ price * ltv := by
  unfold maxPrice at h
  split at h
  · rename_i e
    subst e
    exact ⟨by omega, Nat.mul_le_mul_right _ (Nat.sub_le _ _)⟩
  · have h1 : price ≤ cash + maxLoan := Nat.le_trans h (Nat.min_le_left _ _)
    have h2 : price ≤ cash * bps / (bps - ltv) := Nat.le_trans h (Nat.min_le_right _ _)
    refine ⟨by omega, ?_⟩
    rw [Nat.le_div_iff_mul_le (by omega), Nat.mul_sub] at h2
    rw [Nat.sub_mul]
    omega

end Abmseed.Finance
