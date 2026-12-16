/-!
# Market: inventory accounting over any event sequence

Mirrors `Market::next_event` in `crates/abmseed-models/src/economy.rs` and
`docs/model-specifications.md#market-離散イベント市場`.

Event ordering (time, priority, registration number), rescheduling and
cancellation decide *which* events are processed; they do not change how one
processed event updates the counters. The theorem is therefore stated for every
finite sequence of processed events, so it covers every order the queue can produce,
including `run_until` and `leave`.
-/

namespace Abmseed.Market

/-- A processed event. `buy` is a purchase attempt by some buyer (the id does not
affect the counters). -/
inductive Event where
  | restock (quantity : Nat)
  | buy

structure Stats where
  stock : Nat
  sold : Nat
  missed : Nat
  supplied : Nat
  restocks : Nat
  processed : Nat

def Stats.initial (stock : Nat) : Stats :=
  { stock, sold := 0, missed := 0, supplied := 0, restocks := 0, processed := 0 }

/-- One processed event, as in `Market::next_event`. -/
def apply (s : Stats) : Event → Stats
  | .restock q =>
    { s with stock := s.stock + q, supplied := s.supplied + q,
             restocks := s.restocks + 1, processed := s.processed + 1 }
  | .buy =>
    if s.stock > 0 then
      { s with stock := s.stock - 1, sold := s.sold + 1, processed := s.processed + 1 }
    else
      { s with missed := s.missed + 1, processed := s.processed + 1 }

def run (s : Stats) (events : List Event) : Stats :=
  events.foldl apply s

/-- The two accounting identities. -/
def Balanced (initial : Nat) (s : Stats) : Prop :=
  s.stock + s.sold = initial + s.supplied ∧ s.processed = s.sold + s.missed + s.restocks

theorem apply_balanced {initial : Nat} {s : Stats} (h : Balanced initial s) (e : Event) :
    Balanced initial (apply s e) := by
  unfold Balanced at *
  cases e with
  | restock q => simp only [apply]; omega
  | buy =>
    by_cases hs : s.stock > 0
    · simp only [apply, hs, ite_true]; omega
    · simp only [apply, hs, ite_false]; omega

theorem run_balanced {initial : Nat} (events : List Event) :
    ∀ s, Balanced initial s → Balanced initial (run s events) := by
  induction events with
  | nil => intro s h; exact h
  | cons e es ih => intro s h; exact ih _ (apply_balanced h e)

/-- **Theorem 6 (inventory is conserved).** After any sequence of processed events,
`stock + sold = S₀ + supplied`, and every processed event is a sale, a miss or a restock. -/
theorem inventory_conserved (initial : Nat) (events : List Event) :
    (run (Stats.initial initial) events).stock + (run (Stats.initial initial) events).sold
      = initial + (run (Stats.initial initial) events).supplied ∧
    (run (Stats.initial initial) events).processed
      = (run (Stats.initial initial) events).sold + (run (Stats.initial initial) events).missed
        + (run (Stats.initial initial) events).restocks :=
  run_balanced events _ (by simp [Balanced, Stats.initial])

end Abmseed.Market
