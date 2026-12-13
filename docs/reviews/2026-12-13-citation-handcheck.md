# Launch hand-check: explainers and breakout claim checks (audit 2026-12-13)

Input: today's `citation-audit` output (`explainers.json`: 18 explainers) and the 10 items with type "breakout" from the earlier run today (`breakouts_and_old.json`). That makes 155 claims, citing 80 distinct sources: 76 fetched with HTTP 200, 4 blocked with HTTP 403 (Techmeme 206 and 211, Bloomberg 208 and 210).
I checked each claim only against the stored excerpts of the sources it cites, and fetched nothing over the network.

Counting rule: same as 2026-12-10. This time every element carries at least one source id and no id is missing, so no claim counts as unsupported just for being uncited. `affects` and `claim_summary` now cite sources, which closes pattern 1 from the last check.

## Summary

| | Claims | Supported | Partial | Unsupported | Can't tell | Match rate (S+P)/(all−CT) | Strict rate S/(all−CT) |
|---|---|---|---|---|---|---|---|
| Explainers | 130 | 95 | 19 | 2 | 14 | 114/116 = **98.3%** | 95/116 = **81.9%** |
| Claim checks | 25 | 22 | 3 | 0 | 0 | 25/25 = **100%** | 22/25 = **88.0%** |
| **All** | **155** | **117** | **22** | **2** | **14** | 139/141 = **98.6%** | 117/141 = **83.0%** |

Two cited claims are unsupported, and both say the opposite of their source (Theta legit row, iDroid ELI5). 13 of the 14 "can't tell" claims belong to the two news topics whose only sources are blocked pages. Partials cluster in ELI5 (8 of 31 ELI5 sentences) and summaries (5 of 29). Takes are the cleanest field (19 of 20 supported).

## Non-supported claims

