import Abmseed

/-!
# Test vectors from the definitions that the theorems are about

`lake exe vectors <dir>` writes `core.txt`, `market.txt` and `models.txt`. The
copies committed next to the Rust tests are read by `lean_vectors.rs` in each
crate, so a change to either side fails a test. Inputs are pseudo-random but
fixed; the outputs come from the definitions in `Abmseed/`.
-/

open Abmseed

/-- SplitMix64 finalizer, as `mix` in `abmseed-core`. -/
def mix (z : UInt64) : UInt64 :=
  let z := (z ^^^ (z >>> 30)) * 0xbf58476d1ce4e5b9
  let z := (z ^^^ (z >>> 27)) * 0x94d049bb133111eb
  z ^^^ (z >>> 31)

def draw (seed tick id stream : Nat) : UInt64 :=
  let key := mix (mix (seed.toUInt64 ^^^ 0x9e3779b97f4a7c15) ^^^ tick.toUInt64)
  mix (key ^^^ (stream.toUInt64 <<< 32) ^^^ id.toUInt64)

partial def sampleFrom (x : UInt64) (bound : Nat) : Nat :=
  let word := x.toNat % Sample.words
  if Sample.accept bound word then Sample.result bound word
  else sampleFrom (mix (x + 0x9e3779b97f4a7c15)) bound

def sample (seed tick id stream bound : Nat) : Nat :=
  sampleFrom (draw seed tick id stream) bound

/-- Input number `k` of case `case`, below `bound`. -/
def pick (case k bound : Nat) : Nat := (draw 0x1ea4 case k 0).toNat % bound

/-- Money of very different sizes. -/
def money (case k : Nat) : Nat := pick case k 1000000 * 2 ^ pick case (k + 100) 30

def line (fields : List String) : String := " ".intercalate fields

def num (n : Nat) : String := toString n

def opt : Option Nat → String
  | some v => toString v
  | none => "-"

def sampleLines : List String :=
  (List.range 300).map fun c =>
    let seed := pick c 1 (2 ^ 64)
    let tick := pick c 2 1000000
    let id := pick c 3 (2 ^ 32)
    let stream := pick c 4 (2 ^ 32)
    -- Large bounds reject most often.
    let bound := match c % 3 with
      | 0 => 1 + pick c 5 100
      | 1 => 1 + pick c 5 (2 ^ 32 - 1)
      | _ => 2 ^ 31 + 1 + pick c 5 1000
    line ["sample", num seed, num tick, num id, num stream, num bound,
      num (sample seed tick id stream bound)]

def boundaryLines : List String :=
  let kinds : List (String × Lattice.Boundary) :=
    [("periodic", .periodic), ("fixed", .fixed), ("reflective", .reflective),
     ("absorbing", .absorbing)]
  kinds.flatMap fun (name, b) =>
    [1, 2, 3, 7].flatMap fun (len : Nat) =>
      (List.range 33).map fun k =>
        let value : Int := Int.ofNat k - 16
        let out := match Lattice.resolve b value (Int.ofNat len) with
          | some r => toString r
          | none => "-"
        line ["boundary", name, toString value, num len, out]

def neighborLines : List String :=
  [(3, 3), (3, 5), (5, 3), (4, 4), (7, 6)].flatMap fun (w, h) =>
    (List.range (w * h)).map fun cell =>
      let ns := Lattice.neighbors w h (cell % w) (cell / w)
      line (["neighbors", num w, num h, num cell] ++ ns.map fun p => num (p.2 * w + p.1))

def priceLines : List String :=
  (List.range 200).flatMap fun c =>
    -- Small values so that equal prices and failed trades are common.
    let big := c % 4 == 0
    let v := fun k => if big then money c k else pick c k 50
    let ask := v 1
    let seller := pick c 2 (ask + 1)
    let buyer := v 3
    let power := pick c 4 10001
    let reference := v 5
    let bps := pick c 6 10001
    let below := if c % 3 == 0 then none else some (pick c 7 10001)
    let limit := buyer + v 8
    [line ["posted", num ask, num seller, num buyer, opt (Price.posted ask buyer)],
     line ["bargain", num power, num ask, num seller, num buyer,
       opt (Price.bargain power ask seller buyer)],
     line ["markdown", num bps, opt below, num ask, num seller, num reference,
       num (Price.markdown bps below ask seller reference)],
     line ["raise", num bps, num buyer, num limit, num (Price.raise bps buyer limit)]]

