import Abmseed.Sum

/-!
# Spatial dilemma, herding and epidemic: states that stay

Mirrors `SpatialDilemma::step` (`dilemma.rs`), `Herding::step` (`herding.rs`)
and `Epidemic::step` (`epidemic.rs`).
-/

namespace Abmseed.Social

open Abmseed

/-- Best score of the neighborhood members playing `k`, `none` if nobody does. -/
def best (k : Nat) (nbh : List (Nat × Nat)) : Option Nat :=
  ((nbh.filter fun p => p.1 = k).map Prod.snd).max?

/-- `Option` order of the implementation: `none` below every score. -/
def better : Option Nat → Option Nat → Bool
  | some x, some y => y < x
  | some _, none => true
  | none, _ => false

/-- The strategy a site takes: `nbh` lists (strategy, score) of its neighbors
and itself; `0` cooperates and `1` defects. -/
def imitate (own : Nat) (nbh : List (Nat × Nat)) : Nat :=
  if better (best 0 nbh) (best 1 nbh) then 0
  else if better (best 1 nbh) (best 0 nbh) then 1
  else own

/-- **Theorem 34 (a uniform neighborhood keeps its strategy).** So a board on
which everyone plays the same strategy never changes. -/
theorem imitate_uniform {s own : Nat} {nbh : List (Nat × Nat)} (hs : s = 0 ∨ s = 1)
    (nonempty : nbh ≠ []) (all : ∀ p ∈ nbh, p.1 = s) : imitate own nbh = s := by
  have same : (nbh.filter fun p => p.1 = s) = nbh :=
    List.filter_eq_self.2 (fun p hp => by simp [all p hp])
  have other : ∀ k, k ≠ s → best k nbh = none := by
    intro k hk
    have : (nbh.filter fun p => p.1 = k) = [] :=
      List.filter_eq_nil_iff.2 (fun p hp => by simp [all p hp, Ne.symm hk])
    simp [best, this]
  have mine : ∃ v, best s nbh = some v := by
    unfold best
    rw [same]
    cases h : (nbh.map Prod.snd).max? with
    | none => simp [nonempty] at h
    | some v => exact ⟨v, rfl⟩
  obtain ⟨v, hv⟩ := mine
  unfold imitate
  rcases hs with rfl | rfl
  · rw [hv, other 1 (by omega)]; simp [better]
  · rw [hv, other 0 (by omega)]; simp [better]

/-- Herding without spontaneous switching: agent `i < ones` holds opinion 1 and
meets one of the others, who holds opinion 1 when `peer < ones - own`. -/
def switches (ones i peer : Nat) : Bool :=
  decide (peer < ones - if i < ones then 1 else 0) != decide (i < ones)

/-- **Theorem 35a (herding consensus absorbs).** Once everyone agrees, imitation
alone changes nobody. -/
theorem herding_consensus {n i peer : Nat} (hi : i < n) (hp : peer < n - 1) :
    switches 0 i peer = false ∧ switches n i peer = false := by
  constructor
  · simp [switches]
  · have : peer < n - 1 := hp
    simp [switches, hi, this]

theorem sum_ones (m : Nat) : sumTo m (fun _ => 1) = m := by
  induction m with
  | zero => rfl
  | succ m ih => simp [ih]

theorem sum_below (m k : Nat) (h : k ≤ m) :
    sumTo m (fun p => if p < k then 1 else 0) = k := by
  induction m with
  | zero => simp; omega
  | succ m ih =>
    by_cases hk : k = m + 1
    · subst hk
      rw [sumTo_congr (m + 1) _ (fun _ => 1) (fun p hp => by simp [hp]), sum_ones]
    · have : ¬ m < k := by omega
      simp [ih (by omega), this]

/-- **Theorem 35b (no drift).** Among the equally likely (agent, peer) pairs as
many raise the number of ones as lower it. -/
theorem herding_balanced {n k : Nat} (hk : k ≤ n) :
    sumTo n (fun i => sumTo (n - 1) (fun p => if ¬ i < k ∧ switches k i p then 1 else 0))
      = sumTo n (fun i => sumTo (n - 1) (fun p => if i < k ∧ switches k i p then 1 else 0)) := by
  have up : ∀ i, i < n → sumTo (n - 1) (fun p => if ¬ i < k ∧ switches k i p then 1 else 0)
      = if i < k then 0 else k := by
    intro i hi
    by_cases h : i < k
    · simp only [h, not_true_eq_false, false_and, ite_false, ite_true]
      clear hi
      induction (n - 1) <;> simp_all
    · rw [ite_eq_right h, sumTo_congr (n - 1) _ (fun p => if p < k then 1 else 0)
        (fun p _ => by simp [switches, h])]
      exact sum_below (n - 1) k (by omega)
  have down : ∀ i, i < n → sumTo (n - 1) (fun p => if i < k ∧ switches k i p then 1 else 0)
      = if i < k then n - k else 0 := by
    intro i _
    by_cases h : i < k
    · rw [ite_eq_left h]
      have total : sumTo (n - 1) (fun p => if i < k ∧ switches k i p then 1 else 0)
          + sumTo (n - 1) (fun p => if p < k - 1 then 1 else 0) = n - 1 := by
        rw [← sumTo_add, sumTo_congr (n - 1) _ (fun _ => 1) (fun p _ => by
          by_cases hp : p < k - 1 <;> simp [switches, h, hp])]
        induction (n - 1) with
        | zero => rfl
        | succ m ih => simp [ih]
      rw [sum_below (n - 1) (k - 1) (by omega)] at total
      omega
    · simp only [h, false_and, ite_false]
      induction (n - 1) <;> simp_all
  rw [sumTo_congr n _ _ up, sumTo_congr n _ _ down]
  have split : ∀ m, sumTo m (fun i => if i < k then 0 else k) = (m - k) * k
      ∧ sumTo m (fun i => if i < k then n - k else 0) = min m k * (n - k) := by
    intro m
    induction m with
    | zero => simp
    | succ m ih =>
      simp only [sumTo_succ, ih.1, ih.2]
      by_cases h : m < k
      · simp only [h, ite_true]
        refine ⟨by rw [show m + 1 - k = 0 by omega, show m - k = 0 by omega]; simp, ?_⟩
        rw [show min (m + 1) k = min m k + 1 by omega, Nat.add_mul, Nat.one_mul]
      · simp only [h, ite_false]
        refine ⟨by rw [show m + 1 - k = (m - k) + 1 by omega, Nat.add_mul, Nat.one_mul], ?_⟩
        rw [show min (m + 1) k = min m k by omega, Nat.add_zero]
  rw [(split n).1, (split n).2, show min n k = k by omega, Nat.mul_comm]

/-- One cell of the epidemic. `infected` counts its infected neighbors and
`draw` is the outcome of the random draw, which never succeeds at probability 0. -/
def infect (state infected : Nat) (draw : Bool) : Nat :=
  if draw && !(state = 0 && infected = 0) then (state + 1) % 3 else state

/-- **Theorem 36a (the three states are closed)**, so S + I + R is the
population. -/
theorem infect_lt {state infected : Nat} (draw : Bool) (h : state < 3) :
    infect state infected draw < 3 := by
  unfold infect
  split <;> omega

/-- **Theorem 36b (an epidemic that died out stays out).** With nobody
infected, nobody becomes infected. -/
theorem infect_none {state : Nat} (draw : Bool) (h : state < 3) (not : state ≠ 1) :
    infect state 0 draw ≠ 1 := by
  unfold infect
  split
  · rename_i hd
    simp at hd
    omega
  · exact not

end Abmseed.Social
