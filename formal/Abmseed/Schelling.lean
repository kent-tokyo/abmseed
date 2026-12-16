/-!
# Schelling: satisfaction test, conflict resolution and moves

Mirrors `Schelling::unhappy`, `Schelling::resolve` and `Schelling::apply` in
`crates/abmseed-models/src/schelling.rs` and
`docs/model-specifications.md#schelling-分居モデル`.

* The board is a list of cells, `0` empty and `1`, `2` the two groups (any `Nat`
  values are allowed here, so the counting theorem holds for every group label).
* Random draws are abstracted as a function `d : Nat → Nat` from agent id to the
  64-bit priority draw. Every theorem holds for every such function.
-/

namespace Abmseed.Schelling

/-! ## Theorem 3: the integer test is the rational definition -/

/-- The implementation's test: `100 * same < threshold * occupied`. -/
def unhappy (t s n : Nat) : Bool := 100 * s < t * n

/-- **Theorem 3a.** With at least one occupied neighbour the integer test is exactly
`s / n < t / 100` over the rationals. -/
theorem unhappy_iff_ratio (t s n : Nat) (hn : 0 < n) :
    unhappy t s n = true ↔ ((s : Rat) / n < (t : Rat) / 100) := by
  simp only [unhappy, decide_eq_true_eq]
  have hn' : (n : Rat) ≠ 0 := by
    have : (0 : Rat) < n := by exact_mod_cast hn
    exact Rat.ne_of_gt this
  have hc : (0 : Rat) < 100 * n := by
    have : (0 : Nat) < 100 * n := by omega
    exact_mod_cast this
  rw [← Rat.mul_lt_mul_right hc]
  have e1 : (s : Rat) / n * (100 * n) = ((100 * s : Nat) : Rat) := by
    push_cast; grind
  have e2 : (t : Rat) / 100 * (100 * n) = ((t * n : Nat) : Rat) := by
    push_cast; grind
  rw [e1, e2, Rat.natCast_lt_natCast]

/-- **Theorem 3b.** An agent with no occupied neighbour is satisfied. -/
theorem isolated_satisfied (t s : Nat) : unhappy t s 0 = false := by
  simp [unhappy]

/-- **Theorem 3c.** A ratio equal to the threshold is satisfied. -/
theorem equal_ratio_satisfied (t s n : Nat) (h : (s : Rat) / n = (t : Rat) / 100) :
    unhappy t s n = false := by
  cases n with
  | zero => exact isolated_satisfied t s
  | succ n =>
    have := unhappy_iff_ratio t s (n + 1) (by omega)
    rw [h] at this
    cases hu : unhappy t s (n + 1) with
    | false => rfl
    | true => exact absurd (this.mp hu) (Rat.lt_irrefl)

/-! ## Theorem 4: moves preserve the population of every group -/

/-- `cells.swap(from, to)` on the board. -/
def swap (l : List Nat) (i j : Nat) : List Nat := (l.set i (l.getD j 0)).set j (l.getD i 0)

theorem length_swap (l : List Nat) (i j : Nat) : (swap l i j).length = l.length := by
  simp [swap]

theorem count_pos_of_getElem (l : List Nat) (i : Nat) (hi : i < l.length) :
    0 < l.count l[i] := List.count_pos_iff.mpr (List.getElem_mem hi)

theorem count_swap (l : List Nat) (i j : Nat) (hi : i < l.length) (hj : j < l.length) (c : Nat) :
    (swap l i j).count c = l.count c := by
  unfold swap
  have hj' : j < (l.set i (l.getD j 0)).length := by simp [hj]
  rw [List.count_set hj', List.count_set hi]
  have hget : (l.set i (l.getD j 0))[j] = l[j] := by
    rw [List.getElem_set]; split <;> simp_all
  rw [hget]
  simp only [List.getD_eq_getElem?_getD, List.getElem?_eq_getElem hi, List.getElem?_eq_getElem hj,
    Option.getD_some, beq_iff_eq]
  have pi := count_pos_of_getElem l i hi
  have pj := count_pos_of_getElem l j hj
  by_cases h1 : l[i] = c <;> by_cases h2 : l[j] = c <;> simp_all <;> omega

/-- The moving agent's value arrives at the target cell. -/
theorem swap_target (l : List Nat) (i j : Nat) (hi : i < l.length) (hj : j < l.length) :
    (swap l i j).getD j 0 = l.getD i 0 := by
  simp [swap, List.getD_eq_getElem?_getD, hi, hj]

/-- `Schelling::apply`: the winners' `(from, target)` swaps, in id order. -/
def applyMoves (board : List Nat) (moves : List (Nat × Nat)) : List Nat :=
  moves.foldl (fun l m => swap l m.1 m.2) board

/-- **Theorem 4 (population is conserved).** For every group label `c`, the number of
cells holding `c` (including the number of empty cells, `c = 0`) is the same before and
after the moves, whenever every move stays on the board. -/
theorem count_applyMoves (moves : List (Nat × Nat)) :
    ∀ board : List Nat, (∀ m ∈ moves, m.1 < board.length ∧ m.2 < board.length) →
    ∀ c, (applyMoves board moves).count c = board.count c ∧
      (applyMoves board moves).length = board.length := by
  induction moves with
  | nil => intro board _ c; simp [applyMoves]
  | cons m ms ih =>
    intro board h c
    have hm := h m (by simp)
    have h' : ∀ m' ∈ ms, m'.1 < (swap board m.1 m.2).length ∧ m'.2 < (swap board m.1 m.2).length := by
      intro m' hm'; rw [length_swap]; exact h m' (by simp [hm'])
    have := ih (swap board m.1 m.2) h' c
    simp only [applyMoves, List.foldl_cons] at this ⊢
    rw [this.1, this.2, count_swap board m.1 m.2 hm.1 hm.2, length_swap]
    exact ⟨rfl, rfl⟩

