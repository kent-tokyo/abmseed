import Abmseed.Schelling

/-!
# `abmseed.bulk`: moves and agent ids

Mirrors `_bulk_move` in `crates/abmseed-py/src/bulk.rs` and `AgentSet` in
`crates/abmseed-py/python/abmseed/bulk.py`. These are statements about this model
of the rules, not about the Rust or Python code.

A move is a pair `(from, to)`. `_bulk_move` accepts a list of moves only if, on the
board **before** any of them, every `from` is occupied, every `to` is empty, no two
moves share a `from` and no two share a `to`.
-/

namespace Abmseed.Bulk

open Abmseed.Schelling

/-- The check made before anything is written. -/
def Valid (board : List Nat) (moves : List (Nat × Nat)) : Prop :=
  (∀ m ∈ moves, m.1 < board.length ∧ m.2 < board.length ∧
      board.getD m.1 0 ≠ 0 ∧ board.getD m.2 0 = 0) ∧
  moves.Pairwise (fun a b => a.1 ≠ b.1 ∧ a.2 ≠ b.2)

/-- Swaps of four different cells commute. -/
theorem swap_comm (l : List Nat) {i j k m : Nat}
    (hik : i ≠ k) (him : i ≠ m) (hjk : j ≠ k) (hjm : j ≠ m) :
    swap (swap l i j) k m = swap (swap l k m) i j := by
  have g : ∀ (l : List Nat) (a b v : Nat), a ≠ b → (l.set a v).getD b 0 = l.getD b 0 := by
    intro l a b v h
    simp [List.getD_eq_getElem?_getD, List.getElem?_set_ne h]
  unfold swap
  rw [g _ j k _ hjk, g _ i k _ hik, g _ j m _ hjm, g _ i m _ him,
    g _ m i _ him.symm, g _ k i _ hik.symm, g _ m j _ hjm.symm, g _ k j _ hjk.symm]
  apply List.ext_getElem?
  intro n
  simp only [List.getElem?_set, List.length_set]
  by_cases h1 : i = n <;> by_cases h2 : j = n <;> by_cases h3 : k = n <;>
    by_cases h4 : m = n <;> simp_all

theorem apart {moves : List (Nat × Nat)}
    (h : moves.Pairwise (fun a b => a.1 ≠ b.1 ∧ a.2 ≠ b.2)) :
    ∀ x ∈ moves, ∀ y ∈ moves, x ≠ y → x.1 ≠ y.1 ∧ x.2 ≠ y.2 := by
  induction h with
  | nil => simp
  | cons hd _ ih =>
    intro x hx y hy hxy
    rcases List.mem_cons.mp hx with ex | hx <;> rcases List.mem_cons.mp hy with ey | hy
    · exact absurd (ex.trans ey.symm) hxy
    · rw [ex]; exact hd y hy
    · rw [ey]; exact ⟨(hd x hx).1.symm, (hd x hx).2.symm⟩
    · exact ih x hx y hy hxy

/-- **Theorem 37 (the order of agents does not matter).** A valid list of moves gives
the same board in every order. -/
theorem applyMoves_perm {board : List Nat} {moves other : List (Nat × Nat)}
    (hv : Valid board moves) (hp : moves.Perm other) :
    applyMoves board moves = applyMoves board other := by
  unfold applyMoves
  apply hp.foldl_eq'
  intro x hx y hy z
  by_cases hxy : x = y
  · subst hxy; rfl
  obtain ⟨h1, h2⟩ := apart hv.2 x hx y hy hxy
  -- A cell that is occupied cannot also be a cell that is empty.
  have cross : ∀ a ∈ moves, ∀ b ∈ moves, a.1 ≠ b.2 := by
    intro a ha b hb e
    exact (hv.1 a ha).2.2.1 (e ▸ (hv.1 b hb).2.2.2)
  exact swap_comm z h1 (cross x hx y hy) (cross y hy x hx).symm h2

/-- **Theorem 38 (moves keep every count).** Applying a valid list of moves leaves the
number of cells holding each value unchanged. -/
theorem count_valid {board : List Nat} {moves : List (Nat × Nat)} (hv : Valid board moves)
    (c : Nat) : (applyMoves board moves).count c = board.count c :=
  (count_applyMoves moves board (fun m hm => ⟨(hv.1 m hm).1, (hv.1 m hm).2.1⟩) c).1

/-! ## Agent ids -/

/-- The ids in array order and the next id to hand out. -/
structure Agents where
  ids : List Nat
  next : Nat

/-- Ids are strictly ascending (so unique) and below `next`. -/
def Agents.Good (a : Agents) : Prop := a.ids.Pairwise (· < ·) ∧ ∀ i ∈ a.ids, i < a.next

def Agents.new (count : Nat) : Agents := ⟨List.range' 0 count, count⟩

def Agents.add (a : Agents) (count : Nat) : Agents :=
  ⟨a.ids ++ List.range' a.next count, a.next + count⟩

/-- `remove` keeps the agents where the mask is false, here a predicate on ids. -/
def Agents.remove (a : Agents) (keep : Nat → Bool) : Agents := ⟨a.ids.filter keep, a.next⟩

/-- **Theorem 39a.** A new set is good. -/
theorem good_new (count : Nat) : (Agents.new count).Good := by
  refine ⟨List.pairwise_lt_range', fun i hi => ?_⟩
  simp [Agents.new, List.mem_range'_1] at hi ⊢
  omega

/-- **Theorem 39b.** Adding any number of agents keeps ids unique and ascending, and
never hands out an id again. -/
theorem good_add {a : Agents} (h : a.Good) (count : Nat) :
    (a.add count).Good ∧ ∀ i ∈ List.range' a.next count, i ∉ a.ids := by
  refine ⟨⟨?_, ?_⟩, ?_⟩
  · refine List.pairwise_append.mpr ⟨h.1, List.pairwise_lt_range', fun x hx y hy => ?_⟩
    have := h.2 x hx
    have := (List.mem_range'_1.mp hy).1
    omega
  · intro i hi
    rcases List.mem_append.mp hi with hi | hi
    · have := h.2 i hi
      simp [Agents.add]; omega
    · exact (List.mem_range'_1.mp hi).2
  · intro i hi mem
    have := h.2 i mem
    have := (List.mem_range'_1.mp hi).1
    omega

/-- **Theorem 39c.** Removing agents keeps the set good; `next` does not go back. -/
theorem good_remove {a : Agents} (h : a.Good) (keep : Nat → Bool) : (a.remove keep).Good :=
  ⟨h.1.filter _, fun i hi => h.2 i (List.mem_filter.mp hi).1⟩

end Abmseed.Bulk
