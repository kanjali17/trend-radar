# 2026-12-12: Invariants review

Goal: find every rule the code relies on without stating it, and prove it or find a counterexample.
The full table is in [docs/invariants.md](../invariants.md).

Counterexamples found and fixed, each with a test that fails on the old code:
- #29: one repo could split into two trends (clustering).
- #33: the monthly paid-API cap could be passed without bound by concurrent or killed runs (TLA+).
- #38: on a radar with more than 200 topics, old topics showed as "new since your last visit".
- #41: a topic's importance could jump up just because time passed.

Each PR had a separate reviewer agent. Its findings (an atomic bill-and-record step in the first TLA+
model, a stale fallback read, size-guessed truncation, future-dated items) were fixed before merge.