### Explainers
- openai-misses-product-revenue-goal-by-42-report-says | summary[0] | can't tell | Both cited sources (206 Techmeme, 208 Bloomberg) are HTTP 403 block pages. The stored Techmeme title matches the claim, but the excerpt does not.
- openai-misses-product-revenue-goal-by-42-report-says | summary[1] | can't tell | Cites only 206 (403). Nothing readable mentions GPT-6.2 Astra's reception or a new model launch.
- openai-misses-product-revenue-goal-by-42-report-says | eli5[0] | can't tell | Cites 206 and 208, both 403.
- openai-misses-product-revenue-goal-by-42-report-says | eli5[1] | can't tell | Cites only 206 (403).
- openai-misses-product-revenue-goal-by-42-report-says | legit_rows[0] | can't tell | Cites 206 and 208, both 403. The "confirmed" finding rests on pages nobody could read.
- openai-misses-product-revenue-goal-by-42-report-says | legit_rows[1] | can't tell | Cites only 206 (403).
- openai-misses-product-revenue-goal-by-42-report-says | affects | partial | The HN comment (209) backs "investors" (fundraising, IPO). "Enterprise AI buyers" relies on the blocked pages.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | summary[0] | can't tell | Both sources (210 Bloomberg, 211 Techmeme) are 403. The Techmeme title names Virgin Atlantic, Ryanair, Jet2 and Apexx.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | summary[1] | can't tell | Both sources are 403. "About 500K" at Ryanair appears in the Techmeme title, but "roughly 75,000 at Jet2" appears in no stored text, not even a title.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | eli5[0] | can't tell | Both sources are 403.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | eli5[1] | can't tell | Both sources are 403.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | legit_rows[0] | can't tell | Cites only 211 (403).
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | legit_rows[1] | can't tell | Both sources are 403. The 75,000 Jet2 figure has no readable source.
- jet2-joins-ryanair-flagging-third-party-breach-of-passenger | affects | can't tell | Both sources are 403.
- theta | summary[0] | partial | The sources say models are "compared, refined, and optimized" in latent space. Theta works on a network's weights, not on "model architectures".
- theta | eli5[0] | partial | "Helps developers improve how models perform" overstates it. Refinement only recovers part of the accuracy lost in reconstruction (ResNet-50: 60.4% to 67.4%, original 76.3%).
- theta | legit_rows[0] | unsupported | The finding says the authors "do not claim to replace traditional training". The cited comment (232) quotes the authors saying that sampling from the latent "may make training of neural networks practically obsolete". The finding contradicts its own source.
- theta | takes[2] | partial | Only "they haven't tested the technique on > 3B models" is about Theta. The rest of the comment (weak results on large models, steering vectors as an alternative) is about weight space programming with Astra, a different technique.
- vidu-s3 | legit_rows[0] | partial | The finding drops a key qualifier. Source 120 says "on multiple consumer GPUs", and its quick start lists 8 NVIDIA GPUs with at least 32 GB VRAM each.
- qwen-svg | summary[0] | partial | No source calls Qwen-SVG a "vision-language model". The README describes a code-based representation, and comment 104 says it is unclear whether a model was released at all.
- qwen-svg | eli5[0] | partial | Editable in design software and "intermediate translator" are backed by 101 and 102. "Blurry pixel images like most AI" is not in any source.
- qwen-svg | legit_rows[1] | partial | Cites only one commenter (101) who talks about SVG in general and has not tried this model. He also says many models' SVG output is too complex to edit by hand, which cuts against the finding.
- idroid | eli5[0] | unsupported | "Uses a small program to translate instructions" contradicts the README: "no CPU emulation", "no instruction translation". ikernel answers system calls; it does not translate instructions.
- mflashkv | eli5[0] | partial | The sources say HBM capacity is a constraint. "Forces the model to slow down" is not stated.
- mflashkv | eli5[1] | partial | It is an SSD, not a "hard drive". "Without needing extra expensive memory chips" is not in the sources, and 123 requires Hopper-class GPUs or an Ascend 950.
- mflashkv | legit_rows[0] | can't tell | Cites only arXiv 124, whose excerpt is filled by the 358-name author list and stops at "To mitigate HBM capacity". The HF paper page (125) has the sentence but is not cited here.
- loopmap | summary[1] | partial | Same as on 2026-12-10. The README says it outperforms baselines "across 23 datasets on average" with larger margins on long sequences. No source reports SLAM results.
- loopmap | legit_rows[0] | partial | Same problem: "SLAM" appears only as a feature (keyframe SLAM), not as a benchmark.
- openface | summary[1] | partial | SHA-256 Merkle trees are in 175. "Protecting users from derivative or altered versions" comes from comment 177, which asks all model sites to publish hashes and doesn't mention OpenFace. "Critical" is added.
- nanolize | eli5[1] | partial | "Keeping them working exactly as they did before" overstates "preserve all (selected) behaviors". The same page (128) has a comment warning that passing the frozen checks is not proof of a drop-in replacement.
- nanolize | eli5[2] | partial | Fewer tokens and lower cost are supported. "Run faster" is not.
- gemini-transcribe-1 | summary[0] | partial | The blog splits the launch: Transcribe Live 1 handles real-time streaming and voice agents, and Transcribe 1 handles pre-recorded batch audio. The summary gives both jobs to Transcribe 1.
- gemini-transcribe-1 | eli5[0] | partial | Same conflation: "live conversations" belong to Transcribe Live 1.
- gemini-transcribe-1 | eli5[1] | partial | Custom terms are supported. "Much more accurate than basic transcription tools" is not.
- gemini-transcribe-1 | legit_rows[0] | partial | The claim and finding both give voice-agent streaming to Transcribe 1. The source gives it to Transcribe Live 1.

### Breakout claim checks
- #28 Pixel art games | claim_summary | partial | Cites only the HN story (194), whose excerpt is the title and a link. "By adhering to specific design rules" is in the article (195), which is not cited.
- #24 Crush v1.0 | claim_rows[1] | partial | "Terminal-based coding agent that works with pretty much any model" is supported. MCP support does not appear in the release-page excerpt.
- #24 Crush v1.0 | claim_summary | partial | Cites only the HN story (187), a title plus links. "A new command-line tool" is wrong: the release notes describe v1.0.0 as a "somewhat symbolic" milestone for an existing tool.

