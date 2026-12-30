import Abmseed.Sum

/-!
# Sandpile: conservation and the abelian property

Mirrors `Sandpile::drop_grain` in `crates/abmseed-models/src/sandpile.rs`. The
table has `n` cells, `adj c j` is the number of grains cell `j` receives when
`c` topples once, and the `4 - ∑ adj c j` others fall off the edge. The
implementation topples a cell `h / 4` times at once, which is that many single
topplings, and takes unstable cells from a stack, which is one of the orders
the theorems allow.
-/

namespace Abmseed.Sandpile

open Abmseed

structure Table where
  h : Nat → Nat
  lost : Nat

/-- One toppling of cell `c`. -/
def topple (n : Nat) (adj : Nat → Nat → Nat) (c : Nat) (t : Table) : Table where
  h j := (if j = c then t.h j - 4 else t.h j) + adj c j
  lost := t.lost + (4 - sumTo n (adj c))

/-- A legal toppling: an unstable cell of the table. -/
def Step (n : Nat) (adj : Nat → Nat → Nat) (s t : Table) : Prop :=
  ∃ c, c < n ∧ 4 ≤ s.h c ∧ t = topple n adj c s

inductive Steps (n : Nat) (adj : Nat → Nat → Nat) : Nat → Table → Table → Prop where
  | refl (s) : Steps n adj 0 s s
  | cons {k s t u} : Step n adj s t → Steps n adj k t u → Steps n adj (k + 1) s u

def Stable (n : Nat) (t : Table) : Prop := ∀ c, c < n → t.h c < 4

/-- **Theorem 23 (grains are conserved).** Grains on the table plus grains
lost over the edge do not change when a cell topples. -/
theorem topple_conserves {n : Nat} {adj : Nat → Nat → Nat} {c : Nat} {t : Table}
    (hc : c < n) (hu : 4 ≤ t.h c) (hdeg : sumTo n (adj c) ≤ 4) :
    sumTo n (topple n adj c t).h + (topple n adj c t).lost = sumTo n t.h + t.lost := by
  have key : sumTo n (fun j => if j = c then t.h j - 4 else t.h j) + 4 = sumTo n t.h := by
    have e : ∀ j, j < n → t.h j = (if j = c then t.h j - 4 else t.h j)
        + 4 * (if c = j then 1 else 0) := by
      intro j _
      by_cases h : j = c
      · subst h; simp; omega
      · simp [h, Ne.symm h]
    rw [sumTo_congr n t.h _ e, sumTo_add]
    have four : sumTo n (fun j => 4 * (if c = j then 1 else 0)) = 4 := by
      have : ∀ m, sumTo m (fun j => 4 * (if c = j then 1 else 0))
          = 4 * sumTo m (fun j => if c = j then 1 else 0) := by
        intro m
        induction m with
        | zero => rfl
        | succ m ih => simp only [sumTo_succ, ih, Nat.mul_add]
      rw [this, sumTo_indicator n c hc]
    omega
  simp only [topple]
  rw [sumTo_add]
  omega

/-- Toppling two unstable cells gives the same table in either order, and each
stays unstable after the other topples. -/
theorem topple_comm {n : Nat} {adj : Nat → Nat → Nat} {c d : Nat} {t : Table}
    (h : c ≠ d) (hc : 4 ≤ t.h c) (hd : 4 ≤ t.h d) :
    topple n adj d (topple n adj c t) = topple n adj c (topple n adj d t)
      ∧ 4 ≤ (topple n adj c t).h d ∧ 4 ≤ (topple n adj d t).h c := by
  refine ⟨?_, ?_, ?_⟩
  · simp only [topple, Table.mk.injEq]
    refine ⟨funext fun j => ?_, by omega⟩
    by_cases h1 : j = c
    · subst h1
      simp [h]
      omega
    · by_cases h2 : j = d
      · subst h2
        simp [h1]
        omega
      · simp [h1, h2]
        omega
  · simp only [topple, ite_eq_right (Ne.symm h)]; omega
  · simp only [topple, ite_eq_right h]; omega

/-- A toppling that could have been done first is still needed later: the run
that reaches a stable table can be reordered to start with it. -/
theorem steps_reorder {n : Nat} {adj : Nat → Nat → Nat} {k : Nat} {s t a : Table}
    (run : Steps n adj k s t) (stable : Stable n t) (first : Step n adj s a) :
    ∃ k', k = k' + 1 ∧ Steps n adj k' a t := by
  induction run generalizing a with
  | refl s =>
    obtain ⟨c, hc, hu, _⟩ := first
    exact absurd (stable c hc) (by omega)
  | @cons k s b u hsb rest ih =>
    obtain ⟨c, hc, huc, rfl⟩ := first
    obtain ⟨d, hd, hud, rfl⟩ := hsb
    by_cases h : c = d
    · subst h
      exact ⟨k, rfl, rest⟩
    · obtain ⟨comm, hdc, hcd⟩ := topple_comm (n := n) (adj := adj) h huc hud
      have next : Step n adj (topple n adj d s) (topple n adj c (topple n adj d s)) :=
        ⟨c, hc, hcd, rfl⟩
      obtain ⟨k', hk, tail⟩ := ih stable next
      refine ⟨k' + 1, by omega, .cons ⟨d, hd, hdc, rfl⟩ ?_⟩
      rw [comm]
      exact tail

/-- **Theorem 24 (the sandpile is abelian).** Every order of topplings that
ends in a stable table takes the same number of topplings and ends in the same
table, including the number of grains lost. -/
theorem stabilization_unique {n : Nat} {adj : Nat → Nat → Nat} {k k' : Nat} {s t t' : Table}
    (run : Steps n adj k s t) (run' : Steps n adj k' s t') (st : Stable n t)
    (st' : Stable n t') : k = k' ∧ t = t' := by
  induction run generalizing k' t' with
  | refl s =>
    cases run' with
    | refl => exact ⟨rfl, rfl⟩
    | cons h _ =>
      obtain ⟨c, hc, hu, _⟩ := h
      exact absurd (st c hc) (by omega)
  | @cons k s b u hsb _ ih =>
    obtain ⟨m, hm, tail⟩ := steps_reorder run' st' hsb
    obtain ⟨e1, e2⟩ := ih tail st st'
    exact ⟨by omega, e2⟩

end Abmseed.Sandpile
