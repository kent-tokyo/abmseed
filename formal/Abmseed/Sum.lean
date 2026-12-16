/-!
# Finite sums over `0, …, n-1`

Lean core has no `Finset.sum`, so the model files use this small recursive sum.
Only the lemmas the conservation proofs need are stated here.
-/

namespace Abmseed

/-- `sumTo n f = f 0 + f 1 + ⋯ + f (n - 1)`. -/
def sumTo : Nat → (Nat → Nat) → Nat
  | 0, _ => 0
  | n + 1, f => sumTo n f + f n

@[simp] theorem sumTo_zero (f : Nat → Nat) : sumTo 0 f = 0 := rfl

@[simp] theorem sumTo_succ (n : Nat) (f : Nat → Nat) :
    sumTo (n + 1) f = sumTo n f + f n := rfl

theorem sumTo_add (n : Nat) (f g : Nat → Nat) :
    sumTo n (fun i => f i + g i) = sumTo n f + sumTo n g := by
  induction n with
  | zero => rfl
  | succ n ih => simp [ih]; omega

/-- Only the values below `n` matter. -/
theorem sumTo_congr (n : Nat) (f g : Nat → Nat) (h : ∀ i, i < n → f i = g i) :
    sumTo n f = sumTo n g := by
  induction n with
  | zero => rfl
  | succ n ih =>
    simp only [sumTo_succ]
    rw [ih (fun i hi => h i (by omega)), h n (by omega)]

theorem sumTo_sub_add (n : Nat) (f g : Nat → Nat) (h : ∀ i, i < n → g i ≤ f i) :
    sumTo n (fun i => f i - g i) + sumTo n g = sumTo n f := by
  induction n with
  | zero => rfl
  | succ n ih =>
    have hn := h n (by omega)
    have := ih (fun i hi => h i (by omega))
    simp only [sumTo_succ]
    omega

/-- Double sums can be exchanged. -/
theorem sumTo_comm (n k : Nat) (f : Nat → Nat → Nat) :
    sumTo n (fun i => sumTo k (fun j => f i j)) = sumTo k (fun j => sumTo n (fun i => f i j)) := by
  induction n with
  | zero =>
    simp only [sumTo_zero]
    induction k with
    | zero => rfl
    | succ k ih => simp [← ih]
  | succ n ih =>
    simp only [sumTo_succ, ih]
    rw [← sumTo_add]

/-- An indicator of one index `r < n` sums to one. -/
theorem sumTo_indicator (n r : Nat) (hr : r < n) :
    sumTo n (fun i => if r = i then 1 else 0) = 1 := by
  induction n with
  | zero => omega
  | succ n ih =>
    simp only [sumTo_succ]
    by_cases h : r = n
    · subst h
      have : sumTo r (fun i => if r = i then 1 else 0) = 0 := by
        rw [sumTo_congr r _ (fun _ => 0) (fun i hi => by simp; omega)]
        clear hr ih
        induction r <;> simp_all
      simp [this]
    · simp [h, ih (by omega)]

end Abmseed