## Verdict consistency
- **Cohere Transcribe 2.0 = verified is wrong.** Neither legit row cites an official page. Row 0 cites one HN comment (118), and row 1 cites an unofficial third-party Metal port (114) that is stored with kind `primary`. The model cards (113, 115) are in the source list but no row uses them. Under the rule this should be `too_early` or `mixed` until a row cites the model card.
- **MiniMax-M4 / MFlashKV = verified is weak.** Its only row cites arXiv 124, and that excerpt is cut off before the claim. The source is official, but the stored text can't back the verdict. The topic is also named "MiniMax-M4" under the slug `mflashkv`.
- **Theta = verified is questionable.** Row 0's finding contradicts its source (see above). The hype claim it waves away ("practically obsolete") came from the authors themselves, which points to `mixed`.
- **Vidu S3 = verified is questionable.** It rests on one row that drops "multiple" consumer GPUs. The same README lists 8 GPUs with at least 32 GB VRAM each.
- The other 10 `verified` verdicts each have at least one row citing the project's own GitHub, model card, paper page or blog: ACE-Music, Universal Brain, Qwen-SVG, Lean US Law, Grog3D, LoopMap, OpenFace, Pawn, Nanolize, GPT-6.3 Astra and Gemini Transcribe 1. As on 2026-12-10, most of these only confirm that the authors say so. iDroid `mixed` matches its rows. The two `too_early` verdicts (OpenAI revenue, Apexx breach) are right, since every source behind them is blocked.
- Breakouts: the 7 `checks_out` verdicts match their rows. #23 is the one that is independently checked (Artificial Analysis), and #22 rests only on OpenAI's self-reported benchmarks. Of the 3 `unverified`, #29 is an Ask HN question with no claim to check. #21 and #25 link to a Substack post and a news story that were never fetched.

## Patterns
1. **Blocked or garbled pages still get cited.** All 14 "can't tell" claims cite a 403 block page or an arXiv excerpt filled by its author list. HF paper pages store the abstract with a space between every letter (125, 128). Treat 403s and "Are you a robot" / "Attention Required" pages as unavailable and keep them out of the generation prompt. For arXiv, store the abstract from the API rather than the HTML page. Also note that the two news topics passed the two-source rule only because Techmeme and Bloomberg relay the same WSJ or FT story.
2. **The "verified needs a primary source" rule is not enforced in code.** Cohere got `verified` from an HN comment and an unofficial port. Source `kind` is set by position, not by who published it: a third-party repo becomes `primary`, and Techmeme becomes `origin`. A post-generation check that downgrades `verified` when no row cites an official origin or primary page would catch this.
3. **Legit-check claims are questions or the authors' own marketing.** Examples: "Is Vidu S3 capable of...?", "Could this replace Whisper-v3?", "Does this model solve...?", "It is designed to handle complex coding". The 2026-12-10 strawman pattern has turned into rows that restate the press release. When a real hype claim does turn up (Theta's "practically obsolete"), the finding misattributes it.
4. **ELI5 sentences add details that aren't in the sources.** 9 of 31 ELI5 sentences are partial or unsupported: "translate instructions", "blurry pixel images", "hard drive", "expensive memory chips", "run faster", "exactly as before", "much more accurate". Sibling products get merged (Gemini Transcribe and Transcribe Live). LoopMap's "SLAM" carried over unchanged from the last check because the explainer was not regenerated. The prompt should tell the model to simplify the wording without adding facts, and to keep named products apart.
5. **Breakout checks lean on the HN title instead of the linked page.** #24 and #28 cite only the HN story (a title plus a link) for their summaries, although the fetched article is in the source set. #21 and #25 never fetched their linked articles, and an Ask HN question (#29) was sent to claim checking. Cite the linked article, and skip posts that make no claim.
