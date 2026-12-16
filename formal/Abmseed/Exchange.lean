import Abmseed.Sum

/-!
# Exchange: one synchronous step

Mirrors `Exchange::step` in `crates/abmseed-models/src/economy.rs` and the
specification in `docs/model-specifications.md#exchange-資産交換モデル`.

* `b i` is the balance of agent `i < n`, `m ≥ 1` the minimum balance to send.
* Agent `i` sends when `m ≤ b i` (the set `G`), to the recipient `r i`.
* `r i < n` and `r i ≠ i`. The random draw is abstracted away: the theorems hold
  for every recipient function with these two properties, so in particular for
  the one the implementation draws (`recipient_lt` / `recipient_ne` below).
-/

namespace Abmseed.Exchange

/-- `[i ∈ G]`: one if agent `i` sends a unit this step. -/
def sends (m : Nat) (b : Nat → Nat) (i : Nat) : Nat :=
  if m ≤ b i then 1 else 0

/-- `|{j ∈ G : r j = i}|`, the number of units agent `i` receives. -/
def received (n m : Nat) (b r : Nat → Nat) (i : Nat) : Nat :=
  sumTo n (fun j => if m ≤ b j ∧ r j = i then 1 else 0)

/-- `b'_i = b_i - [i ∈ G] + |{j ∈ G : r_j = i}|`. -/
def step (n m : Nat) (b r : Nat → Nat) (i : Nat) : Nat :=
  b i - sends m b i + received n m b r i

/-- The implementation draws `k < n - 1` and maps it to `k + [k ≥ i]`. -/
def recipient (i k : Nat) : Nat :=
  if i ≤ k then k + 1 else k

theorem recipient_lt {n i k : Nat} (hk : k < n - 1) : recipient i k < n := by
  unfold recipient; split <;> omega

theorem recipient_ne (i k : Nat) : recipient i k ≠ i := by
  unfold recipient; split <;> omega

theorem sends_le {m : Nat} (hm : 1 ≤ m) (b : Nat → Nat) (i : Nat) : sends m b i ≤ b i := by
  unfold sends; split <;> omega

/-- Every sender's unit lands on exactly one agent, so all receipts add up to `|G|`. -/
theorem total_received (n m : Nat) (b r : Nat → Nat) (hr : ∀ j, j < n → r j < n) :
    sumTo n (received n m b r) = sumTo n (sends m b) := by
  unfold received
  rw [sumTo_comm]
  apply sumTo_congr
  intro j hj
  unfold sends
  by_cases h : m ≤ b j
  · simp only [h, true_and, ite_true]
    exact sumTo_indicator n (r j) (hr j hj)
  · simp only [h, false_and, ite_false]
    clear hj hr
    induction n <;> simp_all

/-- **Theorem 1 (total wealth is conserved).** `∑ b'_i = ∑ b_i`. -/
theorem total_conserved (n m : Nat) (hm : 1 ≤ m) (b r : Nat → Nat)
    (hr : ∀ j, j < n → r j < n) :
    sumTo n (step n m b r) = sumTo n b := by
  unfold step
  rw [sumTo_add, total_received n m b r hr]
  exact sumTo_sub_add n b (sends m b) (fun i _ => sends_le hm b i)

/-- **Theorem 2 (balances stay non-negative and senders lose at most one).**
`b'_i ≥ min(b_i, m - 1)`. Balances are natural numbers, so `b'_i ≥ 0` is by type;
the content is that no agent drops below `min(b_i, m - 1)` and that the
subtraction in `step` never truncates. -/
theorem lower_bound (n m : Nat) (hm : 1 ≤ m) (b r : Nat → Nat) (i : Nat) :
    min (b i) (m - 1) ≤ step n m b r i ∧ sends m b i ≤ b i := by
  refine ⟨?_, sends_le hm b i⟩
  unfold step sends
  split <;> omega

end Abmseed.Exchange
