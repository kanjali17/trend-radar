## What

<!-- What changed, in a sentence or two. -->

## Why

<!-- The reason for the change. Link the issue, for example "Closes #12" or "Part of #12". -->

## How to test

<!-- The exact commands to run and what the reviewer should see. For UI changes, the preview URL and what to click. -->

```sh
python -m pytest -q jobs/tests
cd apps/web && npm run lint && npx next typegen && npx tsc --noEmit && npm test && npm run build
```

## Checklist

- [ ] Tests, lint, types and build pass
- [ ] New logic has a test
- [ ] Every new generated sentence, row or take still cites a stored source
- [ ] Checked on the Vercel preview (UI changes)
- [ ] DECISIONS.md has an entry if I made a choice someone might ask "why?" about
- [ ] Docs updated if behavior changed
- [ ] Claim and "Done" posted in #4 (agents)
