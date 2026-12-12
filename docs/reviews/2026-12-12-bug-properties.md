# Every fixed bug as a property test (Dec 12, 2026)

anjali asked for every bug we have fixed to become a property test. We mined the git history (119 commits), merged PRs 1 to 26, the review notes in this folder, DECISIONS.md and the earlier review proofs, and wrote one property-based test per fixed bug: Hypothesis for the Python jobs, fast-check for the web helpers.

Every test was run against the code just before its fix (a worktree at the fix commit's parent) and failed there, then passed on main. Each test pins the reviewer's reproducer as an explicit example, so derandomized CI runs always hit it.

## Result

| Area | Tests | Fails before the fix | Where |
|---|---|---|---|
| Web (citations, Radar, Signal) | 17 | 10 on the bug, 7 only because the helper or field did not exist yet | `apps/web/lib/*.props.test.mjs` |
| Pipeline (citations, heat, explainers, LLM, link keys, RSS, HN) | 29 | 29 | `jobs/tests/props/test_props_{citations,pipeline,links_rss}.py` |
| Signal (voices, X search, HN voices, Signal run, labs, breakouts) | 38 | 38 | `jobs/tests/props/test_props_{voices,signal,breakouts}.py` |
| Round 2 (importance ranking, link keys, rank step, LLM quota) | 34 | 34 | `jobs/tests/props/test_props_{importance,round2}.py` |
| **All** | **118** | **111 on the bug, 7 by missing helper** | |

Eight web tests (W1 to W8) cover bugs that were fixed at two layers and also have a pipeline test (P1 to P5): the jobs drop uncited or emptied text, and the web app hides it too. So the 118 tests cover 110 distinct bugs. Three more fixes from the same day (#29, #33, #38) came with their own generated-input tests from the invariants thread, so they are listed in round 2 without a duplicate. Two more (W14, W16) had tests until 93df8f5 removed the feature they guarded (heat sections and the range toggle); they stay in the table as retired. About 40 fixes could not be written as properties; they are listed at the end with the reason.

Run them: `python -m pytest -q jobs/tests/props` (about 15 s) and `cd apps/web && npm test`. `HYPOTHESIS_PROFILE=thorough` searches 5,000 examples per test instead of 200.

## Bug found and gone

While writing these, `?range=__proto__` was found to break Radar ranking (NaN range start). 93df8f5 removed the range toggle, so the bug went with it.

## Web
| # | Bug (plain words) | Fixed in (commit / PR) | Test | Fails before fix? |
|---|---|---|---|---|
| W1 | The "Matters to" (affects) line showed with no valid citation | e142ca9 (PR 6) | citations.props: uncited_affects_hidden | yes |
| W2 | Glossary terms with no or bad citations were shown | e142ca9 (PR 6) | citations.props: uncited_glossary_hidden | yes |
| W3 | A Skip action showed with an uncited reason | e142ca9 (PR 6) | citations.props: uncited_skip_reason_hidden | signature-only (before the fix the page read `action_reason` raw; no `actionReason` field) |
| W4 | A breakout's claim summary was shown uncited | e142ca9 (PR 6) | citations.props: uncited_claim_summary_hidden | signature-only (pre-fix result had no claimSummary field; the page read the raw summary) |
| W5 | Citation numbers the model copied into prose ("[1, 2]") leaked onto the page | ff1347d (PR 7) | citations.props: inline_citation_markers_stripped | yes |
| W6 | Stripping citation numbers also ate array indexes (x[0]) and years ([2024]) | ac38a98 (PR 7) | citations.props: strip_keeps_indexes_and_years | yes |
| W7 | Legit rows, glossary terms and timeline events left blank after stripping were still shown | ac38a98 (PR 7) | citations.props: rows_left_empty_dropped | yes |
| W8 | Breakout claim rows left blank after stripping were still shown | ac38a98 (PR 7) | citations.props: claim_rows_left_empty_dropped | yes |
| W9 | Takes with empty text were shown | 9b35f35 (PR 1) | citations.props: empty_takes_hidden | yes |
| W10 | A verdict could show with no sourced legit row behind it | 9b35f35 (PR 1) | citations.props: verdict_needs_sourced_row | signature-only (no shared rule existed; Radar read legit_verdict raw) |
| W11 | Radar badge/action could disagree with the Trend page | 9b35f35 (PR 1) | citations.props: radar_and_trend_page_agree | signature-only (same reason) |
| W12 | A breakout with no sourced claim row kept its verdict on the rail | 9b35f35 (PR 1) | citations.props: claim_verdict_needs_sourced_row | signature-only (same reason) |
| W13 | Heat-0 topics were ranked on the Radar | 9b35f35 (PR 1) | radar.props: heat_zero_topics_dropped | yes |
| W14 | Ranks skipped numbers because fading topics were ranked among active ones | 9b35f35 (PR 1) | radar.props: ranks_contiguous_per_section | retired (93df8f5 removed fading sections) |
| W15 | NEW badge on any topic first seen inside the 7d/30d range, not just the last 24h | 9b35f35 (PR 1) | radar.props: new_badge_only_first_24h | yes |
| W16 | An unknown ?range= value broke ranking (NaN start) | 9b35f35 (PR 1) | radar.props: unknown_range_falls_back | retired (93df8f5 removed the range toggle) |
| W17 | The caught-up streak skipped a date across a DST change | fa675dc (PR 20) | signal.props: streak_survives_dst | yes |
| W18 | Quote highlighting slid off the quote after case-changing characters (İ) | fa675dc (PR 20) | signal.props: quote_highlight_matches_quote | signature-only (`excerpt` lived in VoiceQuote.tsx; the old copy was checked by hand and does show the bug) |
| W19 | A whitespace-only quote cut the post to half length with an empty highlight | fa675dc (PR 20) | signal.props: whitespace_quote_no_highlight | signature-only (`excerpt` lived in VoiceQuote.tsx; the old copy was checked by hand and does show the bug) |


W3, W4, W10, W11, W12, W18 and W19 pass the property now; before the fix they fail only because the helper or field did not exist yet (the logic lived in a component). For W18 and W19, the old `excerpt()` from `VoiceQuote.tsx` was run by hand against the property and does show the bug.

## Pipeline
| # | Bug (plain words) | Fixed in (commit / PR) | Test | Fails before fix? |
|---|---|---|---|---|
| P1 | The model's own "[1, 2]" numbering leaked into generated text | ff1347d / PR 7 | test_props_citations.py::test_copied_citation_numbers_are_stripped | yes |
| P2 | Stripping citation numbers also ate code like `arr[0]` and years like `[2024]` | ac38a98 / PR 7 | test_props_citations.py::test_array_indexes_and_years_survive_stripping | yes |
| P3 | A sentence or row that was only citation numbers became an empty, still-shown element | ac38a98 / PR 7 | test_props_citations.py::test_elements_left_empty_by_stripping_are_dropped | yes |
| P4 | Affects line, Skip reason and glossary terms were shown with no source | bfd80db / PR 6 | test_props_citations.py::test_uncited_one_line_fields_are_dropped | yes |
| P5 | Breakout claim summary was shown with no source | bfd80db / PR 6 | test_props_citations.py::test_uncited_claim_summary_is_dropped | yes |
| P6 | Action links failed on small URL differences (scheme, www, case, slash, fragment) | 19f3897 / PR 1 | test_props_citations.py::test_action_link_survives_small_url_differences | yes |
| P7 | Setup time and reading time got swapped ("12 min read" on a Try it card) | 19f3897 / PR 1 | test_props_citations.py::test_action_meta_matches_action_type | yes |
| P8 | A verdict could stand on an HN/Reddit thread alone | 2f12c8b / PR 1 | test_props_citations.py::test_verdict_needs_paper_repo_or_docs_evidence | yes |
| P9 | arXiv + HF papers counted as two sources for the multi-source bonus | b2a1ba4 / PR 1 | test_props_pipeline.py::test_arxiv_and_hf_papers_are_one_source_family | yes |
| P10 | No time decay: an older topic with the same activity tied a fresh one | b2a1ba4 / PR 1 | test_props_pipeline.py::test_older_topic_ranks_below_fresh_one_with_same_activity | yes |
| P11 | A brand-new topic was always "rising", even at heat 0 | b2a1ba4 / PR 1 | test_props_pipeline.py::test_new_topic_status_follows_the_bands | yes |
| P12 | Decay age used posted_at, so an old repo trending today was decayed as 8 days old | 07ee695 / PR 1 | test_props_pipeline.py::test_decay_age_uses_activity_time_for_trending_repos | yes |
| P13 | Topics that went quiet kept heat 100 / "rising" forever | bd1c8f6 / PR 1 | test_props_pipeline.py::test_topics_that_went_quiet_lose_their_heat | yes |
| P14 | A returning story created a duplicate topic | bd1c8f6 / PR 1 | test_props_pipeline.py::test_returning_story_rejoins_its_topic | yes |
| P15 | Explainer job logged ok / exit 0 when every topic failed | 0cfb0f0 / PR 1 | test_props_pipeline.py::test_explain_job_fails_when_every_topic_failed | yes |
| P16 | A Gemini rate-limit outage turned the explainer job red | aa0d1ce / PR 3 | test_props_pipeline.py::test_explain_job_stays_ok_when_the_llm_is_only_rate_limited | yes |
| P17 | Explainers kept retrying every topic during an outage (20 min stall) | aa0d1ce / PR 3 | test_props_pipeline.py::test_explainers_stop_at_the_first_rate_limit | yes |
| P18 | Topic naming kept calling after a rate limit and ate the explainers' quota | aa0d1ce / PR 3 | test_props_pipeline.py::test_topic_naming_stops_at_the_first_rate_limit | yes |
| P19 | A rate-limited main model failed the call instead of using the lite model's quota | a58fb65 / PR 1 | test_props_pipeline.py::test_rate_limited_model_falls_back_to_the_second_model | yes |
| P20 | An HN story's own link was filed as discussion, so claim checks had no primary source | 7f5ed5c / PR 1 | test_props_pipeline.py::test_hn_story_link_counts_as_primary_evidence | yes |
| P21 | pgvector Vector values could not be decoded back into arrays | e264bcf | test_props_pipeline.py::test_pgvector_values_decode_to_float_arrays | yes (pre-fix decode was inline; the test uses that exact expression when `_vec` is missing) |
| P22 | Plain dictionary names ("mirage") linked unrelated repos, models and papers | a3bf465 | test_props_pipeline.py::test_plain_names_link_only_with_matching_owners | yes |
| P23 | URL keys dropped the query, merging youtube.com/watch?v=A with ?v=B | 24e407b / PR 17 | test_props_links_rss.py::test_page_naming_query_params_stay_in_url_keys | yes |
| P24 | Zoneless RSS dates ("-0000") parsed as naive datetimes | 24e407b / PR 17 | test_props_links_rss.py::test_zoneless_rss_dates_are_read_as_utc | yes |
| P25 | A link-blog entry never met the HN story linking the same launch post | 3b5a8f3 / PR 18 | test_props_links_rss.py::test_link_blog_entry_shares_a_key_with_the_launch_post | yes |
| P26 | Meta tag values were cut at the other kind of quote ("Anthropic's" became "Anthropic") | 138ef65 / PR 25 | test_props_links_rss.py::test_meta_values_are_read_whole | yes |
| P27 | Page titles kept "– Anthropic" / "— xAI" suffixes (en/em dash) | 138ef65 / PR 25 | test_props_links_rss.py::test_site_suffix_is_dropped_from_page_titles | yes |
| P28 | Sitemap indexes (xAI's new host) were not followed, so no posts were found | 138ef65 / PR 25 | test_props_links_rss.py::test_sitemap_index_children_are_followed | yes |
| P29 | HN tech filter matched everyday words (windows, cloud, arm, meta-analysis...) | 138ef65 / PR 25 | test_props_links_rss.py::test_everyday_words_do_not_count_as_tech_news | yes |


## Signal
| # | Bug (plain words) | Fixed in (commit / PR) | Test | Fails before fix? |
|---|---|---|---|---|
| S1 | Link-only posts about different papers collapsed as duplicates | 9f12d28 / PR 15 | test_props_voices.py::test_posts_linking_different_papers_are_not_duplicates | yes |
| S2 | "code execution", "DM me if you shipped...", "pump through" counted as spam | 9f12d28 / PR 15 | test_props_voices.py::test_tech_phrasing_without_promo_is_not_spam | yes |
| S3 | Curly quotes and contractions ("I’ll", "Nobody’s") let bait through | 9f12d28 / PR 15 | test_props_voices.py::test_bait_is_bait_whatever_the_apostrophe | yes |
| S4 | Hype counted once per pattern; "GPT-5" counted as detail | 9f12d28 / PR 15 | test_props_voices.py::test_repeated_hype_with_only_model_names_is_hype_only | yes |
| S5 | Lookalike domains (evilgithub.com) counted as primary sources | 9f12d28 / PR 15 | test_props_voices.py::test_lookalike_domains_are_not_primary | yes |
| S6 | Any docs./research. host (docs.google.com, research.memecoin.xyz) counted as primary | 9f12d28 / PR 15 | test_props_voices.py::test_generic_docs_prefixes_are_not_primary | yes |
| S7 | Topic term "AI" matched inside "rain" | 9f12d28 / PR 15 | test_props_voices.py::test_topic_term_inside_another_word_is_off_topic | yes |
| S8 | A naive created_at crashed the batch | 9f12d28 / PR 15 | test_props_voices.py::test_naive_account_dates_are_read_as_utc | yes (TypeError is the bug) |
| S9 | "If you follow me on this derivation", "Bookmark this paper:" counted as bait | 9f12d28 / PR 15 | test_props_voices.py::test_anchored_bait_rules_leave_real_sentences_alone | yes |
| S10 | Hyphenated topic terms didn't match the spaced form X returns | ab630d6 / PR 23 | test_props_voices.py::test_topic_terms_match_across_hyphen_space_and_underscore | yes |
| S11 | Breakout rescue was effectively "1,000 likes" (no replies/reposts needed) | f14ca02 / PR 26 | test_props_voices.py::test_breakout_rescue_needs_audience_and_conversation | yes |
| S12 | Breakout rescue for accounts with no audience at all | f14ca02 / PR 26 | test_props_voices.py::test_breakout_rescue_needs_some_audience | yes |
| S13 | Rescued posts weighed as much as credible voices in the mood | f14ca02 / PR 26 | test_props_voices.py::test_rescued_posts_weigh_less_than_a_kept_voice | yes |
| S14 | Short model names (o3, R1) dropped from X queries | f96c1ef / PR 17 | test_props_signal.py::test_short_model_names_stay_in_the_query | yes |
| S15 | Keywords like lang:ja, $X, #x, @x acted as X operators | f96c1ef / PR 17 | test_props_signal.py::test_keywords_cannot_act_as_search_operators | yes |
| S16 | Posts over 280 chars were cut (note_tweet ignored) | f96c1ef / PR 17 | test_props_signal.py::test_long_posts_keep_their_full_text_and_links | yes |
| S17 | No retry on X 429 / 5xx | f96c1ef / PR 17 | test_props_signal.py::test_rate_limits_and_server_errors_are_retried | yes |
| S18 | Non-UTC start time sent as if UTC | f96c1ef / PR 17 | test_props_signal.py::test_start_time_is_sent_in_utc | yes |
| S19 | HN comments taken oldest first, depth first | f96c1ef / PR 17 | test_props_signal.py::test_hn_comments_follow_hn_ranking_breadth_first | yes |
| S20 | HN links taken from shortened display text, not hrefs | f96c1ef / PR 17 | test_props_signal.py::test_hn_links_come_from_hrefs_not_shortened_text | yes |
| S21 | NUL bytes in X text broke the Postgres save | 70101ac / PR 19 | test_props_signal.py::test_x_posts_never_carry_nul_bytes | yes |
| S22 | {"labels": 5} from the LLM crashed the run | 70101ac / PR 19 | test_props_signal.py::test_malformed_stance_labels_never_crash | yes |
| S23 | X spend lost when X failed partway through a topic | 70101ac / PR 19 | test_props_signal.py::test_every_x_dollar_billed_is_recorded | yes |
| S24 | X failure threw away the topic's HN voices too | 70101ac / PR 19 | test_props_signal.py::test_hn_voices_survive_an_x_failure | yes |
| S25 | Budget checked once with a 60%-new-authors estimate; run could pass its cap | 70101ac / PR 19 | test_props_signal.py::test_x_spend_never_exceeds_the_run_cap | yes |
| S26 | Paid X profiles rolled back with a failed topic save | 70101ac / PR 19 | test_props_signal.py::test_paid_profiles_are_committed_before_the_topic_save | yes |
| S27 | Failed/unusable LLM labels overwrote the day's mood with zeros | 70101ac / PR 19 | test_props_signal.py::test_mood_is_never_overwritten_with_zeros | yes |
| S28 | Rate-limited LLM retried on every topic (run timed out, spend unwritten) | 70101ac / PR 19 | test_props_signal.py::test_llm_is_not_called_again_after_it_fails | yes |
| S29 | Plain capitalised words and bare versions ("Universal", "2.0") became paid X search terms | 55f9232 | test_props_signal.py::test_plain_words_and_versions_are_not_extra_terms | yes |
| S30 | Broad CamelCase names (OpenAI, ChatGPT, GitHub) kept as search terms | ab630d6 / PR 23 | test_props_signal.py::test_broad_platform_names_are_not_extra_terms | yes |
| S31 | Possessives ("DeepSeek’s") made terms that never match | ab630d6 / PR 23 | test_props_signal.py::test_possessives_are_stripped_from_terms | yes |
| S32 | Topic name kept quotes/brackets build_query strips, so search and screen disagreed | ab630d6 / PR 23 | test_props_signal.py::test_topic_name_is_the_string_x_searches | yes |
| S33 | Two runs in the same hour both paid for the X breakout search | f14ca02 / PR 26 | test_props_breakouts.py::test_x_breakouts_are_bought_once_per_slot | yes (old one-arg signature handled by a shim) |
| S34 | A late run skipped the day's X breakout search | f14ca02 / PR 26 | test_props_breakouts.py::test_a_late_run_still_buys_the_days_x_search | yes (same shim) |
| S35 | Bare "agents", "chips", "startup" pulled non-tech posts into breakouts | f14ca02 / PR 26 | test_props_breakouts.py::test_breakout_query_ignores_everyday_uses_of_tech_words | yes |
| S36 | Busy platform accounts crowded AI lab posts out of the 40 slots | e5970b3 / PR 24 | test_props_breakouts.py::test_platform_posts_cannot_crowd_out_ai_lab_posts | yes |
| S37 | 24h lab window plus a late cron left a gap | e5970b3 / PR 24 | test_props_breakouts.py::test_daily_lab_windows_leave_no_gap | yes |
| S38 | A lab post returned by both searches was stored twice | 85889e3 | test_props_breakouts.py::test_each_lab_post_is_stored_once | yes |


## Round 2: fixes merged on Dec 12 after PR 35

Files: `jobs/tests/props/test_props_importance.py` (28 tests), `jobs/tests/props/test_props_round2.py` (6 tests). No web test file was needed.

| # | Bug (plain words) | Fixed in (commit / PR) | Test | Fails before fix? |
|---|---|---|---|---|
| R1 | First-party detection read only item URLs, so an Anthropic launch seen through HN and Reddit links had no first party | e09242a / PR 27 | test_props_importance.py::test_first_party_is_read_from_outbound_links | yes |
| R2 | An OpenAI blog post with a dead HN repost scored 80+ and was must-know | e09242a / PR 27 | test_props_importance.py::test_a_dead_repost_does_not_make_a_company_post_must_know | yes |
| R3 | Freshness counted from the topic's first day, so a launch today on an old topic was crushed | e09242a / PR 27 | test_props_importance.py::test_freshness_counts_from_the_current_burst_not_the_topics_first_day | yes |
| R4 | Headline rules misfired: "tokens/sec" as the SEC, "weekend hack" as security, "raises questions" as funding, "Introduction to" as a launch | e09242a / PR 27 | test_props_importance.py::test_round1_headline_phrases_do_not_misfire | yes |
| R5 | Meta-learning, Cursor-based, Claude Shannon, Nikola Tesla and similar matched companies | e09242a / PR 27 | test_props_importance.py::test_round1_everyday_names_are_not_companies | yes |
| R6 | Chat shares, forums, Google Docs, app store pages, GitHub issues and personal X accounts counted as a company's own announcement | e09242a / PR 27 | test_props_importance.py::test_user_content_on_company_hosts_is_not_first_party | yes |
| R7 | Titles were read in storage order, so the same topic could score differently | e09242a / PR 27 | test_props_importance.py::test_importance_does_not_depend_on_item_order | yes |
| R8 | A rumoured launch could be must-know | e09242a / PR 27 | test_props_importance.py::test_rumours_are_never_must_know | yes |
| R9 | A tier-1 company's own announcement with no verb ("GPT-6.3") scored as plain news | f155c09 / PR 27 | test_props_importance.py::test_a_tier1_companys_verbless_announcement_is_a_launch | yes |
| R10 | Must-know never expired on topics with a company repo, because repos are re-fetched every run | f155c09 / PR 27 | test_props_importance.py::test_must_know_expires_even_when_a_company_repo_is_refetched | yes |
| R11 | Minor first-party posts with a small HN thread were must-know | f155c09 / PR 27 | test_props_importance.py::test_minor_first_party_posts_are_not_must_know | yes |
| R12 | Versioned model names (GPT-4o, Qwen3, DeepSeek-R1, Llama-3.1-8B, Grok-4) matched no company | f155c09 / PR 27 | test_props_importance.py::test_versioned_model_names_name_their_company | yes |
| R13 | Outages ("Cloudflare is down") were plain news | f155c09 / PR 27 | test_props_importance.py::test_outages_are_security_news | yes |
| R14 | Apple Pie, Azure Sky, Gemini Season, The Oracle Problem matched companies | f155c09 / PR 27 | test_props_importance.py::test_round2_common_words_are_not_companies | yes |
| R15 | "Stock drops" was a launch, "fired up" drama, "Ruling out" and "Banned words" policy | f155c09 / PR 27 | test_props_importance.py::test_round2_event_rules_do_not_misfire | yes |
| R16 | Ask HN threads and tutorials ranked as news | f155c09 / PR 27 | test_props_importance.py::test_ask_hn_and_tutorials_rank_as_evergreen | yes |
| R17 | A naive timestamp crashed the score | f155c09 / PR 27 | test_props_importance.py::test_naive_timestamps_are_read_as_utc | yes (the TypeError is the bug) |
| R18 | Corroboration counted ignored reposts as confirmation | f155c09 / PR 27 | test_props_importance.py::test_dead_reposts_do_not_count_as_corroboration | yes |
| R19 | "How to" or "Ask HN" wording in a summary turned a tier-1 launch into evergreen | c0a8d8c / PR 27 | test_props_importance.py::test_evergreen_wording_cannot_hide_a_tier1_launch | yes |
| R20 | Routine company posts ("OpenAI Residency", "Gemini at Wendy's") were must-know | c0a8d8c / PR 27 | test_props_importance.py::test_routine_company_posts_are_not_must_know | yes |
| R21 | "Linear probes" and "investigate scaling laws" were policy, "malicious prompts" and "Incident.io" security | c0a8d8c / PR 27 | test_props_importance.py::test_round3_broadened_rules_do_not_misfire | yes |
| R22 | "Big Apple", "r/ChatGPT", "B100" and "Windows" matched companies | c0a8d8c / PR 27 | test_props_importance.py::test_round3_lookalike_names_are_not_companies | yes |
| R23 | "Tiny lab beats GPT-5" credited OpenAI and could reach must-know | c0a8d8c / PR 27 | test_props_importance.py::test_beating_a_big_model_does_not_make_its_company_the_subject | yes |
| R24 | "Teases" and "coming next month" counted as a real launch | c0a8d8c / PR 27 | test_props_importance.py::test_teasers_are_speculative | yes |
| R25 | A company's explainer ("How much water does AI use?") was must-know as an inferred launch | 126992e / PR 27 | test_props_importance.py::test_a_company_explainer_is_not_a_launch | yes |
| R26 | A tier-1 company's own report with a dead repost and no heat sank out of view | 126992e / PR 27 | test_props_importance.py::test_a_tier1_companys_own_report_stays_visible_for_two_days | yes |
| R27 | Hot topics with older items were crushed by freshness | 126992e / PR 27 | test_props_importance.py::test_freshness_is_never_below_attention | yes |
| R28 | A company repo with no announcement read "Official Meta news" | 126992e / PR 27 | test_props_importance.py::test_a_company_repo_reads_released_by_not_official_news | yes |
| R29 | An aggregator entry was keyed by its own permalink, so it never met the HN story about the same article | 000b5db / PR 32 | test_props_round2.py::test_aggregator_entries_key_by_the_article_they_link | yes |
| R30 | docs.github.com, gist and other GitHub subdomains were read as repos | 3ca9d6b / PR 36 | test_props_round2.py::test_github_and_hf_lookalike_hosts_are_not_repos | yes |
| R31 | A paper's arXiv and HF Papers listings counted as two sources | adc9736 | test_props_round2.py::test_a_papers_arxiv_and_hf_listings_are_one_source | yes (runs the real clustering step; also fails when the fix is undone on main) |
| R32 | A daily-quota 429 was retried with long waits instead of going to the fallback model | 062241c / PR 31 | test_props_round2.py::test_a_used_up_daily_quota_goes_straight_to_the_fallback | yes |
| R33 | Hot topics carried only by repos and models were skipped by the rank step | c4de9f0, 80481b2 / PR 31 | test_props_round2.py::test_hot_repo_only_topics_are_ranked | yes (at both commits) |
| R34 | The in-memory rank step scored topics first seen after the ranking time | 80481b2 / PR 31 | test_props_round2.py::test_topics_first_seen_after_the_ranking_time_are_not_ranked | yes |

### Already covered by the invariants thread's property tests
These three fixes landed with their own generated-input tests, so no duplicate was written. Each was re-run against the code before its fix:
- e9d2db1 (#29), items sharing a repo, paper or model split across topics: `jobs/tests/test_invariants_cluster.py` fails on the bug (`{10: 1} == {10: 1, 11: 1}`).
- 3389286 (#33), spend not written per call so the monthly cap could be passed: `jobs/tests/test_invariants_budget.py` fails before the fix only by signature (`Budget` had no `ledger` argument).
- d93cd03 (#38), old topics called new past 200 on the radar: `apps/web/lib/invariants.test.mjs` fails before the fix only by signature (no `SNAPSHOT_MAX` export).

### Not expressible as properties (round 2)
- 80481b2 (2) and (3): stale "why" reasons cleared and importance snapshots upserted. SQL in `rank.run`, Postgres only.
- 80481b2 (4) and (5): the live query uses source_count, and the eval needs 4+ days with live heat. SQL and an eval threshold, not a bug in a pure function.
- c4de9f0, Postgres half: the same filter in `rank.load` SQL. The in-memory half is R33.
- 062241c, second half: a dry run spent LLM quota. A CLI flag in `run_trends.main`.
- 48af58b: the build failed when the database was down. In `components/loaders.tsx`, an async server component.
- e09242a (8), (9): backtest reconstruction and docs. e09242a (5), f155c09 (10): regex coverage additions (new drama words, currencies, product names). These add matches, and the misfires they also fixed are R4, R15 and R21.
- Feature or tuning commits with no bug: 6850024, 848ec53, 4775a35, 5dbab74, 30bfe21, 8d55b45, 0a56cac, 93df8f5.

## Not expressible as properties

### Web
- Outage cached as "Not on the radar" (9b35f35, data.ts getTopic/getBreakout): async Supabase loader with Next cache, no pure core.
- Signal page: posts read as one 1000-row query; stale moods shown as today; "prev" was any earlier day (fa675dc, signal-data.ts getSignal): inside the async loader.
- Streak counted on scroll without reading; stray "0" under HN posts (fa675dc): SignalView/VoiceQuote components.
- Trend page voices: failing Signal query emptied the page; prev day; "As of" label; mood line spaced by row; mixed/neutral green borders (22120da): data.ts loader and BuildersThink/VoiceQuote components.
- getLabs could throw and take the page down; "48 hours" was a date cut-off (e5970b3): async loader.
- Modal 404 wiped the app, overlay focus/Escape, mobile badges, top-10 + show more, per-hour bars as running totals and oldest slice, search clear kept old text, scorecard counting "mixed" as held, Date.now() in a server component, tooltips (b9112eb): all in components/app pages.
- Hero rank vs list rank, heat chart line, breakout header (a2045b4): RadarView/HeatChart components.
- Mobile citation sheet title/site, stacking rows (a793af9): Cite/TrendDetail components.
- `.card` outside a cascade layer beat utilities (2a7a499): CSS.
- UI findings P2 (glossary matched in glossary order, repeated day ticks, plurals, "2 sources vs 7", scorecard 0 tiles, back links): components.

### Pipeline
- 07ee695: same breakout inserted twice across UTC midnight. The logic is a SQL query inside run_breakouts.main(); needs Postgres (covered by the existing DB test in test_breakouts_db.py, which runs in CI).
- 07ee695: first real verdict replaces too_early in verdict_log. An `on conflict` clause in SQL; DB only.
- 2f12c8b (other half): too_early first verdicts logged. SQL only, and superseded by 07ee695.
- 07ee695: scorecard skipped hidden topics. A `where` clause in SQL.
- 9d4f16b: explainers ran on topics hidden by LLM naming. A `where` clause in pick_topics' SQL.
- adf0f9a: RLS on child tables, private job_runs.error, unique breakouts, migrate lock. Migrations and workflow YAML.
- 4d57d59 (PR 2): GitHub cron dropped runs. Scheduling infrastructure, not code.
- d572c41, c11097c: feature/tuning commits (threshold sweep, fixtures), not bug fixes.

### Signal
- signal_posts upsert never refreshed `captured_at` (fa675dc, PR 20): the fix is SQL text in `save_topic`; needs a real Postgres, no pure core.
- Same breakout inserted twice across UTC midnight (07ee695): SQL join in `run_breakouts.main`, Postgres only.
- An X error killed the whole breakouts run (f14ca02, PR 26 finding 6): the try/except lives in `run_breakouts.main`, which opens a real PostgresStore; no seam without a source change.
- Breakout settings not exposed in the workflow (f14ca02, PR 26 finding 5) and Signal workflow timeout 40 min (70101ac): workflow YAML.
- Signal job timeout / spend written after every topic surviving a killed run (70101ac finding 1, the `record_cost` half): needs the job_runs row in Postgres; the LLM-skip half is covered by #28.

## Review

A separate reviewer agent re-ran 37 of the 86 tests against their pre-fix code and found no blockers. Fixed from its notes: W3, W18 and W19 relabelled as signature-only (totals updated), a late-run test now uses `assume` instead of returning early, and a numbering gap. Noted, not changed: a few properties are close to example tables (four spam phrases), and P21 falls back to its own copy of the old inline decode, as stated above.

### Review of round 2

A separate reviewer agent ran all 34 round 2 tests against their pre-fix code; all failed on the bug. Fixed from its notes: R31 checked only the helper, so undoing the fix in `pipeline.py` went unnoticed. It now runs `pipeline.compute` and fails when the fix is undone. Noted, not changed: many importance tests draw from short phrase lists, so they behave more like example tables than broad properties. They still pin each misfire the reviews found.
