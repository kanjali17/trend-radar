<!-- Orchestrator note, added after the check. -->
> **How to read this.** The checker counted the 20 uncited `affects` and `claim_summary` fields as unsupported. Those rows were saved before migration 0008 added their source ids, and the web app already hides any field without valid ids (`citedText` in `apps/web/lib/citations.ts`), so readers never see them. The rate that describes **what readers see** is the "uncited fields left out" row: **88 of 89 claims supported or partially supported (98.9%), 74 of 89 fully supported (83.1%)**. The "[1, 2]" markers in pattern 7 are stripped at display time since PR #7.
>
> **Follow-ups from this check:** PR "Tighten the explainer and claim-check prompts" covers patterns 2, 3, 4 and 6 and the Quantum ECC verdict. The audit script now drops Hugging Face's embedded JSON (pattern 5). Patterns 8 (two papers clustered together) and 10 (opinion essays sent to claim checks) are listed in docs/ROADMAP.md.

# Launch hand-check: explainers and breakout claim checks (audit 2026-12-10)

Input: the `citation-audit` workflow output (copy in the project files as audit-2026-12-10.json) (10 explainers, 10 breakout claim checks, 113 claims, 39 sources; every source fetched with HTTP 200).
Each claim was checked only against the stored excerpts of the sources it cites. Nothing was fetched over the network.

Counting rule: an element with an empty `source_ids` list counts as **unsupported**, because the hard rule says every generated sentence must cite a stored source. That covers `affects` on all 10 explainers and `claim_summary` on all 10 breakouts. A second set of rates leaves these 20 uncited fields out, so you can see the quality of the cited claims on their own.

## Summary

| | Claims | Supported | Partial | Unsupported | Can't tell | Match rate (S+P)/(all−CT) | Strict rate S/(all−CT) |
|---|---|---|---|---|---|---|---|
| Explainers | 94 | 66 | 13 | 11 (10 uncited) | 4 | 79/90 = **87.8%** | 66/90 = **73.3%** |
| Claim checks | 19 | 8 | 1 | 10 (10 uncited) | 0 | 9/19 = **47.4%** | 8/19 = **42.1%** |
| **All** | **113** | **74** | **14** | **21** | **4** | 88/109 = **80.7%** | 74/109 = **67.9%** |
| All, uncited fields left out | 93 | 74 | 14 | 1 | 4 | 88/89 = 98.9% | 74/89 = 83.1% |

The rates are low mostly because 20 fields carry no citation. In the cited claims, only one is unsupported (Vidu-S3 "stereo views"). About one cited claim in six adds a detail that the source doesn't contain.

