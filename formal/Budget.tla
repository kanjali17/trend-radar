---------------------------- MODULE Budget ----------------------------
(* The paid-API spend cap (spec section 8, jobs/budget.py).
   Jobs run concurrently (trends, breakouts, signal, explain each have their own
   GitHub Actions concurrency group) and each run may be killed by a timeout.
   Mode "old": a run reads month-to-date spend once at start, keeps its own spend in
               memory and writes it to job_runs only when it finishes.
   Mode "new": every paid call's cost is written to job_runs as soon as it is known,
               and every check re-reads month-to-date spend from the database.
   Costs are whole cents. A call's real cost can exceed the estimate it was checked with.
   The provider bills (Bill) before the job records the cost (Record), and a run can be
   killed between the two, so a billed call can go unrecorded in either mode. *)
EXTENDS Naturals, FiniteSets

CONSTANTS Jobs, Limit, Est, Costs, MaxRuns, Mode

VARIABLES
  persisted,   \* sum of job_runs.cost_usd this month (what the next check reads)
  truespend,   \* what the providers actually billed
  phase,       \* per job: "idle" | "running" | "checked"
  seen,        \* per job: month-to-date read at start (old mode)
  spent,       \* per job: spend of the current run held in memory
  runs,        \* per job: runs started so far
  owed,        \* per job: cost billed but not yet recorded
  killed       \* runs killed with a billed, unrecorded call

vars == <<persisted, truespend, phase, seen, spent, runs, owed, killed>>
MaxCost == CHOOSE c \in Costs : \A d \in Costs : d <= c

Init == /\ persisted = 0 /\ truespend = 0
        /\ phase = [j \in Jobs |-> "idle"] /\ seen = [j \in Jobs |-> 0]
        /\ spent = [j \in Jobs |-> 0] /\ runs = [j \in Jobs |-> 0]
        /\ owed = [j \in Jobs |-> 0] /\ killed = 0

Start(j) == /\ phase[j] = "idle" /\ runs[j] < MaxRuns
            /\ phase' = [phase EXCEPT ![j] = "running"]
            /\ seen' = [seen EXCEPT ![j] = persisted]
            /\ spent' = [spent EXCEPT ![j] = 0]
            /\ runs' = [runs EXCEPT ![j] = @ + 1]
            /\ UNCHANGED <<persisted, truespend, owed, killed>>

\* Budget.can_spend(Est) passes
Check(j) == /\ phase[j] = "running"
            /\ IF Mode = "old" THEN seen[j] + spent[j] + Est <= Limit
                               ELSE persisted + Est <= Limit
            /\ phase' = [phase EXCEPT ![j] = "checked"]
            /\ UNCHANGED <<persisted, truespend, seen, spent, runs, owed, killed>>

\* The provider bills the call
Bill(j) == /\ phase[j] = "checked"
           /\ \E c \in Costs : /\ truespend' = truespend + c
                                /\ owed' = [owed EXCEPT ![j] = c]
           /\ phase' = [phase EXCEPT ![j] = "billed"]
           /\ UNCHANGED <<persisted, seen, spent, runs, killed>>

\* Budget.record(cost): in memory, and in "new" mode also in job_runs
Record(j) == /\ phase[j] = "billed"
             /\ spent' = [spent EXCEPT ![j] = @ + owed[j]]
             /\ persisted' = IF Mode = "new" THEN persisted + owed[j] ELSE persisted
             /\ owed' = [owed EXCEPT ![j] = 0]
             /\ phase' = [phase EXCEPT ![j] = "running"]
             /\ UNCHANGED <<truespend, seen, runs, killed>>

\* store.finish_job(..., budget.spent)
Finish(j) == /\ phase[j] = "running"
             /\ persisted' = IF Mode = "old" THEN persisted + spent[j] ELSE persisted
             /\ phase' = [phase EXCEPT ![j] = "idle"]
             /\ UNCHANGED <<truespend, seen, spent, runs, owed, killed>>

\* Actions timeout or runner loss: finish_job never runs
Crash(j) == /\ phase[j] # "idle"
            /\ phase' = [phase EXCEPT ![j] = "idle"]
            /\ killed' = IF phase[j] = "billed" THEN killed + 1 ELSE killed
            /\ owed' = [owed EXCEPT ![j] = 0]
            /\ UNCHANGED <<persisted, truespend, seen, spent, runs>>

Next == \E j \in Jobs : Start(j) \/ Check(j) \/ Bill(j) \/ Record(j) \/ Finish(j) \/ Crash(j)
Spec == Init /\ [][Next]_vars

\* The claim: spend passes the cap by at most one call per running job, plus the one call each
\* killed run had billed but not recorded.
BoundedOverspend == truespend <= Limit + (Cardinality(Jobs) + killed) * MaxCost
\* job_runs is short of what was billed only by calls in flight or lost with a killed run.
LedgerHonest == truespend - persisted <= (Cardinality(Jobs) + killed) * MaxCost
=============================================================================
