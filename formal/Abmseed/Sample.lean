/-!
# Bounded sampling without modulo bias

Mirrors `RandomStream::sample` in `crates/abmseed-core/src/lib.rs`. A 32-bit
word `x` is multiplied by `bound`; the high half is the result, and the word is
rejected when the low half is below `2^32 % bound`.

The theorem counts words: every result `v < bound` comes from exactly
`2^32 / bound` accepted words, so a uniform word gives a uniform result. That the
words drawn from SplitMix64 are uniform is not proved.
-/

namespace Abmseed.Sample

/-- Number of 32-bit words. -/
def words : Nat := 4294967296

/-- The rejection test as written in the code (`2^32 % bound` is
`bound.wrapping_neg() % bound`). -/
def accept (bound x : Nat) : Bool :=
  decide (x * bound % words ≥ bound ∨ x * bound % words ≥ words % bound)

/-- The result taken from an accepted word. -/
def result (bound x : Nat) : Nat := x * bound / words

/-- **Theorem 15a.** The first comparison is only a shortcut for the second. -/
theorem accept_iff {bound x : Nat} (hb : 0 < bound) :
    accept bound x = true ↔ words % bound ≤ x * bound % words := by
  have := Nat.mod_lt words hb
  unfold accept
  simp only [decide_eq_true_eq]
  omega

theorem result_lt {bound x : Nat} (hx : x < words) (hb : 0 < bound) : result bound x < bound := by
  unfold result
  rw [Nat.div_lt_iff_lt_mul (by decide : 0 < words), Nat.mul_comm bound]
  exact Nat.mul_lt_mul_of_pos_right hx hb

theorem ceil_le_iff {k b y : Nat} (hb : 0 < b) : (k + b - 1) / b ≤ y ↔ k ≤ y * b := by
  rw [← Nat.lt_succ_iff, Nat.div_lt_iff_lt_mul hb, Nat.succ_mul]
  omega

theorem add_ceil_le_iff {a k b x : Nat} (hb : 0 < b) :
    a + (k + b - 1) / b ≤ x ↔ a * b + k ≤ x * b := by
  by_cases h : a ≤ x
  · obtain ⟨d, rfl⟩ := Nat.exists_eq_add_of_le h
    rw [Nat.add_mul, Nat.add_le_add_iff_left, Nat.add_le_add_iff_left]
    exact ceil_le_iff hb
  · have h1 := Nat.mul_le_mul_right b (show x + 1 ≤ a by omega)
    rw [Nat.add_mul, Nat.one_mul] at h1
    generalize (k + b - 1) / b = z
    omega

/-- The arithmetic behind theorem 15b, for any number of words `n`. -/
theorem fiber (n b v x : Nat) (hb : 0 < b) :
    (v * n + n % b ≤ x * b ∧ x * b < (v + 1) * n) ↔
      (v * (n / b) + ((v + 1) * (n % b) + b - 1) / b ≤ x ∧
        x < v * (n / b) + ((v + 1) * (n % b) + b - 1) / b + n / b) := by
  have hn : n / b * b + n % b = n := by rw [Nat.mul_comm]; exact Nat.div_add_mod n b
  have split : ∀ w, w * (n / b) * b + w * (n % b) = w * n := by
    intro w; rw [Nat.mul_assoc, ← Nat.mul_add, hn]
  have low : v * (n / b) + ((v + 1) * (n % b) + b - 1) / b ≤ x ↔ v * n + n % b ≤ x * b := by
    rw [add_ceil_le_iff hb]
    have h2 : (v + 1) * (n % b) = v * (n % b) + n % b := by rw [Nat.add_mul, Nat.one_mul]
    rw [h2, ← Nat.add_assoc, split v]
  have high : v * (n / b) + ((v + 1) * (n % b) + b - 1) / b + n / b ≤ x ↔ (v + 1) * n ≤ x * b := by
    have h1 : v * (n / b) + ((v + 1) * (n % b) + b - 1) / b + n / b
        = (v + 1) * (n / b) + ((v + 1) * (n % b) + b - 1) / b := by
      rw [Nat.add_mul v 1 (n / b), Nat.one_mul]; exact Nat.add_right_comm _ _ _
    rw [h1, add_ceil_le_iff hb, split (v + 1)]
  omega

/-- **Theorem 15b (no bias).** The accepted words that give `v` are exactly the
`2^32 / bound` consecutive words starting at `a`. -/
theorem uniform {bound v : Nat} (hb : 0 < bound) :
    ∃ a, ∀ x, (accept bound x = true ∧ result bound x = v) ↔ (a ≤ x ∧ x < a + words / bound) := by
  refine ⟨v * (words / bound) + ((v + 1) * (words % bound) + bound - 1) / bound, fun x => ?_⟩
  rw [← fiber words bound v x hb, accept_iff hb]
  unfold result
  have hw : 0 < words := by decide
  have ht : words % bound ≤ words := Nat.mod_le _ _
  have hdm := Nat.div_add_mod (x * bound) words
  have hlt := Nat.mod_lt (x * bound) hw
  constructor
  · rintro ⟨h1, rfl⟩
    rw [Nat.add_mul, Nat.one_mul, Nat.mul_comm (x * bound / words) words]
    omega
  · rintro ⟨h1, h2⟩
    have hq : x * bound / words = v := by
      apply Nat.div_eq_of_lt_le
      · omega
      · exact h2
    refine ⟨?_, hq⟩
    rw [hq, Nat.mul_comm words] at hdm
    omega

/-- The window of accepted words lies inside the 32-bit words. -/
theorem uniform_window {bound v : Nat} (hb : 0 < bound) (hv : v < bound) :
    v * (words / bound) + ((v + 1) * (words % bound) + bound - 1) / bound + words / bound
      ≤ words := by
  have h1 : ((v + 1) * (words % bound) + bound - 1) / bound ≤ words % bound := by
    rw [ceil_le_iff hb, Nat.mul_comm (words % bound)]
    exact Nat.mul_le_mul_right _ hv
  have h2 : (v + 1) * (words / bound) ≤ bound * (words / bound) := Nat.mul_le_mul_right _ hv
  have h3 := Nat.div_add_mod words bound
  rw [Nat.add_mul, Nat.one_mul] at h2
  omega

end Abmseed.Sample