/-! ## Theorem 5: each vacant cell goes to one well-defined winner -/

/-- `priority(i) > priority(j)` for the key `(draw, Reverse(id))`. -/
def beats (d : Nat → Nat) (i j : Nat) : Prop := d j < d i ∨ (d i = d j ∧ i < j)

instance (d : Nat → Nat) (i j : Nat) : Decidable (beats d i j) := by
  unfold beats; infer_instance

theorem beats_trans {d : Nat → Nat} {i j k : Nat} (h1 : beats d i j) (h2 : beats d j k) :
    beats d i k := by
  unfold beats at *; omega

theorem beats_total {d : Nat → Nat} {i j : Nat} (h : i ≠ j) (hn : ¬ beats d i j) : beats d j i := by
  unfold beats at *; omega

theorem beats_asymm {d : Nat → Nat} {i j : Nat} (h : beats d i j) : ¬ beats d j i := by
  unfold beats at *; omega

/-- One iteration of `Schelling::resolve`: proposal `(id, target)` replaces the current
holder of `target` when there is none or when it has a strictly higher priority. -/
def resolveStep (d : Nat → Nat) (w : Nat → Option Nat) (p : Nat × Nat) : Nat → Option Nat :=
  match w p.2 with
  | none => fun v => if v = p.2 then some p.1 else w v
  | some k => if beats d p.1 k then (fun v => if v = p.2 then some p.1 else w v) else w

/-- `Schelling::resolve` over the proposals in id order. -/
def resolve (d : Nat → Nat) (proposals : List (Nat × Nat)) : Nat → Option Nat :=
  proposals.foldl (resolveStep d) (fun _ => none)

/-- Agent `i` is *the* winner of cell `v`: it proposed `v` and beats every other
proposer of `v`. This specification does not mention the processing order. -/
def IsWinner (d : Nat → Nat) (proposals : List (Nat × Nat)) (v i : Nat) : Prop :=
  (i, v) ∈ proposals ∧ ∀ j, (j, v) ∈ proposals → j = i ∨ beats d i j