Breakout verdicts compared with their rows: 5 `checks_out` verdicts and 4 `unverified` verdicts match their rows. Only Quantum ECC (#10) is questionable (see below). The 4 `unverified` breakouts have no rows and no sources, which matches the spec's "no primary source → unverified" rule.

## Non-supported claims

### Explainers
- universal-brain | eli5[0] | partial | Calling the devices "sound, magnets, or light" adds "sound", which the sources never mention (none of the five devices records sound), and EEG's electrical recording is left out.
- universal-brain | takes[0] reddmachine | partial | The take drops "scary", and it turns the commenter's question ("does consumer hardware support...?") into a claim about whether devices "will ever" support it.
- universal-brain | affects | unsupported | No source_ids.
- theta | takes[2] vaibhavarduino | partial | The comment is about Weight Space Programming (the GPT-6 Astra / RikiyaT technique), not Theta. It says steering vectors gave the *same* results, not that WSP "failed compared to" them.
- theta | affects | unsupported | No source_ids.
- iDroid | summary[1] | partial | Wi-Fi/camera/gesture bugs are backed by source 47, but "SpringBoard" doesn't appear in the README excerpt (only "Home Screen").
- iDroid | legit_rows[2] | partial | "Hardware described, not emulated" is in the README. "Routing display to a framebuffer" and "HID event services" are not in the excerpt.
- iDroid | affects | unsupported | No source_ids.
- loopmap | summary[1] | partial | The README says it beats baselines "across 23 datasets on average", with larger margins on long sequences. "Dense geometry" and "SLAM benchmarks" are not in the excerpts.
- loopmap | legit_rows[0] | partial | The gist is supported, but "TDX" appears in no source (it looks invented or garbled), and neither do "dense geometry" or "SLAM".
- loopmap | affects | unsupported | No source_ids.
- cohere-transcribe-2.0 | eli5[2] | partial | Source 37 gives 397x real time for an unofficial Metal port on an M5 Pro. "Hours of audio in just seconds on a laptop" overstates that and generalises it.
- cohere-transcribe-2.0 | legit_rows[0] | can't tell | The comparison "Nano beats cohere-transcribe-03-2026 with a quarter of the parameters" would be in the nano model card prose, but the excerpt is all embedded JSON metadata and gets cut off before the prose.
- cohere-transcribe-2.0 | legit_rows[2] | partial | Timestamps, language detection and verbatim/clean modes are confirmed by tags and the chat template. "Dedicated encoder heads" is not in the excerpt.
- cohere-transcribe-2.0 | affects | unsupported | No source_ids.
- Vidu-S3 | summary[0] | partial | Only the Pro backbones are MoE; the Mini backbones are dense (19B / 12.8B), so "powered by mixture-of-experts backbones" overstates it.
- Vidu-S3 | summary[1] | unsupported | Real-time and offline inference are supported, but no S3 source mentions "synchronized stereo views for spatial interaction". It looks carried over from Vidu S2 ("...and spatial video generation").
- Vidu-S3 | affects | unsupported | No source_ids.
- MFlashKV | eli5[2] | partial | Nothing in the sources says "without needing pricier hardware". The repo requires Hopper-class GPUs or an Ascend 950 and a dedicated NVMe controller.
- MFlashKV | legit_rows[2] | partial | Takeover does preserve data, but the README also warns that writes overwrite raw blocks and can make the filesystem unmountable, so "erases or overwrites data" is partly true and the row reads as a full rebuttal.
- MFlashKV | affects | unsupported | No source_ids.
- CROSSBOW | affects | unsupported | No source_ids.
- OpticsLab | summary[1] | can't tell | This cites only the HF paper page (56), whose excerpt is cut off before the abstract. The arXiv abstract (55) does state it ("best model ... around half").
- OpticsLab | eli5[2] | can't tell | Same problem: it cites only 56, and the abstract text is outside the excerpt.
- OpticsLab | legit_rows[0] | can't tell | Same problem: it cites only 56. Also, the source says "the best model", not "top models".
- OpticsLab | affects | unsupported | No source_ids.
- WeMM-Embedding-Omni | summary[1] | partial | The source says "in-house tasks across real-world WeChat applications ... substantial gains". "Proving effective in production" overstates that.
- WeMM-Embedding-Omni | affects | unsupported | No source_ids.

### Breakout claim checks
- #10 Quantum ECC | claim_summary | unsupported | No source_ids.
- #9 Google AI Ultra | claim_summary | unsupported | No source_ids.
- #8 Anthropic Explore | claim_summary | unsupported | No source_ids, and no primary source was looked for.
- #7 Nvidia warnings | claim_summary | unsupported | No source_ids (source 82 would support it).
- #6 .NET Framework flaw | claim_summary | unsupported | No source_ids. A vendor advisory or CVE would obviously exist, but none was found or linked.
- #5 Universal Brain | claim_summary | unsupported | No source_ids (source 65 would support it).
- #4 Theta | claim_rows[1] | partial | Source 79 backs "navigating the latent space" and "2.8x fewer steps than Adam to 66%". "Competitive performance on benchmarks like CIFAR-10" is not in the source (66% is a low target).
- #4 Theta | claim_summary | unsupported | No source_ids.
- #3 Frontier AI bill | claim_summary | unsupported | No source_ids. The "may restrict publication of open weights" angle is not in the post title, and the bill PDF the post links to was not fetched.
- #2 Water and electricity | claim_summary | unsupported | No source_ids (source 77 would support it).
- #1 AI executives | claim_summary | unsupported | No source_ids. It is an opinion piece, so a claim check doesn't really apply.

## Verdict consistency
- **#10 Quantum ECC = checks_out is questionable.** The row's Finding is accurate. But the Claim as written ("quantum computers can crack Bitcoin's ECC in 21 seconds using 13 machines") presents as fact what the paper calls an upper-bound *estimate* for hypothetical "fast-clock superconducting" networked machines. Leaving that qualifier out makes `overstated` the better verdict.
- The other `checks_out` verdicts (#9, #7, #5, #4, #2) match their rows. #4 has one partial row, and that row doesn't change the verdict.
- 9 of the 10 explainers are `verified` (iDroid is `mixed`). For CROSSBOW, OpticsLab, WeMM, LoopMap and Theta, every "verified" row rests only on the authors' own abstract, README or model card. No independent evidence is cited.

## Patterns
1. **Uncited fields get through the validator.** `affects` (10/10 explainers) and `claim_summary` (10/10 breakouts) always have empty source_ids, and they would be shown. Either require citations on them or treat them as display metadata and say so in the spec. As things stand, they break the hard rule.
2. **Most legit-check claims are strawmen.** Examples: "Ready for everyday use as a daily driver", "Requires virtualizing Apple hardware", "Offloading erases the host's data", "Smaller variants struggle", "Tasks require subjective LLM evaluators", "Decoders can reconstruct fine details by increasing query density". These are not claims from the hype. The model made them up so the source could refute them, which inflates "verified" and doesn't do the "hype vs. primary source" comparison the spec asks for.
3. **The legit check is circular for research releases.** For papers, the only sources are the authors' own pages, so "verified" means "the authors say so". No skeptic sources or independent replications are used, and the Vidu row says "consumer hardware: verified" even though the GitHub source itself lists 8 NVIDIA GPUs with ≥32 GB VRAM each for the bundled configs.
4. **Small embellishments in summaries and ELI5s.** Examples: SpringBoard, framebuffer/HID, "TDX", SLAM, stereo views, "sound", "in production", "competitive performance", "hours of audio in seconds", "without pricier hardware". Numbers are copied faithfully; the extra details are names and superlatives.
5. **Fetching Hugging Face pages loses the content.** HF model cards and paper pages (sources 36, 38, 44, 52, 56) are mostly embedded JSON (chat templates, comment threads), so the prose gets cut at 6000 chars. As a result the model cited the HF paper page for OpticsLab when the arXiv abstract (55) had the text. Strip JSON or prefer arXiv and README text before truncating.
6. **Takes are paraphrased, not quoted, and they sharpen.** Hedged questions (reddmachine, orbis-tertius "Am I missing something?") become assertions. A comment about a different technique (WSP) is shown as criticism of Theta. A Cohere Research PM's launch comment (lxrogers) appears as an independent "take" without his role. Every take was attributed to the right HN author, though.
7. **Inline citation markers leak into the text.** Theta text contains "[1, 2]", "[8]", "[4]", "[5]". These are the model's own numbering and don't match source_ids (25, 21, 22), so the UI would show two conflicting citation systems.
8. **Problems with source kind and topic.** The Nvidia "primary" source is TechCrunch, not the 10-Q itself. WeMM-Embedding-Omni's "origin" source (53) is a different paper (OmniDeBERTa), so clustering merged two papers, and one ELI5 sentence cites it.
9. **Discussion threads are not cited for technical numbers.** All the numbers (113k hours, 55.0/65.3%, 397x, 1.77% WER, 65.4 MMEB-v3, 13/37 machines, 0.33 Wh) cite primary sources. HN items are cited only for takes and anecdotal bug reports. Good.
10. **Unverified breakouts don't look for an obvious primary source.** The bill PDF and the .NET advisory were not fetched, and an opinion essay (#1) was sent to claim checking at all.
