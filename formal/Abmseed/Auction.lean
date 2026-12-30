/-!
# Continuous double auction: the book and the budget constraint

Mirrors `DoubleAuction::step` in `crates/abmseed-models/src/auction.rs`. Which
trader quotes and at what price is random; the theorems hold for every choice.
-/

namespace Abmseed.Auction

structure Book where
  /-- Best bid as (buyer, price). -/
  bid : Option (Nat × Nat)
  /-- Best ask as (seller, price). -/
  ask : Option (Nat × Nat)
  /-- (buyer, seller, price), latest first. -/
  trades : List (Nat × Nat × Nat)

def empty : Book := ⟨none, none, []⟩

def rest (bid : Bool) (b : Book) (who price : Nat) : Book :=
  if bid then
    match b.bid with
    | some (_, best) => if best < price then { b with bid := some (who, price) } else b
    | none => { b with bid := some (who, price) }
  else
    match b.ask with
    | some (_, best) => if price < best then { b with ask := some (who, price) } else b
    | none => { b with ask := some (who, price) }

/-- A buyer quotes `price`. -/
def buy (b : Book) (who price : Nat) : Book :=
  match b.ask with
  | some (seller, ask) =>
    if ask ≤ price then ⟨none, none, (who, seller, ask) :: b.trades⟩ else rest true b who price
  | none => rest true b who price

/-- A seller quotes `price`. -/
def sell (b : Book) (who price : Nat) : Book :=
  match b.bid with
  | some (buyer, bid) =>
    if price ≤ bid then ⟨none, none, (buyer, who, bid) :: b.trades⟩ else rest false b who price
  | none => rest false b who price

def NotCrossed (b : Book) : Prop :=
  ∀ x y, b.bid = some x → b.ask = some y → x.2 < y.2

/-- Every quote in the book and every trade is within the limits. -/
def Within (value cost : Nat → Nat) (b : Book) : Prop :=
  (∀ x, b.bid = some x → x.2 ≤ value x.1) ∧ (∀ y, b.ask = some y → cost y.1 ≤ y.2)
    ∧ ∀ t ∈ b.trades, cost t.2.1 ≤ t.2.2 ∧ t.2.2 ≤ value t.1

theorem not_crossed_empty : NotCrossed empty := by simp [NotCrossed, empty]

/-- **Theorem 29 (the book is never crossed).** After any quote the best bid
stays below the best ask. -/
theorem buy_not_crossed {b : Book} (h : NotCrossed b) (who price : Nat) :
    NotCrossed (buy b who price) := by
  obtain ⟨bid, ask, trades⟩ := b
  unfold buy rest NotCrossed at *
  cases ask with
  | none => cases bid <;> simp <;> split <;> simp_all
  | some a =>
    obtain ⟨s, a⟩ := a
    simp only
    split
    · simp
    · cases bid with
      | none => simp; omega
      | some x =>
        obtain ⟨w, best⟩ := x
        simp only [ite_true]
        split
        · simp; omega
        · simpa using h

theorem sell_not_crossed {b : Book} (h : NotCrossed b) (who price : Nat) :
    NotCrossed (sell b who price) := by
  obtain ⟨bid, ask, trades⟩ := b
  unfold sell rest NotCrossed at *
  cases bid with
  | none => cases ask <;> simp <;> split <;> simp_all
  | some a =>
    obtain ⟨s, a⟩ := a
    simp only
    split
    · simp
    · cases ask with
      | none => simp; omega
      | some x =>
        obtain ⟨w, best⟩ := x
        simp only [Bool.false_eq_true, ite_false]
        split
        · simp; omega
        · simpa using h

/-- **Theorem 30 (budget constraint).** If buyers never bid above their value,
every trade is between the seller's cost and the buyer's value, so no trade has
a negative surplus. -/
theorem buy_within {value cost : Nat → Nat} {b : Book} (h : Within value cost b)
    {who price : Nat} (hp : price ≤ value who) : Within value cost (buy b who price) := by
  obtain ⟨bid, ask, trades⟩ := b
  obtain ⟨hb, ha, ht⟩ := h
  unfold buy rest
  cases ask with
  | none =>
    cases bid with
    | none => exact ⟨by simp [hp], by simp, ht⟩
    | some x =>
      obtain ⟨w, best⟩ := x
      simp only [ite_true]
      split
      · exact ⟨by simp [hp], by simp, ht⟩
      · exact ⟨hb, ha, ht⟩
  | some a =>
    obtain ⟨s, a⟩ := a
    have hs : cost s ≤ a := ha (s, a) rfl
    simp only
    split
    · rename_i hle
      refine ⟨by simp, by simp, ?_⟩
      intro t mem
      rcases List.mem_cons.1 mem with rfl | mem
      · exact ⟨hs, Nat.le_trans hle hp⟩
      · exact ht t mem
    · cases bid with
      | none => exact ⟨by simp [hp], ha, ht⟩
      | some x =>
        obtain ⟨w, best⟩ := x
        simp only [ite_true]
        split
        · exact ⟨by simp [hp], ha, ht⟩
        · exact ⟨hb, ha, ht⟩

theorem sell_within {value cost : Nat → Nat} {b : Book} (h : Within value cost b)
    {who price : Nat} (hp : cost who ≤ price) : Within value cost (sell b who price) := by
  obtain ⟨bid, ask, trades⟩ := b
  obtain ⟨hb, ha, ht⟩ := h
  unfold sell rest
  cases bid with
  | none =>
    cases ask with
    | none => exact ⟨by simp, by simp [hp], ht⟩
    | some x =>
      obtain ⟨w, best⟩ := x
      simp only [Bool.false_eq_true, ite_false]
      split
      · exact ⟨by simp, by simp [hp], ht⟩
      · exact ⟨hb, ha, ht⟩
  | some a =>
    obtain ⟨s, a⟩ := a
    have hs : a ≤ value s := hb (s, a) rfl
    simp only
    split
    · rename_i hle
      refine ⟨by simp, by simp, ?_⟩
      intro t mem
      rcases List.mem_cons.1 mem with rfl | mem
      · exact ⟨Nat.le_trans hp hle, hs⟩
      · exact ht t mem
    · cases ask with
      | none => exact ⟨hb, by simp [hp], ht⟩
      | some x =>
        obtain ⟨w, best⟩ := x
        simp only [Bool.false_eq_true, ite_false]
        split
        · exact ⟨hb, by simp [hp], ht⟩
        · exact ⟨hb, ha, ht⟩

end Abmseed.Auction