def loanLines : List String :=
  (List.range 150).map fun c =>
    let principal := money c 11
    let rate := match c % 3 with
      | 0 => 0
      | 1 => 1 + pick c 12 20000
      | _ => 1 + pick c 12 1000000
    let periods := 1 + pick c 13 36
    let start := Finance.Loan.new principal rate periods
    let step := fun (acc : Finance.Loan × List String) (_ : Nat) =>
      let l := acc.1
      (l.pay, acc.2 ++ [num l.due, num l.charged, num l.principal])
    let out := (List.range periods).foldl step (start, [])
    line (["loan", num principal, num rate, num periods, num start.payment] ++ out.2)

partial def stepDown (p payment rate periods : Nat) : Nat :=
  if p > 0 && Finance.annuity p rate periods > payment then stepDown (p - 1) payment rate periods
  else p

/-- `max_principal`. -/
def maxPrincipal (payment rate periods : Nat) : Nat :=
  if rate = 0 then payment * periods
  else
    let p := payment * (Finance.one - Finance.discount rate periods) * Finance.rateScale
      / (rate * Finance.one)
    stepDown p payment rate periods

def creditLines : List String :=
  (List.range 200).map fun c =>
    let rate := if c % 4 == 0 then 0 else 1 + pick c 21 20000
    let periods := 1 + pick c 22 480
    let share := pick c 23 10001
    let ltv := if c % 5 == 0 then 10000 else pick c 24 10001
    let cash := money c 25 % 1000000000000
    let income := pick c 26 10000000
    let maxLoan := maxPrincipal (income * share / 10000) rate periods
    line ["credit", num rate, num periods, num share, num ltv, num cash, num income,
      num (Finance.maxPrice ltv cash maxLoan)]

structure Road where
  pos : Array Nat
  speeds : Array Nat

def roadStart (length cars seed : Nat) : Road :=
  let cells := (List.range cars).foldl
    (fun (a : Array Nat) i => a.swapIfInBounds i (i + sample seed 0 i 115 (length - i)))
    (Array.range length)
  let pos := ((cells.toList.take cars).mergeSort fun a b => decide (a ≤ b)).toArray
  ⟨pos, Array.replicate cars 0⟩

def roadStep (length maxSpeed slowdown seed tick : Nat) (r : Road) : Road :=
  let n := r.pos.size
  let speeds := Array.ofFn (n := n) fun i =>
    let i := i.val
    let gap := if n = 1 then length - 1
      else (r.pos[Traffic.ahead n i]! + length - r.pos[i]! - 1) % length
    Traffic.speed r.speeds[i]! maxSpeed gap (decide (sample seed tick i 15 100 < slowdown))
  ⟨r.pos.mapIdx fun i p => (p + speeds[i]!) % length, speeds⟩

def trafficLines : List String :=
  (List.range 60).map fun c =>
    let length := 2 + pick c 31 40
    let cars := 1 + pick c 32 length
    let maxSpeed := 1 + pick c 33 6
    let slowdown := pick c 34 101
    let seed := pick c 35 (2 ^ 64)
    let steps := 1 + pick c 36 30
    let road := (List.range steps).foldl
      (fun r t => roadStep length maxSpeed slowdown seed t r) (roadStart length cars seed)
    line (["traffic", num length, num cars, num maxSpeed, num slowdown, num seed, num steps]
      ++ road.pos.toList.map num ++ road.speeds.toList.map num)

def turnOf : Char → Nat
  | 'R' => 1
  | 'U' => 2
  | 'L' => 3
  | _ => 0

def antLines : List String :=
  (List.range 40).map fun c =>
    let w := 3 + pick c 41 6
    let h := 3 + pick c 42 6
    let rules := ["RL", "LR", "RLLR", "NRUL", "LLRR"]
    let letters := rules[c % rules.length]!.toList
    let rule : Lattice.Rule := ⟨w, h, letters.length, fun k => turnOf letters[k]!⟩
    let count := 1 + pick c 43 3
    let ants : List Lattice.Ant := (List.range count).map fun i =>
      ⟨pick c (50 + i) w, pick c (60 + i) h, pick c (70 + i) 4⟩
    let steps := 1 + pick c 44 150
    let turnAll := fun (s : Lattice.Cells × List Lattice.Ant) =>
      s.2.foldl (fun (acc : Lattice.Cells × List Lattice.Ant) a =>
        let out := Lattice.step rule (acc.1, a)
        -- Freeze the cells: a chain of closures would grow with every move.
        let frozen := (Array.range (w * h)).map out.1
        ((fun i => frozen[i]!), acc.2 ++ [out.2])) (s.1, [])
    let final := (List.range steps).foldl (fun s _ => turnAll s) ((fun _ => 0), ants)
    let shown := fun (a : Lattice.Ant) => [num a.x, num a.y, num a.heading]
    line (["ant", num w, num h, String.ofList letters, num steps, num count]
      ++ ants.flatMap shown ++ final.2.flatMap shown
      ++ (List.range (w * h)).map fun i => num (final.1 i))

