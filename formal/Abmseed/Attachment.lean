import Abmseed.Sum

/-!
# Preferential attachment: degrees and the list of edge ends

Mirrors `PreferentialAttachment::step` in
`crates/abmseed-models/src/preferential.rs`. A newcomer is linked to the
distinct `targets`; both ends of every new edge are appended to `ends`, so a
uniform entry of `ends` is a node drawn in proportion to its degree.
-/

namespace Abmseed.Attachment

open Abmseed

structure Net where
  ends : List Nat
  deg : Nat → Nat

def add (g : Net) (new : Nat) (targets : List Nat) : Net where
  ends := g.ends ++ targets.flatMap (fun t => [t, new])
  deg v := if v = new then targets.length else g.deg v + targets.count v

/-- The degree of every node is the number of times it is listed. -/
def Counted (g : Net) : Prop := ∀ v, g.deg v = g.ends.count v

theorem count_links (targets : List Nat) (new v : Nat) :
    (targets.flatMap (fun t => [t, new])).count v
      = targets.count v + if new = v then targets.length else 0 := by
  induction targets with
  | nil => simp
  | cons t ts ih =>
    simp only [List.flatMap_cons, List.count_append, List.count_cons, ih, List.count_nil,
      List.length_cons]
    by_cases h1 : t = v <;> by_cases h2 : new = v <;> simp [h1, h2] <;> omega

/-- **Theorem 31 (degree-weighted draws).** Adding a node keeps the degree of
every node equal to the number of times it appears in `ends`. -/
theorem counted_add {g : Net} (h : Counted g) {new : Nat} {targets : List Nat}
    (fresh : g.ends.count new = 0) (self : targets.count new = 0) :
    Counted (add g new targets) := by
  intro v
  simp only [add, List.count_append, count_links]
  by_cases hv : v = new
  · subst hv; simp [fresh, self]
  · simp [hv, Ne.symm hv, h v]

theorem sum_count (n : Nat) (l : List Nat) (h : ∀ x ∈ l, x < n) :
    sumTo n (fun v => l.count v) = l.length := by
  induction l with
  | nil =>
    have zero : ∀ m, sumTo m (fun _ => 0) = 0 := by
      intro m
      induction m with
      | zero => rfl
      | succ m ih => simp [ih]
    simpa using zero n
  | cons x xs ih =>
    have e : ∀ v, v < n → (x :: xs).count v = xs.count v + if x = v then 1 else 0 := by
      intro v _
      simp [List.count_cons]
    rw [sumTo_congr n _ _ e, sumTo_add,
      ih (fun y hy => h y (List.mem_cons_of_mem _ hy)),
      sumTo_indicator n x (h x (List.mem_cons_self ..))]
    simp

/-- **Theorem 32 (handshake).** The degrees add up to the number of ends, twice
the number of edges. -/
theorem degrees_sum {g : Net} (h : Counted g) (n : Nat) (inRange : ∀ x ∈ g.ends, x < n) :
    sumTo n g.deg = g.ends.length := by
  rw [sumTo_congr n g.deg _ (fun v _ => h v)]
  exact sum_count n g.ends inRange

end Abmseed.Attachment
