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

def write (dir name : String) (lines : List String) : IO Unit :=
  IO.FS.writeFile (dir ++ "/" ++ name)
    ("# Generated by formal/Vectors.lean (formal/check-vectors.sh --write). Do not edit.\n"
      ++ "\n".intercalate lines ++ "\n")

def main (args : List String) : IO Unit := do
  let dir := args.headD "."
  write dir "core.txt" (sampleLines ++ boundaryLines ++ neighborLines)
  write dir "market.txt" (priceLines ++ loanLines ++ creditLines)
  write dir "models.txt" (trafficLines ++ antLines)
