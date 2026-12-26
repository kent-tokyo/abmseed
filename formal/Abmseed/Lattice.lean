/-!
# Lattice boundaries, torus neighbors and Langton's ant

Mirrors `BoundaryCondition::resolve` (`lattice.rs`), `Grid::neighbors`
(`lib.rs`) and `LangtonsAnt::step` (`langton.rs`).
-/

namespace Abmseed.Lattice

inductive Boundary where
  | periodic | fixed | reflective | absorbing

/-- `BoundaryCondition::resolve` for `len > 0`. -/
def resolve : Boundary → Int → Int → Option Int
  | .periodic, v, len => some (v % len)
  | .fixed, v, len => some (if v < 0 then 0 else if len - 1 < v then len - 1 else v)
  | .reflective, v, len =>
    let folded := v % (2 * len)
    some (if folded ≤ 2 * len - 1 - folded then folded else 2 * len - 1 - folded)
  | .absorbing, v, len => if 0 ≤ v ∧ v < len then some v else none

/-- **Theorem 20 (boundaries stay inside).** -/
theorem resolve_range {b : Boundary} {v len r : Int} (hl : 0 < len) (h : resolve b v len = some r) :
    0 ≤ r ∧ r < len := by
  cases b <;> simp only [resolve] at h
  · cases h
    exact ⟨Int.emod_nonneg _ (by omega), Int.emod_lt_of_pos _ hl⟩
  · cases h
    split <;> (try split) <;> omega
  · cases h
    have h1 := Int.emod_nonneg v (b := 2 * len) (by omega)
    have h2 := Int.emod_lt_of_pos v (b := 2 * len) (by omega)
    split <;> omega
  · split at h
    · cases h; assumption
    · cases h

/-- The coordinate before and after `x` on a ring of length `n`. -/
def prev (n x : Nat) : Nat := if x = 0 then n - 1 else x - 1
def next (n x : Nat) : Nat := if x + 1 = n then 0 else x + 1

/-- The eight neighbors of `(x, y)`, in the order of `Grid::neighbors`. -/
def neighbors (w h x y : Nat) : List (Nat × Nat) :=
  [(prev w x, prev h y), (x, prev h y), (next w x, prev h y),
   (prev w x, y), (next w x, y),
   (prev w x, next h y), (x, next h y), (next w x, next h y)]

theorem prev_lt {n x : Nat} (hx : x < n) : prev n x < n := by unfold prev; split <;> omega
theorem next_lt {n x : Nat} (hx : x < n) : next n x < n := by unfold next; split <;> omega
theorem next_prev {n x : Nat} (hx : x < n) : next n (prev n x) = x := by
  unfold next prev; repeat' split
  all_goals omega
theorem prev_next {n x : Nat} (hx : x < n) : prev n (next n x) = x := by
  unfold next prev; repeat' split
  all_goals omega
theorem prev_ne {n x : Nat} (hn : 3 ≤ n) (hx : x < n) : prev n x ≠ x := by
  unfold prev; split <;> omega
theorem next_ne {n x : Nat} (hn : 3 ≤ n) (hx : x < n) : next n x ≠ x := by
  unfold next; split <;> omega
theorem next_ne_prev {n x : Nat} (hn : 3 ≤ n) (hx : x < n) : next n x ≠ prev n x := by
  unfold next prev; repeat' split
  all_goals omega

/-- **Theorem 21a (neighbors are cells).** -/
theorem neighbors_range {w h x y : Nat} (hx : x < w) (hy : y < h) :
    ∀ p ∈ neighbors w h x y, p.1 < w ∧ p.2 < h := by
  intro p hp
  simp only [neighbors, List.mem_cons, List.not_mem_nil, or_false] at hp
  rcases hp with rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
    simp [prev_lt, next_lt, hx, hy]

/-- **Theorem 21b (eight different neighbors, none the cell itself).** Needs both
sides at least 3, as `Grid::new` requires. -/
theorem neighbors_nodup {w h x y : Nat} (hw : 3 ≤ w) (hh : 3 ≤ h) (hx : x < w) (hy : y < h) :
    ((x, y) :: neighbors w h x y).Nodup := by
  have a := prev_ne hw hx
  have b := next_ne hw hx
  have c := next_ne_prev hw hx
  have d := prev_ne hh hy
  have e := next_ne hh hy
  have f := next_ne_prev hh hy
  simp [neighbors, a, b, c, d, Ne.symm a, Ne.symm b, Ne.symm c, Ne.symm d, Ne.symm e,
    Ne.symm f]

