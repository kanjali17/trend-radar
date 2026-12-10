# Contributing

Trend Radar is built by kanjali17 with a team of AI agents. These rules keep every change small, reviewed and easy to trace. They follow the same system as the Recall project.

Read [CLAUDE.md](CLAUDE.md) (the spec) and [docs/ROADMAP.md](docs/ROADMAP.md) (where things stand) before you start.

## How we split the work

- Every change gets its own branch and its own pull request. Never commit straight to `main`.
- Keep pull requests small. One idea per PR. If the description needs the word "also", it is probably two PRs.
- Someone other than the author reviews: a person, or a separate reviewer agent that did not write the code.
- The author merges after review and green CI. Agents merge their own PRs once CI is green and their review and QA pass. They do not ask first.
- When a PR depends on another open PR, branch from that PR's branch and set it as the base.

## Agents

AI agents follow everything here, plus:

1. **Claim first.** Post a claim in [#4, Agent coordination](https://github.com/kanjali17/trend-radar/issues/4) before starting, naming the files or areas you will touch. Read the latest claims so two agents never edit the same files at once. Post a "Done" line when the PR is up.
2. **Team loop.** For anything bigger than a small fix, run the loop:
   - an orchestrator frames the goal and splits the work along file boundaries;
   - reviewers (backend, frontend, spec, QA/UX, code quality) find problems and prove each one with a run;
   - engineers fix in parallel, one worktree each, each fix with a test;
   - a judge who wrote none of the code reviews the merged diff;
   - QA checks the result on the Vercel preview or the live site in a real browser, not only in tests.
   Loop until the phase's acceptance check in CLAUDE.md section 9 passes.
3. **Never** hit paid APIs in tests or CI, commit secrets, or handle the owner's tokens or passwords. Ask before adding a paid service.
4. Write what you found in `docs/reviews/<date>-<topic>.md` when a review round finishes, and add decisions to DECISIONS.md.

## Run it locally

```sh
pip install -r jobs/requirements-dev.txt
python -m pytest -q jobs/tests                  # pipeline tests (set TEST_DATABASE_URL for the Postgres ones)

cd apps/web && npm ci
npm run lint                                    # eslint
npx next typegen && npx tsc --noEmit            # types
npm test                                        # lib unit tests
npm run build                                   # production build
```

CI runs the same commands, and a PR cannot merge until they pass.

## Make a branch

Start from an up-to-date `main`. Name the branch so the other person can guess what is in it: a short verb, the issue number and a few words, such as `fix-12-stale-heat`, or a short topic such as `scorecard`. Lowercase words joined by hyphens. Branches made by tools, such as `claude/...`, keep the name the tool gives them.

## Commit

Commit in small steps that each leave the build working. Write the first line as an instruction ("Add", "Fix", "Show"), start with a capital letter, leave off the full stop, and keep it under about 70 characters. Use plain words a user could follow, with no `feat:` prefixes and no emoji. If the reason is not obvious, add a short body that says why.

## Open a pull request

1. Push your branch and open a PR against `main`, unless you branched from another PR.
2. Title it like a commit's first line.
3. Fill in the template: **What**, **Why** (`Closes #12` only if it finishes the issue, otherwise `Part of #12`), **How to test**, and the checklist.
4. Request a review, wait for CI, and answer every review comment with a change or a reply.
5. After review and green CI, merge and delete the branch.

## Style

- Small files with one main job each.
- Names that say what a thing is.
- A short comment only where the reason is not obvious. Skip comments that repeat the code.
- No clever tricks. If it was hard to write, rewrite it so it is easy to read.
- Docs in plain words: sentence-case headings, active voice, no em dashes.

## Decisions

When you make a choice someone might later ask "why?" about, add a dated entry to DECISIONS.md in the same PR.
