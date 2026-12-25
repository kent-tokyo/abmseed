import Abmseed.Sum

/-!
# Voter model: consensus absorbs, and the number of ones is a martingale

Mirrors `Voter::step` in `crates/abmseed-models/src/voter.rs` and
`docs/model-specifications.md#voter-投票者モデル`.

A `w × h` torus is a function `s x y` of the cell; opinions are `0` or `1`.
Each cell independently copies the neighbor at one of 8 offsets. Its chance of
copying a one is (number of its neighbors holding one) / 8, so by linearity the
expected number of ones after a step is `(1/8) Σ_k (ones seen through offset k)`.
The theorem below shows that sum is `8 ×` the current number of ones. The
uniformity of the random draw itself is not proved here.
-/

namespace Abmseed.Voter

open Abmseed

theorem sumTo_head (n : Nat) (f : Nat → Nat) :
    sumTo (n + 1) f = f 0 + sumTo n (fun i => f (i + 1)) := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [sumTo_succ, ih, sumTo_succ]
    omega

/-- Rotating a cycle by one does not change its sum. -/
theorem sumTo_rotate_one (n : Nat) (f : Nat → Nat) :
    sumTo n (fun i => f ((i + 1) % n)) = sumTo n f := by
  cases n with
  | zero => rfl
  | succ n =>
    rw [sumTo_succ, sumTo_head n f]
    have inner : sumTo n (fun i => f ((i + 1) % (n + 1))) = sumTo n (fun i => f (i + 1)) :=
      sumTo_congr n _ _ (fun i hi => by rw [Nat.mod_eq_of_lt (by omega : i + 1 < n + 1)])
    rw [inner, Nat.mod_self]
    omega

theorem sumTo_rotate (n a : Nat) (f : Nat → Nat) :
    sumTo n (fun i => f ((i + a) % n)) = sumTo n f := by
  induction a generalizing f with
  | zero => exact sumTo_congr n _ _ (fun i hi => by rw [Nat.add_zero, Nat.mod_eq_of_lt hi])
  | succ a ih =>
    have step : ∀ i, (i + (a + 1)) % n = (((i + a) % n) + 1) % n := fun i => by
      rw [Nat.mod_add_mod, Nat.add_assoc]
    simp only [step]
    rw [ih (fun j => f ((j + 1) % n)), sumTo_rotate_one]

/-- Number of ones on the torus. -/
def ones (w h : Nat) (s : Nat → Nat → Nat) : Nat :=
  sumTo h (fun y => sumTo w (fun x => s x y))

/-- Every cell copies the cell `(dx, dy)` away. `-1` is `w - 1` or `h - 1`. -/
def shifted (w h dx dy : Nat) (s : Nat → Nat → Nat) : Nat → Nat → Nat :=
  fun x y => s ((x + dx) % w) ((y + dy) % h)

theorem ones_shifted (w h dx dy : Nat) (s : Nat → Nat → Nat) :
    ones w h (shifted w h dx dy s) = ones w h s := by
  unfold ones shifted
  rw [sumTo_rotate h dy (fun y => sumTo w (fun x => s ((x + dx) % w) y))]
  exact sumTo_congr h _ _ (fun y _ => sumTo_rotate w dx (fun x => s x y))

/-- The 8 offsets of `Grid::neighbors`, in its order. -/
def offsets (w h : Nat) : List (Nat × Nat) :=
  [(w - 1, h - 1), (0, h - 1), (1, h - 1), (w - 1, 0), (1, 0), (w - 1, 1), (0, 1), (1, 1)]

/-- **Theorem 13 (martingale).** Summed over the 8 equally likely offsets, the
number of ones is 8 times what it was. -/
theorem ones_martingale (w h : Nat) (s : Nat → Nat → Nat) :
    ((offsets w h).map (fun d => ones w h (shifted w h d.1 d.2 s))).sum = 8 * ones w h s := by
  simp only [offsets, List.map, ones_shifted, List.sum_cons, List.sum_nil]
  omega

/-- One step with each cell's offset chosen arbitrarily. -/
def step (w h : Nat) (choice : Nat → Nat → Nat × Nat) (s : Nat → Nat → Nat) :
    Nat → Nat → Nat :=
  fun x y => s ((x + (choice x y).1) % w) ((y + (choice x y).2) % h)

/-- **Theorem 14 (consensus is absorbing).** If every cell holds `v`, it still
does after a step, whatever the choices. -/
theorem consensus_absorbing {w h v : Nat} (hw : 0 < w) (hh : 0 < h)
    (choice : Nat → Nat → Nat × Nat) (s : Nat → Nat → Nat)
    (hs : ∀ x y, x < w → y < h → s x y = v) :
    ∀ x y, step w h choice s x y = v :=
  fun _ _ => hs _ _ (Nat.mod_lt _ hw) (Nat.mod_lt _ hh)

end Abmseed.Voter
