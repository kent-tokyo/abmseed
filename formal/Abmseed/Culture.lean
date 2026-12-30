/-!
# Culture: every interaction brings the two sites closer

Mirrors one event of `CulturalDissemination::step` in
`crates/abmseed-models/src/culture.rs`. `a` and `b` are the trait vectors of the
active site and its neighbor, `accept` and `pick` the two random draws.
-/

namespace Abmseed.Culture

def shared : List Nat → List Nat → Nat
  | x :: xs, y :: ys => (if x = y then 1 else 0) + shared xs ys
  | _, _ => 0

/-- Positions at which `a` and `b` differ, in order. -/
def differing (a b : List Nat) : List Nat :=
  (List.range a.length).filter fun k => a[k]? != b[k]?

def interact (a b : List Nat) (accept pick : Nat) : List Nat :=
  if shared a b = a.length ∨ shared a b ≤ accept then a
  else match (differing a b)[pick]? with
    | some k => a.set k (b[k]?.getD 0)
    | none => a

theorem shared_le (a b : List Nat) : shared a b ≤ a.length := by
  induction a generalizing b with
  | nil => simp [shared]
  | cons x xs ih =>
    cases b with
    | nil => simp [shared]
    | cons y ys =>
      have := ih ys
      simp only [shared, List.length_cons]
      split <;> omega

/-- **Theorem 33a (one more shared trait).** Copying a differing trait adds
exactly one to the number of shared traits. -/
theorem shared_set {a b : List Nat} (len : a.length = b.length) {k : Nat} (hk : k < a.length)
    (diff : a[k]? ≠ b[k]?) : shared (a.set k (b[k]?.getD 0)) b = shared a b + 1 := by
  induction a generalizing b k with
  | nil => simp at hk
  | cons x xs ih =>
    cases b with
    | nil => simp at len
    | cons y ys =>
      cases k with
      | zero =>
        have : x ≠ y := by simpa using diff
        simp [shared, this]
        omega
      | succ k =>
        have := ih (b := ys) (by simpa using len) (k := k) (by simpa using hk) (by simpa using diff)
        simp only [List.set_cons_succ, List.getElem?_cons_succ, shared, this]
        omega

/-- **Theorem 33b (an event changes nothing or adds one shared trait).** -/
theorem interact_shared {a b : List Nat} (len : a.length = b.length) (accept pick : Nat) :
    interact a b accept pick = a ∨ shared (interact a b accept pick) b = shared a b + 1 := by
  unfold interact
  split
  · exact .inl rfl
  · split
    · rename_i k hk
      right
      have mem := List.mem_of_getElem? hk
      simp only [differing, List.mem_filter, List.mem_range, bne_iff_ne] at mem
      exact shared_set len mem.1 mem.2
    · exact .inl rfl

/-- Sites with nothing or everything in common do not interact. -/
theorem interact_frozen {a b : List Nat} (h : shared a b = 0 ∨ shared a b = a.length)
    (accept pick : Nat) : interact a b accept pick = a := by
  unfold interact
  rw [ite_eq_left (by omega)]

end Abmseed.Culture
