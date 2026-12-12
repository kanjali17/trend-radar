# Morning Edition benchmark

The second headline fits on the first phone screen in this replay. It previously required 238 CSS pixels of scrolling. No reliable speed difference was established. The desktop already fit both headlines.

## Observations

Numbers show the median and range of five measured runs per build and width. A sixth run per combination warmed each build and was discarded.

| Width | Build | Scroll to second headline, px | Story button bottom, px | Verdict bottom, px | Navigation to lead, ms | Click to evidence, ms |
|---|---|---:|---:|---:|---:|---:|
| 390 | Draft 21491ce | 238 (238–238) | 842 (842–842) | 775 (775–775) | 162 (147–164) | 103 (99–104) |
| 390 | Revision | 0 (0–0) | 608 (608–608) | 548 (548–548) | 156 (146–162) | 101 (97–103) |
| 1440 | Draft 21491ce | 0 (0–0) | 655 (655–655) | 588 (588–588) | 148 (132–164) | 102 (97–103) |
| 1440 | Revision | 0 (0–0) | 618 (618–618) | 558 (558–558) | 144 (126–159) | 97 (96–98) |

## What changed

An unscored browser layout profile at 390 × 844 found the illustration occupied its own 156px row and the paragraph took 221px. The new illustration shares the kicker row and the cited sentence takes 110px. The lead shrank from 705px to 470px even with the new audience line. The second headline bottom moved from y=1082 to y=837. Only seven pixels remain on this example, so longer names and larger type can push the second story below the fold.

## Method and limits

Two local Next production builds served the same partial replay of 44 real topics, ten breakouts, Signal and one reconstructed explainer. No production database, paid call or network throttle. Each width alternated prior and revised builds in Playwright Chromium using a fresh context per navigation, reduced motion, one reader at a time, and warm servers. Load averages were 5.88, 5.94 and 5.18 on eight logical cores. A separate Swift build and indexing were active.

The harness waits for the lead action, document fonts and two animation frames. Then it clicks through to a panel, waits for a source link, checks the heading and verifies the referenced URLs. The timings include automation overhead. They do not measure human comprehension or Vercel network behavior. The ranges overlap, the sample is small and no runtime bottleneck was isolated, so timing is inconclusive.

All 20 measured runs matched GPT-6.3 Astra, Universal Brain Model and all three reference URLs. Zero HTTP errors, console errors, uncaught page exceptions or horizontal overflow were recorded during the benchmark. The full route audit is separate. The Vercel preview requires authentication.

Run with Playwright available to Node and two builds serving the same snapshot:

```sh
node scripts/qa/edition_benchmark.mjs http://127.0.0.1:4391 http://127.0.0.1:4392
```
