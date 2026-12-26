------------------------------- MODULE Ledger -------------------------------
(***************************************************************************)
(* Who holds each housing unit: crates/abmseed-housing model.rs on top of  *)
(* crates/abmseed-market SearchMarket. A tick lists units (resales and new *)
(* builds) while buyers arrive and leave, matches buyers one at a time in  *)
(* any order with every listing in sight and a posted price, then ages and *)
(* expires listings. The model keeps the two books the code keeps: the     *)
(* market's listings and the model's record of who is selling each one.    *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS Units, Buyers, Prices, MaxAge, MaxTick,
          Bug   \* "none", "keepSold" or "dropExpired"

VARIABLES phase, tick, serial,
          owned,     \* units with an owner who is not selling
          unbuilt,   \* units a developer has not built yet
          held,      \* unsold new builds kept off the market
          market,    \* the market's listings
          sales,     \* the model's record of each listing
          waiting,   \* buyers searching
          tried      \* buyers who already had their turn this tick

vars == <<phase, tick, serial, owned, unbuilt, held, market, sales, waiting, tried>>

Init ==
    /\ phase = "list" /\ tick = 0 /\ serial = 0
    /\ \E first \in SUBSET Units : owned = first /\ unbuilt = Units \ first
    /\ held = {} /\ market = {} /\ sales = {} /\ waiting = {} /\ tried = {}

List(u, p, resale) ==
    /\ phase = "list"
    /\ u \in IF resale THEN owned ELSE unbuilt
    /\ owned' = owned \ {u} /\ unbuilt' = unbuilt \ {u}
    /\ market' = market \cup {[id |-> serial, ask |-> p, age |-> 0]}
    /\ sales' = sales \cup {[id |-> serial, unit |-> u, resale |-> resale]}
    /\ serial' = serial + 1
    /\ UNCHANGED <<phase, tick, held, waiting, tried>>

Arrive(b, p) ==
    /\ phase = "list" /\ ~\E w \in waiting : w.id = b
    /\ waiting' = waiting \cup {[id |-> b, limit |-> p]}
    /\ UNCHANGED <<phase, tick, serial, owned, unbuilt, held, market, sales, tried>>

Leave(w) ==
    /\ phase = "list" /\ w \in waiting
    /\ waiting' = waiting \ {w}
    /\ UNCHANGED <<phase, tick, serial, owned, unbuilt, held, market, sales, tried>>

StartMatching ==
    /\ phase = "list" /\ phase' = "match" /\ tried' = {}
    /\ UNCHANGED <<tick, serial, owned, unbuilt, held, market, sales, waiting>>

Affordable(w) == {l \in market : l.ask <= w.limit}

(* The lowest price, then the lower listing ID. *)
Best(set) == CHOOSE l \in set :
    \A o \in set : l.ask < o.ask \/ (l.ask = o.ask /\ l.id <= o.id)

Turn(w) ==
    /\ phase = "match" /\ w \in waiting /\ w.id \notin tried
    /\ tried' = tried \cup {w.id}
    /\ IF Affordable(w) = {}
       THEN UNCHANGED <<owned, market, sales, waiting>>
       ELSE LET l == Best(Affordable(w))
            IN /\ waiting' = waiting \ {w}
               /\ market' = IF Bug = "keepSold" THEN market ELSE market \ {l}
               /\ sales' = {s \in sales : s.id # l.id}
               /\ owned' = owned \cup {s.unit : s \in {t \in sales : t.id = l.id}}
    /\ UNCHANGED <<phase, tick, serial, unbuilt, held>>

EndMatching ==
    /\ phase = "match" /\ \A w \in waiting : w.id \in tried
    /\ phase' = "expire"
    /\ UNCHANGED <<tick, serial, owned, unbuilt, held, market, sales, waiting, tried>>

Expire ==
    /\ phase = "expire" /\ tick < MaxTick
    /\ LET old == {l.id : l \in {m \in market : m.age + 1 >= MaxAge}}
           gone == {s \in sales : s.id \in old}
           back == {s.unit : s \in {t \in gone : t.resale}}
           kept == {s.unit : s \in {t \in gone : ~t.resale}}
       IN /\ market' = {[l EXCEPT !.age = @ + 1] : l \in {m \in market : m.id \notin old}}
          /\ sales' = sales \ gone
          /\ owned' = IF Bug = "dropExpired" THEN owned ELSE owned \cup back
          /\ held' = held \cup kept
    /\ phase' = "list" /\ tick' = tick + 1
    /\ UNCHANGED <<serial, unbuilt, waiting, tried>>

Next ==
    \/ \E u \in Units, p \in Prices, r \in BOOLEAN : List(u, p, r)
    \/ \E b \in Buyers, p \in Prices : Arrive(b, p)
    \/ \E w \in waiting : Leave(w) \/ Turn(w)
    \/ StartMatching \/ EndMatching \/ Expire

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* Properties                                                              *)
(***************************************************************************)
OnSale == {s.unit : s \in sales}

(* Every unit is in exactly one place. *)
EveryUnitOnce ==
    /\ owned \cup unbuilt \cup held \cup OnSale = Units
    /\ Cardinality(owned) + Cardinality(unbuilt) + Cardinality(held)
         + Cardinality(sales) = Cardinality(Units)

(* Each listing the market can sell has exactly one seller on record. *)
BooksAgree ==
    /\ {l.id : l \in market} = {s.id : s \in sales}
    /\ Cardinality(market) = Cardinality(sales)

(* With every listing in sight, no buyer is left beside one they can afford. *)
NoMissedTrade == phase = "expire" => \A w \in waiting : Affordable(w) = {}
=============================================================================
