# Trend Radar Phase 1 dry run

**Run 1:** fetched 1072 items, 964 new topics, 0 updated
- hn: ok (92 items)
- reddit: FAILED: HTTPStatusError: Client error '403 Blocked' for url 'https://www.reddit.com/r/MachineLearning/top.json?t=day&limit=50&raw_json=1'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/403
- github: ok (200 items)
- hf: ok (150 items)
- arxiv: ok (300 items)
- rss: ok (330 items)

**Run 2:** fetched 1071 items, 0 new topics, 964 updated
- hn: ok (91 items)
- reddit: FAILED: HTTPStatusError: Client error '403 Blocked' for url 'https://www.reddit.com/r/MachineLearning/top.json?t=day&limit=50&raw_json=1'
For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/403
- github: ok (200 items)
- hf: ok (150 items)
- arxiv: ok (300 items)
- rss: ok (330 items)

## Checks
- Items stored: 1068 (unique source+id keys: 1068)
- Topics: 964 total, **22 multi-source (visible)**
- Duplicate slugs: 0
- Items in more than one topic: 0

## Visible topics (source_count >= 2), by heat

| # | Heat | Status | Category | Sources | Name | One-liner | Items |
|---|---|---|---|---|---|---|---|
| 1 | 100 | peaking | Models | github,hf | Vidu-S3 | The open-source repository for Vidu S3: Real-Time Interaction, Editing, and Code-Driven Ga | hf: GensPI/Vidu-S3<br>github: shengshu-ai/Vidu-S3 |
| 2 | 92 | peaking | Models | github,hf | ACE-Music-V1-Flash | ACE Music V1 Flash: text to whole songs on your own computer, streamed faster than they pl | github: ACE-Music/ACE-Music-V1-Flash<br>hf: ACE-Music/ACE-Music-V1-Flash |
| 3 | 83 | peaking | Models | github,hf | universal-brain | Universal Brain Model: a single foundation model for EEG, MEG, iEEG, fMRI and fNIRS | github: facebookresearch/universal-brain<br>hf: facebook/universal-brain-base |
| 4 | 75 | peaking | Models | github,hf | theta | Theta - a foundation model of neural networks | hf: weightspacelabs/theta-3B<br>github: weightspacelabs/theta |
| 5 | 67 | peaking | Companies | hn,news | OpenAI reportedly sees major revenue slowdown | OpenAI Misses Product Revenue Goal by 42%, Report Says | hn: OpenAI reportedly sees major revenue slowdown<br>news: OpenAI reportedly sees major revenue slowdown<br>hn: OpenAI Misses Product Revenue Goal by 42%, Report Says |
| 6 | 58 | peaking | Tools | github,hf | Qwen-SVG |  | github: QwenLM/Qwen-SVG<br>hf: Qwen-SVG: Unified Vision-Language-Audio Generation via Pure Code Repre |
| 7 | 50 | peaking | Tools | news | Virgin Atlantic, Ryanair, Jet2 say customer data was affected by a… | Jet2 Joins Ryanair Flagging Third-Party Breach of Passenger Data | news: Jet2 Joins Ryanair Flagging Third-Party Breach of Passenger Data<br>news: Virgin Atlantic, Ryanair, Jet2 say customer data was affected by a bre |
| 8 | 42 | peaking | Tools | github,hn | openface | OpenFace – A permanent archive for open-source AI models | github: openface-ai/openface<br>hn: OpenFace – A permanent archive for open-source AI models |
| 9 | 33 | peaking | Models | arxiv,hf | grog3d | Grog3D: 3D Grounded Generation of Complete Scenes from Sparse Views | hf: facebook/grog3d<br>arxiv: Grog3D: 3D Grounded Generation of Complete Scenes from Sparse Views |
| 10 | 25 | peaking | Tools | github,hn | lean-canadian-law | Canadian federal law in Lean 4: every Act and regulation as structural data, cross-referen | hn: US federal and state law, in Lean 4<br>github: richardsondx/lean-canadian-law |
| 11 | 17 | peaking | Tools | news | The passport data of world leaders was exposed by flaws in border… | Border cybersecurity flaws exposed passport data of Sam Altman, Bill Gates and British roy | news: The passport data of world leaders was exposed by flaws in border syst<br>news: Border cybersecurity flaws exposed passport data of Sam Altman, Bill G |
| 12 | 8 | peaking | Tools | github,hn | underlay | Linux on your Mac, as one app. | github: seg6/underlay<br>hn: Show HN: Underlay, Arch Linux full screen on a Mac without dual bootin |
| 13 | 0 | peaking | Models | hn,news,rss | GPT-6.3 Astra | GPT-6.3 Astra is 1 point behind Claude Fable 5.2 at ~4x lower cost per task | hn: GPT-6.3 Astra<br>hn: GPT-6.3 Astra is 1 point behind Claude Fable 5.2 at ~4x lower cost per<br>news: GPT-6.3 Astra<br>rss: Introducing GPT-6.3 Astra |
| 14 | 0 | peaking | Tools | hn,news | Discord rebuilt using Rust to reduce impact on PC resources | Discord is ditching Electron for a new Rust-based client | news: Discord is ditching Electron for a new Rust-based client<br>hn: Discord rebuilt using Rust to reduce impact on PC resources |
| 15 | 0 | peaking | Tools | hn,news | Critical Windows vulnerability is under mass exploitation by a hacker | Critical Windows vulnerability is under mass exploitation by a hacker free-for-all | news: Critical Windows vulnerability is under mass exploitation by a hacker <br>hn: Critical Windows vulnerability is under mass exploitation by a hacker |
| 16 | 0 | peaking | Tools | hn,news | Nvidia to stop selling GPUs to some "regional cloud providers | Nvidia won’t sell GPUs to ‘regional cloud providers’ - will ship entire systems it owns in | hn: Nvidia to stop selling GPUs to some "regional cloud providers"<br>news: Nvidia won’t sell GPUs to ‘regional cloud providers’ - will ship entir |
| 17 | 0 | peaking | Tools | news,rss | New updates to SynthID Detector | Google’s SynthID Detector is checking for C2PA metadata now | news: Google’s SynthID Detector is checking for C2PA metadata now<br>rss: New updates to SynthID Detector |
| 18 | 0 | peaking | Models | news,rss | GPT-6.3 Astra in GitHub Copilot | OpenAI GPT-6.3 Astra is generally available on Amazon Bedrock | news: OpenAI announces GPT-6.3 Astra after lukewarm reception to its previou<br>rss: GPT-6.3 Astra in GitHub Copilot<br>rss: OpenAI GPT-6.3 Astra is generally available on Amazon Bedrock |
| 19 | 0 | peaking | Drama | news,rss | Cloudflare’s forced withdrawal of 1.1.1.1 from Belgium | Cloudflare to ditch Belgian DNS service rather than play copyright cop | news: Cloudflare to ditch Belgian DNS service rather than play copyright cop<br>rss: Cloudflare’s forced withdrawal of 1.1.1.1 from Belgium |
| 20 | 0 | peaking | Tools | news | Nvidia’s stock gives back its Huang bump entirely | Nvidia's late quarterly filing removes 'worst-case outcomes.' But Huang's troubles remain | news: Nvidia's late quarterly filing removes 'worst-case outcomes.' But Huan<br>news: Nvidia’s stock gives back its Huang bump entirely |
| 21 | 0 | peaking | Tools | news | CDC finally reports all measles deaths after RFK Jr. deleted some… | What Counts As a Measles Death? | news: CDC finally reports all measles deaths after RFK Jr. deleted some from<br>news: What Counts As a Measles Death? |
| 22 | 0 | peaking | Drama | news | Jensen Huang kissed $189 million goodbye when he quit as CEO… | Nvidia’s Jensen Huang forfeited up to $189 million when he resigned, will take $1 salary | news: Jensen Huang kissed $189 million goodbye when he quit as CEO, embraced<br>news: Nvidia’s Jensen Huang forfeited up to $189 million when he resigned, w |