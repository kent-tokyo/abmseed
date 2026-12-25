----------------------------- MODULE EventQueue -----------------------------
(***************************************************************************)
(* The discrete-event Market: crates/abmseed-core Schedule and             *)
(* crates/abmseed-models Market. Events are ordered by (time, priority,    *)
(* registration number). Deliveries, purchases, leaving and run_until are  *)
(* interleaved in every possible order; purchase delays are arbitrary.     *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Buyers, InitialStock, MaxTime, Delays, MaxRestocks

VARIABLES now,       \* simulation clock
          queue,     \* pending events
          serial,    \* next registration number
          active,    \* buyers that have not left
          target,    \* run_until boundary in progress, or NoTarget
          stock, sold, missed, supplied, restocks

vars == <<now, queue, serial, active, target, stock, sold, missed, supplied, restocks>>

NoTarget == MaxTime + 100

Restock == 0   \* priorities
Buy == 1

Before(a, b) ==
    \/ a.time < b.time
    \/ a.time = b.time /\ a.prio < b.prio
    \/ a.time = b.time /\ a.prio = b.prio /\ a.serial < b.serial

Head == CHOOSE e \in queue : \A o \in queue \ {e} : Before(e, o)

Purchase(t, id, s) == [time |-> t, prio |-> Buy, serial |-> s, buyer |-> id]
Delivery(t, s) == [time |-> t, prio |-> Restock, serial |-> s, buyer |-> 0]

(* Every buyer starts with one reservation, registered in id order. *)
Init ==
    /\ now = 0 /\ serial = Buyers + 1 /\ active = 1..Buyers /\ target = NoTarget
    /\ \E d \in [1..Buyers -> Delays] : queue = {Purchase(d[i], i, i) : i \in 1..Buyers}
    /\ stock = InitialStock /\ sold = 0 /\ missed = 0 /\ supplied = 0 /\ restocks = 0

Deliver(t) ==
    /\ target = NoTarget /\ restocks < MaxRestocks
    /\ t >= now /\ t <= MaxTime
    /\ queue' = queue \cup {Delivery(t, serial)}
    /\ serial' = serial + 1 /\ restocks' = restocks + 1
    /\ UNCHANGED <<now, active, target, stock, sold, missed, supplied>>

Leave(id) ==
    /\ target = NoTarget /\ id \in active
    /\ active' = active \ {id}
    /\ queue' = {e \in queue : e.buyer # id}
    /\ UNCHANGED <<now, serial, target, stock, sold, missed, supplied, restocks>>

(* next_event, either on its own or as a step of run_until. *)
Pop ==
    /\ queue # {} /\ Head.time <= MaxTime
    /\ target = NoTarget \/ Head.time <= target
    /\ LET e == Head IN
       /\ now' = e.time
       /\ IF e.prio = Restock
          THEN /\ stock' = stock + 1 /\ supplied' = supplied + 1
               /\ queue' = queue \ {e}
               /\ UNCHANGED <<serial, sold, missed>>
          ELSE /\ IF stock > 0
                  THEN stock' = stock - 1 /\ sold' = sold + 1 /\ UNCHANGED missed
                  ELSE missed' = missed + 1 /\ UNCHANGED <<stock, sold>>
               /\ \E d \in Delays :
                    queue' = (queue \ {e}) \cup {Purchase(e.time + d, e.buyer, serial)}
               /\ serial' = serial + 1
               /\ UNCHANGED supplied
    /\ UNCHANGED <<active, target, restocks>>

(* A boundary before the clock is rejected by the code: no step for it. *)
StartRunUntil(t) ==
    /\ target = NoTarget /\ t >= now /\ t <= MaxTime
    /\ target' = t
    /\ UNCHANGED <<now, queue, serial, active, stock, sold, missed, supplied, restocks>>

FinishRunUntil ==
    /\ target # NoTarget
    /\ IF queue = {} THEN TRUE ELSE Head.time > target
    /\ now' = target /\ target' = NoTarget
    /\ UNCHANGED <<queue, serial, active, stock, sold, missed, supplied, restocks>>

Next ==
    \/ \E t \in 0..MaxTime : Deliver(t) \/ StartRunUntil(t)
    \/ \E id \in 1..Buyers : Leave(id)
    \/ Pop \/ FinishRunUntil

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* Properties                                                              *)
(***************************************************************************)
NothingInThePast == \A e \in queue : e.time >= now

OneReservationEach ==
    \A id \in 1..Buyers :
        LET mine == {e \in queue : e.buyer = id}
        IN IF id \in active THEN \E e \in mine : mine = {e} ELSE mine = {}

InventoryConserved == stock + sold = InitialStock + supplied

TotalOrder == \A a, b \in queue : a # b => Before(a, b) # Before(b, a)

ClockMonotonic == [][now' >= now]_vars

(* A purchase is never processed while a delivery for that instant waits. *)
DeliveriesFirst ==
    [][sold' + missed' > sold + missed =>
          ~\E e \in queue : e.prio = Restock /\ e.time <= now']_vars

(* Events that run_until leaves queued are strictly after the boundary. *)
RunUntilIsComplete ==
    [][target # NoTarget /\ target' = NoTarget =>
          \A e \in queue : e.time > target]_vars
=============================================================================
