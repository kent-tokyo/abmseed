import Abmseed.Sum

/-!
# Threshold cascade: the outcome of Granovetter's model

Mirrors `ThresholdCascade::step` in `crates/abmseed-models/src/cascade.rs`:
`t i` is person `i`'s threshold and `a i` whether they take part. Everyone
whose threshold is met by the current turnout joins at once.
-/

namespace Abmseed.Cascade

open Abmseed

def turnout (n : Nat) (a : Nat → Bool) : Nat := sumTo n (fun i => if a i then 1 else 0)

def step (n : Nat) (t : Nat → Nat) (a : Nat → Bool) : Nat → Bool :=
  fun i => a i || decide (t i ≤ turnout n a)

def run (n : Nat) (t : Nat → Nat) : Nat → Nat → Bool
  | 0 => fun _ => false
  | k + 1 => step n t (run n t k)

/-- Nobody else will ever join, as `CascadeStats::settled`. -/
def Settled (n : Nat) (t : Nat → Nat) (a : Nat → Bool) : Prop :=
  ∀ i, i < n → t i ≤ turnout n a → a i = true

theorem turnout_mono {n : Nat} {a b : Nat → Bool} (h : ∀ i, i < n → a i = true → b i = true) :
    turnout n a ≤ turnout n b := by
  unfold turnout
  induction n with
  | zero => simp
  | succ n ih =>
    simp only [sumTo_succ]
    have h1 := ih (fun i hi => h i (by omega))
    have h2 : (if a n then 1 else 0) ≤ (if b n then 1 else 0 : Nat) := by
      cases ha : a n
      · simp
      · simp [h n (by omega) ha]
    omega

theorem turnout_le (n : Nat) (a : Nat → Bool) : turnout n a ≤ n := by
  unfold turnout
  induction n with
  | zero => simp
  | succ n ih =>
    simp only [sumTo_succ]
    split <;> omega

/-- **Theorem 25 (nobody leaves).** -/
theorem step_mono (n : Nat) (t : Nat → Nat) (a : Nat → Bool) (i : Nat) (h : a i = true) :
    step n t a i = true := by
  simp [step, h]

/-- **Theorem 26 (settled means fixed).** A step changes nothing exactly when
the state is settled. -/
theorem settled_iff_fixed (n : Nat) (t : Nat → Nat) (a : Nat → Bool) :
    Settled n t a ↔ ∀ i, i < n → step n t a i = a i := by
  unfold Settled step
  constructor
  · intro h i hi
    cases ha : a i
    · simp only [Bool.false_or, decide_eq_false_iff_not]
      intro hle
      exact absurd (h i hi hle) (by simp [ha])
    · simp
  · intro h i hi hle
    have := h i hi
    simpa [hle] using this.symm

/-- **Theorem 27 (the smallest fixed point is reached).** Everyone who ever
joins takes part in every settled state. -/
theorem run_le_settled (n : Nat) (t : Nat → Nat) (f : Nat → Bool) (hf : Settled n t f)
    (k : Nat) : ∀ i, i < n → run n t k i = true → f i = true := by
  induction k with
  | zero => intro i _ h; simp [run] at h
  | succ k ih =>
    intro i hi h
    simp only [run, step, Bool.or_eq_true, decide_eq_true_eq] at h
    rcases h with h | h
    · exact ih i hi h
    · exact hf i hi (Nat.le_trans h (turnout_mono ih))

theorem fixed_or_grows (n : Nat) (t : Nat → Nat) (a : Nat → Bool) :
    Settled n t a ∨ turnout n a < turnout n (step n t a) := by
  by_cases h : Settled n t a
  · exact .inl h
  · right
    have : ∃ i, i < n ∧ t i ≤ turnout n a ∧ a i = false := by
      apply Classical.byContradiction
      intro hc
      apply h
      intro i hi hle
      cases ha : a i
      · exact absurd ⟨i, hi, hle, ha⟩ hc
      · rfl
    obtain ⟨j, hj, hle, haj⟩ := this
    have strict : ∀ m, j < m → turnout m a < turnout m (step n t a) := by
      intro m
      induction m with
      | zero => omega
      | succ m ih =>
        intro hm
        have mono : turnout m a ≤ turnout m (step n t a) :=
          turnout_mono (fun i _ hi => step_mono n t a i hi)
        have last : (if a m then 1 else 0) ≤ (if step n t a m then 1 else 0 : Nat) := by
          cases ham : a m
          · simp
          · simp [step_mono n t a m ham]
        unfold turnout at mono ih ⊢
        simp only [sumTo_succ]
        by_cases hjm : j = m
        · subst hjm
          have : step n t a j = true := by simp [step, hle]
          simp [haj, this]
          omega
        · have := ih (by omega)
          omega
    exact strict n hj

theorem settled_step (n : Nat) (t : Nat → Nat) (a : Nat → Bool) (h : Settled n t a) :
    Settled n t (step n t a) := by
  have same : turnout n (step n t a) = turnout n a := by
    unfold turnout
    exact sumTo_congr n _ _ (fun i hi => by rw [(settled_iff_fixed n t a).1 h i hi])
  intro i hi hle
  rw [same] at hle
  exact step_mono n t a i (h i hi hle)

theorem settled_or_count (n : Nat) (t : Nat → Nat) (k : Nat) :
    Settled n t (run n t k) ∨ k ≤ turnout n (run n t k) := by
  induction k with
  | zero => exact .inr (Nat.zero_le _)
  | succ k ih =>
    rcases ih with h | h
    · exact .inl (settled_step n t _ h)
    · rcases fixed_or_grows n t (run n t k) with f | g
      · exact .inl (settled_step n t _ f)
      · right
        show k + 1 ≤ turnout n (step n t (run n t k))
        omega

/-- **Theorem 28 (at most `n` steps).** After `n` steps, `n` the number of
people, the cascade has settled. -/
theorem settled_after (n : Nat) (t : Nat → Nat) : Settled n t (run n t n) := by
  rcases settled_or_count n t n with h | h
  · exact h
  · intro i hi _
    have full : turnout n (run n t n) = n := Nat.le_antisymm (turnout_le _ _) h
    have all : ∀ m, turnout m (run n t n) = m → ∀ j, j < m → run n t n j = true := by
      intro m
      induction m with
      | zero => intro _ j hj; omega
      | succ m ih =>
        intro hm j hj
        have le := turnout_le m (run n t n)
        unfold turnout at hm le ih
        simp only [sumTo_succ] at hm
        cases hlast : run n t n m
        · simp [hlast] at hm; omega
        · simp [hlast] at hm
          by_cases hjm : j = m
          · subst hjm; exact hlast
          · exact ih hm j (by omega)
    exact all n full i hi

end Abmseed.Cascade
