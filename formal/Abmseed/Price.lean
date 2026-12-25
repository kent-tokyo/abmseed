/-!
# Search market: price rules, markdowns and buyer raises

Mirrors `PriceRule::price`, `markdown` and `raise_buyers` in
`crates/abmseed-market/src/config.rs` and `engine.rs`, and
`docs/market-engine.md`.

Money is a natural number. The code uses `u64` with a `u128` product in
`fraction`, and every result below is at most an input, so nothing overflows;
`saturating_add` before `min limit` agrees with addition on naturals.
-/

namespace Abmseed.Price

/-- `value * bps / 10000`, rounded down. -/
def fraction (value bps : Nat) : Nat := value * bps / 10000

theorem fraction_le {value bps : Nat} (h : bps ≤ 10000) : fraction value bps ≤ value := by
  unfold fraction
  have : value * bps ≤ value * 10000 := Nat.mul_le_mul_left _ h
  omega

theorem fraction_mono (value : Nat) {a b : Nat} (h : a ≤ b) : fraction value a ≤ fraction value b :=
  Nat.div_le_div_right (Nat.mul_le_mul_left _ h)

/-- `PriceRule::PostedPrice`. -/
def posted (ask buyer : Nat) : Option Nat :=
  if ask ≤ buyer then some ask else none

/-- `PriceRule::Bargaining { buyer_power_bps := power }`. -/
def bargain (power ask seller buyer : Nat) : Option Nat :=
  let upper := min ask buyer
  if seller ≤ upper then some (upper - fraction (upper - seller) power) else none

/-- **Theorem 7 (individual rationality).** A trade price is between the seller's
reservation and the lower of the ask and the buyer's reservation. -/
theorem posted_bounds {ask seller buyer price : Nat} (hs : seller ≤ ask)
    (h : posted ask buyer = some price) : seller ≤ price ∧ price ≤ ask ∧ price ≤ buyer := by
  unfold posted at h
  split at h
  · cases h; omega
  · cases h

theorem bargain_bounds {power ask seller buyer price : Nat} (hp : power ≤ 10000)
    (h : bargain power ask seller buyer = some price) :
    seller ≤ price ∧ price ≤ ask ∧ price ≤ buyer := by
  unfold bargain at h
  simp only at h
  split at h
  · have := fraction_le (value := min ask buyer - seller) hp
    cases h; omega
  · cases h

/-- **Theorem 8 (when bargaining fails).** With the listing invariant
`seller ≤ ask`, there is no price exactly when the buyer's reservation is below
the seller's. -/
theorem bargain_none_iff {power ask seller buyer : Nat} (hs : seller ≤ ask) :
    bargain power ask seller buyer = none ↔ buyer < seller := by
  unfold bargain
  simp only
  split <;> simp <;> omega

/-- **Theorem 9 (more buyer power never raises the price).** -/
theorem bargain_antitone {a b ask seller buyer pa pb : Nat} (hab : a ≤ b)
    (ha : bargain a ask seller buyer = some pa) (hb : bargain b ask seller buyer = some pb) :
    pb ≤ pa := by
  unfold bargain at ha hb
  simp only at ha hb
  split at ha
  · rename_i hu
    simp only [hu, ite_true] at hb
    have := fraction_mono (min ask buyer - seller) hab
    cases ha; cases hb; omega
  · cases ha

/-- One markdown. `below` is `markdown_below_reference_bps`. -/
def markdown (bps : Nat) (below : Option Nat) (ask reservation reference : Nat) : Nat :=
  let ref := max reference reservation
  let rate := match below with
    | some b => if ask ≤ ref then b else bps
    | none => bps
  let stop := if below.isSome ∧ ref < ask then ref else reservation
  max (ask - fraction ask rate) stop

/-- **Theorem 10 (markdowns).** An ask never rises and never falls below the
seller's reservation. -/
theorem markdown_bounds (bps : Nat) (below : Option Nat) {ask reservation reference : Nat}
    (h : reservation ≤ ask) :
    reservation ≤ markdown bps below ask reservation reference ∧
      markdown bps below ask reservation reference ≤ ask := by
  have key : ∀ rate stop : Nat, reservation ≤ stop → stop ≤ ask →
      reservation ≤ max (ask - fraction ask rate) stop ∧ max (ask - fraction ask rate) stop ≤ ask :=
    fun _ _ h1 h2 => ⟨Nat.le_trans h1 (Nat.le_max_right _ _),
      Nat.max_le.mpr ⟨Nat.sub_le _ _, h2⟩⟩
  unfold markdown
  simp only
  apply key
  · split
    · exact Nat.le_max_right _ _
    · exact Nat.le_refl _
  · split
    · rename_i hc; exact Nat.le_of_lt hc.2
    · exact h

/-- **Theorem 11 (anchoring).** An anchored ask above its reference does not jump
past the reference in one markdown. -/
theorem markdown_stops_at_reference (bps b : Nat) {ask reservation reference : Nat}
    (h : max reference reservation < ask) :
    max reference reservation ≤ markdown bps (some b) ask reservation reference := by
  unfold markdown
  simp only [Option.isSome_some, h, and_self, ite_true]
  exact Nat.le_max_right _ _

/-- A buyer's raise, as in `raise_buyers`. -/
def raise (bps reservation limit : Nat) : Nat :=
  let raised := min (reservation + fraction reservation bps) limit
  if reservation < raised then raised else reservation

/-- **Theorem 12 (buyer raises).** A reservation never falls and never passes the
buyer's limit. -/
theorem raise_bounds (bps : Nat) {reservation limit : Nat} (h : reservation ≤ limit) :
    reservation ≤ raise bps reservation limit ∧ raise bps reservation limit ≤ limit := by
  unfold raise
  simp only
  split <;> omega

end Abmseed.Price
