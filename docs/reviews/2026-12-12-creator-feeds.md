# Review: creator feeds on X (PR #57)

A separate reviewer agent checked the PR for correctness against the hard rules and invariants.

| Finding | Severity | Fix |
|---|---|---|
| A post linking several things (a roundup) gave link keys that merged unrelated topics and split one repo across two topics | Blocking | Posts give a key only when they link exactly one thing; subscribe and newsletter links never count. Test: `test_no_key_ends_up_in_two_topics_after_a_roundup` |
| Creator posts' likes put their chatty titles in the top 3, which turned a launch (35.7) into evergreen (21.0) | Blocking | X and Bluesky posts never set event type or category. Same repro now scores 37.2 as a launch |
| Two creator posts could make a 30-day-old topic "stuck" on the scorecard | Should fix | Scorecard counts free sources only |
| A creator post plus a Bluesky post counted as two sources | Should fix | X and Bluesky are one "social" family |
| A 26h window with 2 groups and 3 runs bought some posts twice | Minor | Window matches the rotation (18h by default) |
| Creator upserts write `views = NULL` over a breakout's stored count | Minor | Not fixed; the rail reads likes and reposts |

Checked and fine: creator posts never back a verdict or become the origin; spend is checked before each search, capped per run and written to `job_runs`; nothing runs or spends when not due; the breakout search is not skipped because of creator posts.
