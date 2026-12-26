import Abmseed.Voter

/-!
# Traffic: no collisions and no overtaking

Mirrors the update of `Traffic::step` in `crates/abmseed-models/src/traffic.rs`
(Nagel–Schreckenberg on a ring). Cars are numbered in driving order; `g i` is
the number of empty cells ahead of car `i` and `v i` its new speed, which the
rule keeps at most `g i`. Which cars slow down at random does not matter.
-/

namespace Abmseed.Traffic

open Abmseed

/-- The new speed of one car. `slow` is the outcome of the random slowdown. -/
def speed (old maxSpeed gap : Nat) (slow : Bool) : Nat :=
  let v := min (min (old + 1) maxSpeed) gap
  if 0 < v ∧ slow then v - 1 else v

theorem speed_le_gap (old maxSpeed gap : Nat) (slow : Bool) : speed old maxSpeed gap slow ≤ gap := by
  unfold speed
  simp only
  split <;> omega

theorem speed_le_max (old maxSpeed gap : Nat) (slow : Bool) :
    speed old maxSpeed gap slow ≤ maxSpeed := by
  unfold speed
  simp only
  split <;> omega

/-- The car ahead of car `i` among `n`. -/
def ahead (n i : Nat) : Nat := (i + 1) % n

/-- The gap after all cars moved at once. -/
def newGap (n : Nat) (g v : Nat → Nat) (i : Nat) : Nat := g i - v i + v (ahead n i)

/-- Rotating the car numbers does not change a sum over all cars. -/
theorem sum_ahead (n : Nat) (v : Nat → Nat) : sumTo n (fun i => v (ahead n i)) = sumTo n v := by
  cases n with
  | zero => rfl
  | succ m =>
    rw [sumTo_succ, sumTo_congr m (fun i => v (ahead (m + 1) i)) (fun i => v (i + 1))
      (fun i hi => by simp only [ahead]; rw [Nat.mod_eq_of_lt (by omega)])]
    have : ahead (m + 1) m = 0 := Nat.mod_self _
    rw [this, Voter.sumTo_head, Nat.add_comm]

/-- **Theorem 19a (free cells are conserved).** With `p i + 1 + g i` leading to
the next car, the cars and gaps still fill the same ring, so no two cars share a
cell. -/
theorem total_gap (n : Nat) (g v : Nat → Nat) (h : ∀ i, i < n → v i ≤ g i) :
    sumTo n (newGap n g v) = sumTo n g := by
  unfold newGap
  rw [sumTo_add, sum_ahead]
  exact sumTo_sub_add n g v h

/-- **Theorem 19b (no overtaking).** If the car ahead was `g i + 1` cells further
round the ring, after both move it is `newGap i + 1` cells further. The new gap
is a natural number: the follower never passes the leader. -/
theorem positions_follow (len n : Nat) (p g v : Nat → Nat) (i : Nat) (hv : v i ≤ g i)
    (h : p (ahead n i) % len = (p i + 1 + g i) % len) :
    (p (ahead n i) + v (ahead n i)) % len = (p i + v i + 1 + newGap n g v i) % len := by
  have e : p i + v i + 1 + newGap n g v i = (p i + 1 + g i) + v (ahead n i) := by
    unfold newGap; omega
  rw [e, Nat.add_mod, h, ← Nat.add_mod]

end Abmseed.Traffic