/-- **Theorem 5a (uniqueness).** A cell has at most one winner. -/
theorem winner_unique {d : Nat → Nat} {ps : List (Nat × Nat)} {v i i' : Nat}
    (h : IsWinner d ps v i) (h' : IsWinner d ps v i') : i = i' := by
  rcases h.2 i' h'.1 with e | b
  · exact e.symm
  · rcases h'.2 i h.1 with e | b'
    · exact e
    · exact absurd b' (beats_asymm b)

/-- Loop invariant of `resolve` over the proposals seen so far. -/
def Inv (d : Nat → Nat) (seen : List (Nat × Nat)) (w : Nat → Option Nat) : Prop :=
  (∀ v i, w v = some i → IsWinner d seen v i) ∧ (∀ j v, (j, v) ∈ seen → w v ≠ none)

theorem inv_step {d : Nat → Nat} {seen : List (Nat × Nat)} {w : Nat → Option Nat}
    (h : Inv d seen w) (p : Nat × Nat) : Inv d (seen ++ [p]) (resolveStep d w p) := by
  obtain ⟨i, v⟩ := p
  obtain ⟨hw, hc⟩ := h
  -- the state after installing `i` as holder of `v`
  have install : ∀ (hbest : ∀ j, (j, v) ∈ seen → j = i ∨ beats d i j),
      Inv d (seen ++ [(i, v)]) (fun u => if u = v then some i else w u) := by
    intro hbest
    constructor
    · intro u k hk
      by_cases hu : u = v
      · subst hu; simp at hk; subst hk
        refine ⟨by simp, fun j hj => ?_⟩
        simp at hj
        rcases hj with hj | ⟨rfl, -⟩
        · exact hbest j hj
        · exact Or.inl rfl
      · simp [hu] at hk
        obtain ⟨hmem, hmax⟩ := hw u k hk
        refine ⟨by simp [hmem], fun j hj => ?_⟩
        simp at hj
        rcases hj with hj | ⟨-, rfl⟩
        · exact hmax j hj
        · exact absurd rfl hu
    · intro j u hj
      by_cases hu : u = v
      · simp [hu]
      · simp [hu]; simp at hj
        rcases hj with hj | ⟨-, rfl⟩
        · exact hc j u hj
        · exact absurd rfl hu
  unfold resolveStep
  cases hv : w v with
  | none =>
    apply install
    intro j hj; exact absurd hv (hc j v hj)
  | some k =>
    obtain ⟨hkmem, hkmax⟩ := hw v k hv
    by_cases hb : beats d i k
    · simp only [hb, ite_true]
      apply install
      intro j hj
      rcases hkmax j hj with rfl | hkj
      · exact Or.inr hb
      · exact Or.inr (beats_trans hb hkj)
    · simp only [hb, ite_false]
      constructor
      · intro u m hm
        obtain ⟨hmem, hmax⟩ := hw u m hm
        refine ⟨by simp [hmem], fun j hj => ?_⟩
        simp at hj
        rcases hj with hj | ⟨hji, huv⟩
        · exact hmax j hj
        · subst hji huv
          rw [hv] at hm; cases hm
          by_cases e : j = k
          · exact Or.inl e
          · exact Or.inr (beats_total e hb)
      · intro j u hj
        simp at hj
        rcases hj with hj | ⟨-, rfl⟩
        · exact hc j u hj
        · simp [hv]

theorem inv_fold (d : Nat → Nat) (ps : List (Nat × Nat)) :
    ∀ seen w, Inv d seen w → Inv d (seen ++ ps) (ps.foldl (resolveStep d) w) := by
  induction ps with
  | nil => intro seen w h; simpa using h
  | cons p ps ih =>
    intro seen w h
    have := ih (seen ++ [p]) _ (inv_step h p)
    simpa using this

/-- **Theorem 5b (the implementation computes the specification).** `resolve` gives a
cell to agent `i` exactly when `i` is its specified winner, and every proposed cell gets
a winner. Since `IsWinner` is order-free, the result does not depend on the order in which
proposals are scanned (the parallel and sequential paths agree). -/
theorem resolve_spec (d : Nat → Nat) (ps : List (Nat × Nat)) (v i : Nat) :
    resolve d ps v = some i ↔ IsWinner d ps v i := by
  have h := inv_fold d ps [] (fun _ => none) ⟨by simp, by simp⟩
  simp only [List.nil_append] at h
  constructor
  · exact h.1 v i
  · intro hi
    cases hr : resolve d ps v with
    | none => exact absurd hr (h.2 i v hi.1)
    | some k => rw [winner_unique (h.1 v k hr) hi]

/-- **Theorem 5c (one destination per agent).** When each agent proposes at most one
cell, an agent wins at most one cell. Together with 5a, no two agents enter one cell
and no agent enters two. -/
theorem winner_single_target {d : Nat → Nat} {ps : List (Nat × Nat)}
    (hp : (ps.map Prod.fst).Nodup) {i v v' : Nat}
    (h : IsWinner d ps v i) (h' : IsWinner d ps v' i) : v = v' := by
  have key : ∀ (l : List (Nat × Nat)), (l.map Prod.fst).Nodup → (i, v) ∈ l → (i, v') ∈ l → v = v' := by
    intro l
    induction l with
    | nil => simp
    | cons q l ih =>
      intro hn h1 h2
      simp only [List.map_cons, List.nodup_cons, List.mem_map] at hn
      simp only [List.mem_cons] at h1 h2
      rcases h1 with rfl | h1 <;> rcases h2 with h2 | h2
      · cases h2; rfl
      · exact absurd ⟨(i, v'), h2, rfl⟩ hn.1
      · subst h2; exact absurd ⟨(i, v), h1, rfl⟩ hn.1
      · exact ih hn.2 h1 h2
  exact key ps hp h.1 h'.1

end Abmseed.Schelling