/-- **Theorem 21c (neighborhood is symmetric).** -/
theorem neighbors_symm {w h x y x' y' : Nat} (hx : x < w) (hy : y < h)
    (hm : (x', y') ∈ neighbors w h x y) : (x, y) ∈ neighbors w h x' y' := by
  simp only [neighbors, List.mem_cons, List.not_mem_nil, or_false, Prod.mk.injEq] at hm
  rcases hm with ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ |
    ⟨rfl, rfl⟩ | ⟨rfl, rfl⟩ <;>
    simp [neighbors, next_prev, prev_next, hx, hy]

/-! ## Langton's ant -/

structure Ant where
  x : Nat
  y : Nat
  heading : Nat
deriving Repr, DecidableEq

/-- Grid size, number of colors and the quarter turns for each color. -/
structure Rule where
  w : Nat
  h : Nat
  colors : Nat
  turn : Nat → Nat

abbrev Cells := Nat → Nat

def set (c : Cells) (i v : Nat) : Cells := fun j => if j = i then v else c j

def forward (r : Rule) (a : Ant) (heading : Nat) : Ant :=
  match heading with
  | 0 => ⟨a.x, prev r.h a.y, heading⟩
  | 1 => ⟨next r.w a.x, a.y, heading⟩
  | 2 => ⟨a.x, next r.h a.y, heading⟩
  | _ => ⟨prev r.w a.x, a.y, heading⟩

/-- One ant's move, as in `LangtonsAnt::step`. -/
def step (r : Rule) (s : Cells × Ant) : Cells × Ant :=
  let a := s.2
  let i := a.y * r.w + a.x
  let color := s.1 i
  (set s.1 i ((color + 1) % r.colors), forward r a ((a.heading + r.turn color) % 4))

/-- Step back, then restore the color and heading. -/
def unstep (r : Rule) (s : Cells × Ant) : Cells × Ant :=
  let a := s.2
  let (x, y) := match a.heading with
    | 0 => (a.x, next r.h a.y)
    | 1 => (prev r.w a.x, a.y)
    | 2 => (a.x, prev r.h a.y)
    | _ => (next r.w a.x, a.y)
  let i := y * r.w + x
  let color := (s.1 i + r.colors - 1) % r.colors
  (set s.1 i color, ⟨x, y, (a.heading + 4 - r.turn color % 4) % 4⟩)

structure Valid (r : Rule) (s : Cells × Ant) : Prop where
  x : s.2.x < r.w
  y : s.2.y < r.h
  heading : s.2.heading < 4
  color : ∀ i, s.1 i < r.colors

theorem undo_color {c k : Nat} (hc : c < k) : ((c + 1) % k + k - 1) % k = c := by
  by_cases h : c + 1 = k
  · rw [h, Nat.mod_self, Nat.zero_add, Nat.mod_eq_of_lt (by omega)]; omega
  · rw [Nat.mod_eq_of_lt (show c + 1 < k by omega)]
    have : c + 1 + k - 1 = c + k := by omega
    rw [this, Nat.add_mod_right, Nat.mod_eq_of_lt hc]

/-- **Theorem 22 (Langton's ant is reversible).** A move can be undone, so no two
states lead to the same state. With several ants the step is this move applied
once per ant, so it is reversible too. -/
theorem unstep_step (r : Rule) (s : Cells × Ant) (h : Valid r s) : unstep r (step r s) = s := by
  obtain ⟨c, x, y, d⟩ := s
  obtain ⟨hx, hy, hd, hc⟩ := h
  simp only at hx hy hd hc
  have restore : ∀ i, set (set c i ((c i + 1) % r.colors)) i (c i) = c := by
    intro i; funext j; simp only [set]; split
    · rename_i e; rw [e]
    · rfl
  have color : (set c (y * r.w + x) ((c (y * r.w + x) + 1) % r.colors) (y * r.w + x)
      + r.colors - 1) % r.colors = c (y * r.w + x) := by
    simp only [set, ite_true]; exact undo_color (hc _)
  have back : ∀ t, ((d + t) % 4 + 4 - t % 4) % 4 = d := by intro t; omega
  simp only [step]
  have hh : (d + r.turn (c (y * r.w + x))) % 4 < 4 := Nat.mod_lt _ (by decide)
  have hb := back (r.turn (c (y * r.w + x)))
  generalize e : (d + r.turn (c (y * r.w + x))) % 4 = n at hh hb ⊢
  match n, hh with
  | 0, _ => simp only [forward, unstep, next_prev hy, color, restore, hb]
  | 1, _ => simp only [forward, unstep, prev_next hx, color, restore, hb]
  | 2, _ => simp only [forward, unstep, prev_next hy, color, restore, hb]
  | 3, _ => simp only [forward, unstep, next_prev hx, color, restore, hb]

end Abmseed.Lattice
