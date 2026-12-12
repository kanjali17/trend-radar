# Formal models

Small models of the parts of Trend Radar where an interleaving or a crash can break a rule that tests
alone would not catch. The full list of invariants and how each was checked is in
[docs/invariants.md](../docs/invariants.md).

## Budget.tla: the monthly spend cap

Run with TLC (Java 11+):

```sh
curl -sSLo /tmp/tla2tools.jar https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar
cd formal
java -cp /tmp/tla2tools.jar tlc2.TLC -deadlock -config Budget_old_bound.cfg Budget.tla   # counterexample
java -cp /tmp/tla2tools.jar tlc2.TLC -deadlock -config Budget_old.cfg Budget.tla         # counterexample
java -cp /tmp/tla2tools.jar tlc2.TLC -deadlock -config Budget_new.cfg Budget.tla         # no error
```

- `Budget_old_bound.cfg`: the design before the ledger. TLC finds a 15-step trace where job 2 starts
  while job 1 is mid-run, both see $0 spent, and together they bill 18 against a limit of 10.
- `Budget_old.cfg`: also checks `LedgerHonest`. A run killed by its timeout never writes its spend,
  so job_runs under-reports by the whole run and the next run spends it again. Repeated timeouts make
  the overspend unbounded.
- `Budget_new.cfg`: costs are written per call and every check re-reads job_runs. The provider bills
  before `record()` runs, and a run can be killed in between. TLC explores all 11.4M states (2 jobs,
  3 runs each, crashes anywhere, calls costing more than their estimate) and finds no violation of
  `truespend <= Limit + (jobs + killed) * MaxCost` or of `LedgerHonest`: the overspend is at most one
  call per running job plus the single in-flight call of each killed run, instead of its whole spend.
