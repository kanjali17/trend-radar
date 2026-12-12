---------------------------- MODULE Budget ----------------------------
(* The paid-API spend cap (spec section 8, jobs/budget.py).
   Jobs run concurrently (trends, breakouts, signal, explain each have their own
   GitHub Actions concurrency group) and each run may be killed by a timeout.
   Mode "old": a run reads month-to-date spend once at start, keeps its own spend in
               memory and writes it to job_runs only when it finishes.
   Mode "new": every paid call's cost is written to job_runs as soon as it is known,
               and every check re-reads month-to-date spend from the database.
   Costs are whole cents. A call's real cost can exceed the estimate it was checked with. *)
EXTENDS Naturals, FiniteSets

CONSTANTS Jobs, Limit, Est, Costs, MaxRuns, Mode

VARIABLES
  persisted,   \* sum of job_runs.cost_usd this month (what the next check reads)
  truespend,   \* what the providers actually billed
  phase,       \* per job: "idle" | "running" | "checked"
  seen,        \* per job: month-to-date read at start (old mode)
  spent,       \* per job: spend of the current run held in memory
  runs         \* per job: runs started so far

vars == <<persisted, truespend, phase, seen, spent, runs>>
MaxCost == CHOOSE c \in Costs : \A d \in Costs : d <= c

Init == /\ persisted = 0 /\ truespend = 0
        /\ phase = [j \in Jobs |-> "idle"] /\ seen = [j \in Jobs |-> 0]
        /\ spent = [j \in Jobs |-> 0] /\ runs = [j \in Jobs |-> 0]

Start(j) == /\ phase[j] = "idle" /\ runs[j] < MaxRuns
            /\ phase' = [phase EXCEPT ![j] = "running"]
            /\ seen' = [seen EXCEPT ![j] = persisted]
            /\ spent' = [spent EXCEPT ![j] = 0]
            /\ runs' = [runs EXCEPT ![j] = @ + 1]
            /\ UNCHANGED <<persisted, truespend>>

\* Budget.can_spend(Est) passes
Check(j) == /\ phase[j] = "running"
            /\ IF Mode = "old" THEN seen[j] + spent[j] + Est <= Limit
                               ELSE persisted + Est <= Limit
            /\ phase' = [phase EXCEPT ![j] = "checked"]
            /\ UNCHANGED <<persisted, truespend, seen, spent, runs>>

\* The paid call happens and Budget.record(cost) runs
Pay(j) == /\ phase[j] = "checked"
          /\ \E c \in Costs :
               /\ truespend' = truespend + c
               /\ spent' = [spent EXCEPT ![j] = @ + c]
               /\ persisted' = IF Mode = "new" THEN persisted + c ELSE persisted
          /\ phase' = [phase EXCEPT ![j] = "running"]
          /\ UNCHANGED <<seen, runs>>

\* store.finish_job(..., budget.spent)
Finish(j) == /\ phase[j] = "running"
             /\ persisted' = IF Mode = "old" THEN persisted + spent[j] ELSE persisted
             /\ phase' = [phase EXCEPT ![j] = "idle"]
             /\ UNCHANGED <<truespend, seen, spent, runs>>

\* Actions timeout or runner loss: finish_job never runs
Crash(j) == /\ phase[j] # "idle"
            /\ phase' = [phase EXCEPT ![j] = "idle"]
            /\ UNCHANGED <<persisted, truespend, seen, spent, runs>>

Next == \E j \in Jobs : Start(j) \/ Check(j) \/ Pay(j) \/ Finish(j) \/ Crash(j)
Spec == Init /\ [][Next]_vars

\* The claim: overspend is at most one call per concurrently running job.
BoundedOverspend == truespend <= Limit + Cardinality(Jobs) * MaxCost
\* What the database says matches what was billed, whenever no paid call is in flight.
LedgerHonest == (\A j \in Jobs : phase[j] = "idle") => persisted = truespend
=============================================================================
