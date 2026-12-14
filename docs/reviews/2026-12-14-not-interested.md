# Review: "Not interested" button (PR #76)

Reviewer: a separate agent that did not write the code.

Checked and fine: migration 0015 drops the auto-named `user_state_key_check` from 0013 (run on Postgres 16: `tr.hidden` accepted, unknown keys rejected); hook order and stable `useLocal` fallback; hiding the top story promotes the next one.

Found and fixed:
1. Similar-story matching used the dismissed story's one-liner, so words like "inference", "training", "consumer" sank unrelated stories. Now only the dismissed name's distinctive words count, with more generic words ignored. Test: `lib/hidden.test.mjs` "a dismissed story's one-liner doesn't sink unrelated stories".
2. Renumbering ranks after hiding made every story below look like it moved up in "Since your last visit". `rank` now stays the shared ranking's; rows are numbered by position on the reader's radar.