/-- `Sandpile`: grains dropped where `sample` says, toppled until stable. -/
partial def settle (w h : Nat) (t : Sandpile.Table) (cells : Array Nat) (avalanche : Nat)
    (area : Array Bool) : Sandpile.Table × Nat × Array Bool :=
  match cells.back? with
  | none => (t, avalanche, area)
  | some c =>
    let cells := cells.pop
    if t.h c < 4 then settle w h t cells avalanche area
    else
      let x := c % w
      let y := c / w
      let near := [(decide (0 < x), c - 1), (decide (x + 1 < w), c + 1), (decide (0 < y), c - w),
        (decide (y + 1 < h), c + w)]
      let found := (near.filter fun p => p.1).map Prod.snd
      let next := Sandpile.topple (w * h) (fun _ j => if found.contains j then 1 else 0) c t
      -- Freeze the heights: a chain of closures would grow with every toppling.
      let frozen := (Array.range (w * h)).map next.h
      let next : Sandpile.Table := ⟨fun i => frozen[i]!, next.lost⟩
      settle w h next (cells.push c ++ found.toArray) (avalanche + 1) (area.set! c true)

def sandpileLines : List String :=
  (List.range 40).map fun c =>
    let w := 1 + pick c 81 6
    let h := 1 + pick c 82 6
    let seed := pick c 83 (2 ^ 64)
    let steps := 1 + pick c 84 120
    let start : Sandpile.Table := ⟨fun _ => 0, 0⟩
    let (table, avalanche, area) := (List.range steps).foldl
      (fun (s : Sandpile.Table × Nat × Array Bool) t =>
        let cell := sample seed t 0 20 (w * h)
        let dropped : Sandpile.Table :=
          ⟨fun i => s.1.h i + (if i = cell then 1 else 0), s.1.lost⟩
        let frozen := (Array.range (w * h)).map dropped.h
        settle w h ⟨fun i => frozen[i]!, dropped.lost⟩ #[cell] 0 (Array.replicate (w * h) false))
      (start, 0, #[])
    line (["sandpile", num w, num h, num seed, num steps, num table.lost, num avalanche,
      num (area.toList.filter id).length] ++ (List.range (w * h)).map fun i => num (table.h i))

def cascadeLines : List String :=
  (List.range 60).map fun c =>
    let n := 1 + pick c 91 24
    let low := pick c 92 (n / 4 + 1)
    let high := low + pick c 93 (n - low + 1)
    let seed := pick c 94 (2 ^ 64)
    let steps := pick c 95 (n + 2)
    let t := (Array.range n).map fun i => low + sample seed 0 i 25 (high - low + 1)
    let a := (List.range steps).foldl
      (fun (a : Array Bool) _ =>
        let next := Cascade.step n (fun i => t[i]!) (fun i => a[i]!)
        (Array.range n).map next)
      (Array.replicate n false)
    line (["cascade", num n, num low, num high, num seed, num steps]
      ++ a.toList.map fun b => num (if b then 1 else 0))

def auctionLines : List String :=
  (List.range 60).map fun c =>
    let buyers := 1 + pick c 101 8
    let sellers := 1 + pick c 102 8
    let maxPrice := 1 + pick c 103 100
    let budget := c % 3 != 0
    let seed := pick c 104 (2 ^ 64)
    let steps := 1 + pick c 105 200
    let limits := (Array.range (buyers + sellers)).map fun i =>
      1 + sample seed 0 i 226 maxPrice
    let start := (Auction.empty, List.range (buyers + sellers))
    let final := (List.range steps).foldl
      (fun (s : Auction.Book × List Nat) tick =>
        if s.2.isEmpty then s else
        let trader := s.2.getD (sample seed tick 0 26 s.2.length) 0
        let price := fun low high => low + sample seed tick 0 126 (high - low + 1)
        let book := if trader < buyers then
            Auction.buy s.1 trader (price 1 (if budget then limits[trader]! else maxPrice))
          else
            Auction.sell s.1 trader (price (if budget then limits[trader]! else 1) maxPrice)
        let waiting := match book.trades with
          | (b, a, _) :: _ =>
            if book.trades.length > s.1.trades.length then s.2.filter fun t => t != b && t != a
            else s.2
          | [] => s.2
        (book, waiting))
      start
    let trades := final.1.trades.reverse
    let surplus := trades.foldl
      (fun (acc : Int) t => acc + Int.ofNat limits[t.1]! - Int.ofNat limits[t.2.1]!) 0
    line (["auction", num buyers, num sellers, num maxPrice, num (if budget then 1 else 0),
      num seed, num steps, toString surplus] ++ trades.map fun t => num t.2.2)

partial def targetsOf (ends : Array Nat) (seed tick m attempt : Nat) (found : List Nat) :
    List Nat :=
  if found.length = m then found else
  let target := ends[sample seed tick attempt 22 ends.size]!
  targetsOf ends seed tick m (attempt + 1)
    (if found.contains target then found else found ++ [target])

def attachmentLines : List String :=
  (List.range 40).map fun c =>
    let m := 1 + pick c 111 4
    let nodes := m + 1 + pick c 112 30
    let seed := pick c 113 (2 ^ 64)
    let clique := (List.range (m + 1)).flatMap fun a =>
      (List.range' (a + 1) (m - a)).flatMap fun b => [a, b]
    let start : Attachment.Net := ⟨clique, fun v => if v ≤ m then m else 0⟩
    let grown := (List.range (nodes - (m + 1))).foldl
      (fun (g : Attachment.Net) tick =>
        Attachment.add g (m + 1 + tick) (targetsOf g.ends.toArray seed tick m 0 [])) start
    line (["attachment", num nodes, num m, num seed] ++ (List.range nodes).map (num ∘ grown.deg)
      ++ grown.ends.map num)

def cultureLines : List String :=
  (List.range 40).map fun c =>
    let w := 2 + pick c 121 4
    let h := 1 + pick c 122 4
    let features := 1 + pick c 123 5
    let traits := 2 + pick c 124 4
    let seed := pick c 125 (2 ^ 64)
    let steps := 1 + pick c 126 12
    let n := w * h
    let start := (Array.range (n * features)).map fun i => sample seed 0 i 423 traits
    let final := (List.range (steps * n)).foldl
      (fun (v : Array Nat) k =>
        let tick := k / n
        let event := k % n
        let site := sample seed tick event 23 n
        let x := site % w
        let y := site / w
        let near := [(decide (0 < x), site - 1), (decide (x + 1 < w), site + 1), (decide (0 < y), site - w),
          (decide (y + 1 < h), site + w)]
        let found := (near.filter fun p => p.1).map Prod.snd
        let other := found.getD (sample seed tick event 123 found.length) 0
        let of := fun s => (List.range features).map fun f => v[s * features + f]!
        let a := of site
        let b := of other
        let same := Culture.shared a b
        if same = features then v else
        let accept := sample seed tick event 223 features
        let pick := sample seed tick event 323 (features - same)
        let a' := (Culture.interact a b accept pick).toArray
        (List.range features).foldl (fun v f => v.set! (site * features + f) a'[f]!) v)
      start
    line (["culture", num w, num h, num features, num traits, num seed, num steps]
      ++ final.toList.map num)

def dilemmaLines : List String :=
  (List.range 40).map fun c =>
    let w := 3 + pick c 131 5
    let h := 3 + pick c 132 5
    let cooperators := pick c 133 101
    let temptation := 100 + pick c 134 200
    let seed := pick c 135 (2 ^ 64)
    let steps := 1 + pick c 136 10
    let n := w * h
    let start := (Array.range n).map fun i =>
      if sample seed 0 i 28 100 ≥ cooperators then 1 else 0
    let around := fun cell =>
      (Lattice.neighbors w h (cell % w) (cell / w)).map (fun p => p.2 * w + p.1) ++ [cell]
    let final := (List.range steps).foldl
      (fun (s : Array Nat) _ =>
        let scores := (Array.range n).map fun cell =>
          let cooperating := ((around cell).filter fun i => s[i]! = 0).length
          cooperating * (if s[cell]! = 0 then 100 else temptation)
        (Array.range n).map fun cell =>
          Social.imitate s[cell]! ((around cell).map fun i => (s[i]!, scores[i]!)))
      start
    line (["dilemma", num w, num h, num cooperators, num temptation, num seed, num steps]
      ++ final.toList.map num)

def write (dir name : String) (lines : List String) : IO Unit :=
  IO.FS.writeFile (dir ++ "/" ++ name)
    ("# Generated by formal/Vectors.lean (formal/check-vectors.sh --write). Do not edit.\n"
      ++ "\n".intercalate lines ++ "\n")

def main (args : List String) : IO Unit := do
  let dir := args.headD "."
  write dir "core.txt" (sampleLines ++ boundaryLines ++ neighborLines)
  write dir "market.txt" (priceLines ++ loanLines ++ creditLines)
  write dir "models.txt" (trafficLines ++ antLines ++ sandpileLines ++ cascadeLines
    ++ auctionLines ++ attachmentLines ++ cultureLines ++ dilemmaLines)
