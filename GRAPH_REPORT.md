# Graph Report - nba-rumors  (2026-12-08)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 3248 nodes · 5984 edges · 243 communities (106 shown, 137 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 234 edges (avg confidence: 0.8)
- Token cost: 80,577 input · 7,342 output

## Graph Freshness
- Built from commit: `f07566f5`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Voice samples workflow
- Video rendering and captions
- Wikimedia category crawling
- Claim compliance checks
- Chosen stories evaluation
- Face and image selection
- Regression test suite
- Media preview workflow
- Claude editor pipeline
- Calibration workflow
- Audio silence cutting
- Script hook checks
- YouTube Shorts editing playbook
- Media and Openverse licensing
- Short builder and fact sheet
- Stage 3 script tests
- Graphify sync workflow
- Graphify reconcile logic
- Google Trends momentum signals
- Video candidate collection
- Project knowledge tests
- Budget and resource tracking
- National team photo rules
- Photo contact sheet judging
- Diagnose workflow
- Benchmark workflow
- Text fix and recheck
- Claude calls and people lines
- Pipeline secrets workflow
- Text check replay
- Meaning library tests
- Quality eval set
- Eval run cleanup
- Graphify model and ledger
- Career and team lock rules
- Repair pass checks
- Photo tagging
- Anchor verification tests
- RSS story collection
- Collect workflow
- Hook readiness checks
- Graph failure and repeat tests
- Niche benchmark statistics
- Commons diagnosis
- Line formatting and scope
- Project knowledge indexing
- Anchor placement tests
- Quote finding and mapping
- Historical beefs for weak days
- Category parent proof tests
- Graphify extraction regression tests
- Claude call budget
- Formatting edit tests
- Release and token workflow
- Claude CLI model adapter
- Graph workspace tests
- Weekly workflow
- JSON answer retry tests
- Voice model installer
- Story test cases
- Call logging tests
- Current team and photo era
- Historic beefs fill tests
- Fix-after-read loop tests
- Private knowledge guard
- Official NBA results check
- Graph reconcile mapping tests
- Picture word judgement tests
- Wikimedia polite requests
- CLAUDE.md graph and knowledge notes
- Private tier knowledge docs
- Knowledge retrieval and briefs
- Music licence and Short credits
- Graph edge deletion tests
- Overstated hook checks
- Own-article-first source tests
- Scene spread photo tests
- Editorial rules and style
- Ambiguous claim judgement
- Dead address tests
- Speaker-only checks
- Wikidata career tests
- Screen-name photo tests
- Unknown career lock tests
- Hook scoring tool
- Eval workflow secrets
- Project knowledge build
- Fix-after-read script
- Smoke test tool
- Channel state persistence
- Report repair tests
- Smoke workflow
- Hook whole-line checks
- Photo fit scoring tests
- Story word judgement tests
- Chapters and edit list tools
- Workflow inputs
- Script stage limits
- Publication gate
- Article reading and similarity
- Graphify Sync Tests
- Copied Quote Marking
- Fill Reason Tracking
- Final Read Doubts
- Final Read Error Confirmation
- Voice Check and TTS
- Ambiguous Signal Word Judgment
- Line's Own Person Matching
- Video Rendering and Face Focus
- GitHub Workflow Configuration
- Wikimedia HTTP Client
- Video Source Trust
- Text Anchor Location Tests
- Article Sign Judgment
- Player Commons Photo Category
- College Days Before Draft
- Fact Sheet Before Writing
- Pre-NBA College Photos
- Additional News Sources
- Non-Sports Person Search
- Past Year and Team Spells
- Audio Pause Timing
- Receipts Short Format
- Text Diff and Locating
- Eval Workflow and Model Pins
- Person and Media Rules
- Eval Workflow Concurrency
- Pipeline Environment Variables
- Workflow Dependency Caching
- Workflow Dependency Caching
- Script Stage Gate Decisions
- Picture Top-Up Ranking
- Ambiguous Speech Verb Context
- Script Repair and Quote Check
- Hook Order Reading
- Final Publication Laws
- Independent Final Read
- Last Lists Pair Matching
- Feud Repeat Limit
- Unique Surname Rule
- Own Takes and Critique
- Top-Up Photo Relevance
- Script Ambiguous Words
- Pipeline Run Order and Ops
- Smoke Workflow Concurrency
- Another Player's Team
- Calibration Set Scoring
- Hook Detail from Sources
- Real Name Fragments
- Exact Quote Only
- Openverse Fallback Kept
- Openverse Retry Handling
- Picture Reasons Archive
- Article Reading Limits
- Title Truth Check
- Quote Word Restoration
- Smoke Test Checks
- Case Library and Rules
- Thumbnail Sheet Fetching
- Stage 2 Source Tests
- Invented Detail Checks
- Eval Counts by Class
- Evidence Piece Matching
- Older Code Rules
- Name Suffix Handling
- Same-Name Player Exclusion
- Pinned Model Checks
- Private Run Reports
- Rumor Hedge Labels
- News in Hook Choice
- Short Picture Redo
- Named Time Team Role
- YouTube Title Linting
- Workflow Trigger Config
- Truth Rules for Claims
- City Means Team
- Feud Current State
- Historic Feud Handling
- Hook Pick Fan View
- Silent Source Fallback
- Event Era Photo Matching
- Caption Sentence Splitting
- Past Tense About Players
- Popular Conflict Scoring
- Full Name Phrases
- Wikidata Name Matching
- Wider Name Pictures
- Verdict Reasons
- Schema Field Definitions
- Stage Input Schema
- Input Field Labels
- Git File Reader
- Result Stale Waiting
- Video Decision Record
- Final Read Picture Rules
- Flexible Short Length
- Own Category Photos
- Initials Sentence Split
- Model Usage Recording
- Context Requirement Rules
- Named Team Tenure Checks
- Replay and Dangling Reference Checks
- On-Record Beat Reporter Quotes
- Category Top-Up Pool
- Photo Name Ownership Rules
- Pick Sheets by Name
- Private Report Handling
- Writer-Critic Two-Version Drafts
- Stated Shock Hook Rules
- Replay on Real Runs
- Sheet Prompts and Turn Logging
- Source Attribution and Truth Checks
- Bold-True Hook Rewrites
- Top-Up Team Ordering
- Repeated Headline Detection
- Trend Hits and Surname Checks
- Test Settings Defaults
- Story Shape Templates
- Calibration Keeps Hook Parts
- Empty Beats and Clips
- Eval Set Copying
- Shared Stage Definitions
- One-Who Pick Rule
- Daily Run Receipts
- Project README Overview

## God Nodes (most connected - your core abstractions)
1. `build_short()` - 65 edges
2. `StubModel` - 56 edges
3. `fold()` - 43 edges
4. `Stage3` - 31 edges
5. `collect_for()` - 30 edges
6. `_Run` - 27 edges
7. `render()` - 27 edges
8. `run()` - 27 edges
9. `replace_line()` - 27 edges
10. `between()` - 27 edges

## Surprising Connections (you probably didn't know these)
- `Short story structure (context line, middle of action, detail, why, take, question)` --semantically_similar_to--> `Hook rule (8-12 words, first 3-4 seconds)`  [INFERRED] [semantically similar]
  voice.md → docs/OPERATIONS.md
- `What I will not claim (sourced facts only, rumors attributed)` --semantically_similar_to--> `Trusted sources (D29) and unsourced claim repair (D95)`  [INFERRED] [semantically similar]
  voice.md → docs/OPERATIONS.md
- `render.py face_focus (face-aware crops/captions/motion)` --conceptually_related_to--> `Stage 5: video assembly (MP4)`  [INFERRED]
  assets/models/README.md → docs/OPERATIONS.md
- `Core dependencies (feedparser, trafilatura, google-api, pillow, googlenewsdecoder, opencv-python-headless)` --conceptually_related_to--> `Stage 1/1b: headline collection and audience signals`  [INFERRED]
  requirements.txt → docs/OPERATIONS.md
- `Anton Font - SIL Open Font License 1.1` --conceptually_related_to--> `Stage 5: video assembly (MP4)`  [INFERRED]
  fonts/OFL.txt → docs/OPERATIONS.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Private tier files** — claude_private_tier, claude_project_md, claude_decisions_md, claude_deferred_md, claude_failure_classes_md, claude_backlog_md, claude_private_claude_md, claude_handoff_md [EXTRACTED 0.95]
- **Per-line photo selection rules** — docs_operations_line_person_rule, docs_operations_team_era_rule, docs_operations_own_category, docs_operations_photo_tagger, docs_operations_person_identification [EXTRACTED 1.00]
- **NBA pipeline stage sequence (collect.yml)** — docs_operations_stage1_collection, docs_operations_stage2_editor, docs_operations_stage3_scripts, docs_operations_stage4_voice, docs_operations_stage4c_media, docs_operations_stage4d_final_read, docs_operations_stage4e_fix, docs_operations_stage5_render, docs_operations_publication_gate [EXTRACTED 1.00]
- **Skills that score hooks with hookscore.py** — vendor_youtube_agent_skill_readme_hookscore_tool, vendor_youtube_agent_skill_skills_yt_script_skill_yt_script, vendor_youtube_agent_skill_skills_yt_shorts_skill_yt_shorts, vendor_youtube_agent_skill_skills_yt_audit_skill_yt_audit [EXTRACTED 1.00]
- **Retention diagnosis: hook leak, cliffs, slide** — vendor_youtube_agent_skill_skills_yt_retention_skill_hook_leak, vendor_youtube_agent_skill_skills_yt_retention_skill_cliffs, vendor_youtube_agent_skill_skills_yt_retention_skill_slide, vendor_youtube_agent_skill_readme_retention_tool [EXTRACTED 1.00]
- **Skills ending in the ship-it-or-change-it gate** — vendor_youtube_agent_skill_readme_ship_it_or_change_it_gate, vendor_youtube_agent_skill_skills_yt_audit_skill_yt_audit, vendor_youtube_agent_skill_skills_yt_chapters_skill_yt_chapters, vendor_youtube_agent_skill_skills_yt_comment_skill_yt_comment, vendor_youtube_agent_skill_skills_yt_edit_skill_yt_edit, vendor_youtube_agent_skill_skills_yt_package_skill_yt_package, vendor_youtube_agent_skill_skills_yt_plan_skill_yt_plan, vendor_youtube_agent_skill_skills_yt_retention_skill_yt_retention, vendor_youtube_agent_skill_skills_yt_script_skill_yt_script, vendor_youtube_agent_skill_skills_yt_seo_skill_yt_seo, vendor_youtube_agent_skill_skills_yt_shorts_skill_yt_shorts, vendor_youtube_agent_skill_skills_yt_viral_skill_yt_viral [EXTRACTED 1.00]
- **Script writing templates and craft** — voice_story_structure, voice_beef_shape, voice_rumor_shape, voice_but_so_rule, voice_writing_craft [EXTRACTED 1.00]
- **Graphify sync and stale-doc flow** — claude_graphify_sync_pull, scripts_graphify_sync, claude_graphify_out_dir, claude_needs_update_marker, claude_stale_docs_list [INFERRED 0.75]
- **Project knowledge commands** — claude_pk_query, claude_pk_pull, claude_pk_build, claude_pk_check_staged, scripts_project_knowledge [INFERRED 0.80]

## Communities (243 total, 137 thin omitted)

### Community 0 - "Voice samples workflow"
Cohesion: 0.05
Nodes (43): jobs, samples, name, on, workflow_dispatch, permissions, contents, runs-on (+35 more)

### Community 1 - "Video rendering and captions"
Cohesion: 0.05
Nodes (39): ass_time(), captions(), credit_of(), cta_card(), end_card_at(), engage_line(), face_focus(), focus_of() (+31 more)

### Community 2 - "Wikimedia category crawling"
Cohesion: 0.06
Nodes (38): category_files(), about(), files_in(), subcats(), tried(), category_titles(), clean(), college_photo() (+30 more)

### Community 3 - "Claim compliance checks"
Cohesion: 0.07
Nodes (35): ambiguous_deciders(), attributed_anywhere(), bare_claims(), check_claims(), check_fabrication(), check_headline(), check_originality(), check_social_proof() (+27 more)

### Community 4 - "Chosen stories evaluation"
Cohesion: 0.05
Nodes (8): ChosenStoriesEval, HookTruthByParts, OnlyAHeadlineIsSkipped, QualityEval, make(), QuickEval, run(), spy()

### Community 5 - "Face and image selection"
Cohesion: 0.08
Nodes (26): college_faces(), count_scene(), count_scenes(), event_of(), fill_empty(), next_face(), next_spare(), pick_face() (+18 more)

### Community 6 - "Regression test suite"
Cohesion: 0.04
Nodes (14): AMagazineIsNoPerson, AptPackagesCached, AQuestionIsNoAnswer, FreshFightBeatsOldFeud, GateKnowsOwnCategory, HookNamesPeople, NationalColoursOnlyOnNationalLines, NoNameBeforeItsImport (+6 more)

### Community 7 - "Media preview workflow"
Cohesion: 0.04
Nodes (43): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT (+35 more)

### Community 8 - "Claude editor pipeline"
Cohesion: 0.07
Nodes (30): ask_claude(), build_input(), check_limit(), check_model(), fold(), formats_on(), headline_people(), history_note() (+22 more)

### Community 9 - "Calibration workflow"
Cohesion: 0.05
Nodes (38): runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, env, CHANNEL (+30 more)

### Community 10 - "Audio silence cutting"
Cohesion: 0.09
Nodes (24): apply_cuts(), main(), pcm(), shift(), silence_cut(), sound_end(), chapters_for(), main() (+16 more)

### Community 11 - "Script hook checks"
Cohesion: 0.06
Nodes (25): add_cta(), _ask_once(), check_limit(), clash_count(), claude_error(), _clause_words(), closest(), hook_flaws() (+17 more)

### Community 12 - "YouTube Shorts editing playbook"
Cohesion: 0.08
Nodes (36): 21 Hook Formulas (hooks.json), chapters.py (validated chapters), deadair.py (edit decision list), hookscore.py (5-property hook panel), retention.py (where viewers left, and why), Six Dependency-free Python Tools, swipe.py (outliers by own-channel multiple), title.py (title + thumbnail linter) (+28 more)

### Community 13 - "Media and Openverse licensing"
Cohesion: 0.06
Nodes (25): add_wiki_career(), birth_year(), _coach_present(), file_hash(), flickr_id(), item_key(), look_alike_name(), nbay_year() (+17 more)

### Community 14 - "Short builder and fact sheet"
Cohesion: 0.05
Nodes (25): ask_claude(), build_short(), check_title_truth(), fact_sheet(), facts_block(), fill_with_evergreen(), _flat(), format_sources() (+17 more)

### Community 15 - "Stage 3 script tests"
Cohesion: 0.05
Nodes (3): Stage3, fake(), down()

### Community 16 - "Graphify sync workflow"
Cohesion: 0.05
Nodes (40): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER, GIT_AUTHOR_EMAIL (+32 more)

### Community 17 - "Graphify reconcile logic"
Cohesion: 0.13
Nodes (22): cautious(), check(), dangling(), digest(), edge_key(), ends_of(), file_reader(), files_of() (+14 more)

### Community 18 - "Google Trends momentum signals"
Cohesion: 0.11
Nodes (22): _fold(), google_trends(), judge_signals(), judged(), key_for(), main(), mentions(), momentum() (+14 more)

### Community 19 - "Video candidate collection"
Cohesion: 0.07
Nodes (20): beat_seconds(), candidates(), collect_for(), contact_sheet(), download(), frames_of(), library_track(), photo_window() (+12 more)

### Community 20 - "Project knowledge tests"
Cohesion: 0.09
Nodes (8): Base, git(), make_public_repo(), TestGeorgianAndUnicode, TestIncremental, TestIndex, TestPrivacy, TestRetrieval

### Community 21 - "Budget and resource tracking"
Cohesion: 0.09
Nodes (7): main(), lines(), main(), verdicts(), TestCliContract, load_graph(), TestThisRepository

### Community 22 - "National team photo rules"
Cohesion: 0.12
Nodes (4): HisNationalTeamWhenNoNBAPhoto, TheLinesManOnly, TopUpsReadTheNoteFirst, WhoTheWriterPutOnScreen

### Community 23 - "Photo contact sheet judging"
Cohesion: 0.08
Nodes (3): EveryPhotoLookedAt, thumbs(), ask()

### Community 24 - "Diagnose workflow"
Cohesion: 0.06
Nodes (30): runs-on, steps, timeout-minutes, NAMES, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, URL, WIKIMEDIA_TOKEN (+22 more)

### Community 25 - "Benchmark workflow"
Cohesion: 0.07
Nodes (28): runs-on, steps, timeout-minutes, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, CLAUDE_MODEL, DISABLE_AUTOUPDATER (+20 more)

### Community 26 - "Text fix and recheck"
Cohesion: 0.07
Nodes (14): fix_text(), refresh_checks(), ambiguous_speech_lines(), ambiguous_time_lines(), ambiguous_titles(), judged_short(), judged_time_lines(), mark_copied_quotes() (+6 more)

### Community 27 - "Claude calls and people lines"
Cohesion: 0.08
Nodes (15): ask_claude(), check_limit(), hook_text(), line_men(), log_claude_usage(), meta_judge_pending(), not_a_person(), page_person() (+7 more)

### Community 28 - "Pipeline secrets workflow"
Cohesion: 0.07
Nodes (27): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, PIXABAY_API_KEY, SAVE_RUN_REPORT, WIKIMEDIA_TOKEN, YT_CLIENT_SECRET (+19 more)

### Community 29 - "Text check replay"
Cohesion: 0.11
Nodes (15): members(), replay(), spoken_of(), text_findings(), then_findings(), checked_receipt(), missing_inside(), quote_check() (+7 more)

### Community 30 - "Meaning library tests"
Cohesion: 0.12
Nodes (8): D96MeaningLibrary, LibraryShape, load(), lookup_failed(), P1WhoLibrary, P2UniformLibrary, Q1HookPartsLibrary, Snapshot

### Community 31 - "Quality eval set"
Cohesion: 0.14
Nodes (14): build(), evergreen_topic(), load(), confirmed(), doubt_is_error(), judge(), lines_of(), load() (+6 more)

### Community 32 - "Eval run cleanup"
Cohesion: 0.15
Nodes (15): class_counts(), classes_of(), clean_work(), git(), keep(), limit_hit(), load(), main() (+7 more)

### Community 33 - "Graphify model and ledger"
Cohesion: 0.15
Nodes (15): ledger_summary(), counts(), drop_semantic(), fetch(), git(), graphify(), is_semantic(), pending_docs() (+7 more)

### Community 34 - "Career and team lock rules"
Cohesion: 0.10
Nodes (13): career_teams(), career_unknown(), group_of(), is_speech_line(), judged_man(), _line_key(), line_lock(), lock_allows() (+5 more)

### Community 35 - "Repair pass checks"
Cohesion: 0.12
Nodes (13): fix_ok(), banned_check(), check_hook_truth(), fact_check(), first_words(), fix_hook_detail(), hook_part_faults(), _norm() (+5 more)

### Community 36 - "Photo tagging"
Cohesion: 0.13
Nodes (13): _apply(), _cache(), fill_ok(), group_photo(), parse_answer(), parse_tags(), photo_line(), _save() (+5 more)

### Community 37 - "Anchor verification tests"
Cohesion: 0.15
Nodes (3): StubModel, TestDeletionAndHyperedges, TestShortHeadingsAndInferred

### Community 38 - "RSS story collection"
Cohesion: 0.14
Nodes (12): cluster(), dedupe(), fetch_all(), judge_titles(), main(), names(), normalize(), score() (+4 more)

### Community 39 - "Collect workflow"
Cohesion: 0.09
Nodes (21): concurrency, cancel-in-progress, group, env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT (+13 more)

### Community 40 - "Hook readiness checks"
Cohesion: 0.10
Nodes (11): bare_opinion(), borrowed_take(), content_words(), dangling_refs(), gives_reason(), loops_back(), re_asked(), repair_needed() (+3 more)

### Community 41 - "Graph failure and repeat tests"
Cohesion: 0.13
Nodes (6): replace_line(), TestFailureAndRepeat, flaky(), TestSyncReport, OnePageOnePerson, real()

### Community 42 - "Niche benchmark statistics"
Cohesion: 0.16
Nodes (11): drama(), judge_titles(), main(), off_niche(), pct(), save_niche(), seconds(), load_csv() (+3 more)

### Community 43 - "Commons diagnosis"
Cohesion: 0.11
Nodes (12): keep(), ask(), caption(), main(), members(), is_person_desc(), name_words_ok(), outside_person() (+4 more)

### Community 44 - "Line formatting and scope"
Cohesion: 0.10
Nodes (11): era_allowed(), jersey_team(), keep_case(), line_scope(), names_a_time(), national_photo(), photo_era_of(), team_fits() (+3 more)

### Community 45 - "Project knowledge indexing"
Cohesion: 0.17
Nodes (10): digest(), entries(), first_id(), keyed(), paragraphs(), parse_private(), parse_public_file(), rebuild() (+2 more)

### Community 46 - "Anchor placement tests"
Cohesion: 0.29
Nodes (4): anchor_text(), read(), location(), _Run

### Community 47 - "Quote finding and mapping"
Cohesion: 0.17
Nodes (7): find_quote(), line_set(), map_endpoint(), norm(), quote_ok(), spans(), whole_line()

### Community 48 - "Historical beefs for weak days"
Cohesion: 0.18
Nodes (11): about_them(), candidates(), fold(), fresh_news(), judge_about(), key_of(), mark_used(), names_both() (+3 more)

### Community 49 - "Category parent proof tests"
Cohesion: 0.11
Nodes (7): CategoryParentsProveIt, get(), _fake_media_get(), _fake_meta_judge(), Footage, MediaCase, _photo()

### Community 50 - "Graphify extraction regression tests"
Cohesion: 0.12
Nodes (6): base_text(), haiku_edits(), label_quotes(), renamed(), TestHaikuReplay, TestQuotes

### Community 51 - "Claude call budget"
Cohesion: 0.18
Nodes (5): block(), ClaudeCliModel, cost_of(), estimate(), from_env()

### Community 52 - "Formatting edit tests"
Cohesion: 0.20
Nodes (5): Base, insert_after(), TestFormatting, TestScope, TestTheFive

### Community 53 - "Release and token workflow"
Cohesion: 0.11
Nodes (18): CLAUDE_CODE_OAUTH_TOKEN, SAVE_PLAN, WIKIMEDIA_TOKEN, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, continue-on-error, env, if (+10 more)

### Community 54 - "Claude CLI model adapter"
Cohesion: 0.13
Nodes (5): resolve_claude(), load_store(), Model, ModelUnavailable, ReconcileError

### Community 56 - "Weekly workflow"
Cohesion: 0.12
Nodes (16): concurrency, cancel-in-progress, group, env, CHANNEL, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER, jobs (+8 more)

### Community 57 - "JSON answer retry tests"
Cohesion: 0.15
Nodes (3): OneJsonOrAskAgain, run(), StyleWordsByMeaning

### Community 58 - "Voice model installer"
Cohesion: 0.19
Nodes (7): download(), installed(), main(), pip_install(), proper_name(), reddit_hot(), reddit_titles()

### Community 59 - "Story test cases"
Cohesion: 0.16
Nodes (3): short(), src(), Story

### Community 61 - "Current team and photo era"
Cohesion: 0.12
Nodes (3): CurrentTeam, PhotoEra, StaleWikidata

### Community 64 - "Private knowledge guard"
Cohesion: 0.18
Nodes (9): check_public(), check_staged(), git(), guard_private(), main(), norm(), private_lines(), pull() (+1 more)

### Community 65 - "Official NBA results check"
Cohesion: 0.28
Nodes (9): annotate(), confirm(), _get(), recent_games(), record(), season_of(), team_games(), teams() (+1 more)

### Community 66 - "Graph reconcile mapping tests"
Cohesion: 0.25
Nodes (3): reasons(), restored(), TestCliMapping

### Community 69 - "CLAUDE.md graph and knowledge notes"
Cohesion: 0.15
Nodes (13): Graph sync, graphify-graph branch, graphify-out/, graphify_sync.py pull, graphify-sync workflow, /graphify --update, graphify-out/needs_update, project_knowledge.py check-staged (+5 more)

### Community 70 - "Private tier knowledge docs"
Cohesion: 0.14
Nodes (14): BACKLOG.md (private), Current state, DECISIONS.md (private), DEFERRED.md (private), FAILURE_CLASSES.md (private), HANDOFF.md (private), project_knowledge.py build, project_knowledge.py pull (+6 more)

### Community 71 - "Knowledge retrieval and briefs"
Cohesion: 0.19
Nodes (5): family(), Knowledge, read_lines(), stems(), words()

### Community 72 - "Music licence and Short credits"
Cohesion: 0.16
Nodes (9): credits(), load_json(), main(), music_kept(), music_ledger(), others_used(), record_replaced(), verify_openverse() (+1 more)

### Community 73 - "Graph edge deletion tests"
Cohesion: 0.21
Nodes (4): between(), delete_lines(), TestObsoleteAndNew, triples()

### Community 77 - "Editorial rules and style"
Cohesion: 0.21
Nodes (10): Article signals: official, fan reaction, accused response, reconciliation (D96), Fact sheet (D82): verbatim facts/quotes/attributions, Hook rule (8-12 words, first 3-4 seconds), Strategist -> writer -> critic editor, Stage 3: scripts, hooks and titles, Trusted sources (D29) and unsourced claim repair (D95), Words I never use (stock openers, catchphrases, AI filler), Short story structure (context line, middle of action, detail, why, take, question) (+2 more)

### Community 78 - "Ambiguous claim judgement"
Cohesion: 0.15
Nodes (7): gate_statuses(), attributed_in(), hook_order_key(), judge_ambiguous(), judged_attributions(), mark_bare_reports(), truth_order()

### Community 84 - "Hook scoring tool"
Cohesion: 0.24
Nodes (9): band(), brevity(), classify(), curiosity(), main(), report(), score(), specificity() (+1 more)

### Community 85 - "Eval workflow secrets"
Cohesion: 0.17
Nodes (12): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, EVAL_BASE, EVAL_FROM, EVAL_LABEL, EVAL_STORIES, NBA_FORMATS, OPENVERSE_CLIENT_ID (+4 more)

### Community 86 - "Project knowledge build"
Cohesion: 0.20
Nodes (8): build_private(), build_public(), check_records(), decision_ids(), load(), parse_commits(), public_files(), write()

### Community 87 - "Fix-after-read script"
Cohesion: 0.29
Nodes (7): errors_of(), fix_short(), load(), main(), refused_pictures(), spoken_of(), stage()

### Community 88 - "Smoke test tool"
Cohesion: 0.23
Nodes (5): check(), fixed_track(), main(), pictures(), prepare()

### Community 89 - "Channel state persistence"
Cohesion: 0.27
Nodes (5): bundle_run(), copy_tree(), git(), restore(), save()

### Community 91 - "Smoke workflow"
Cohesion: 0.18
Nodes (11): WIKIMEDIA_TOKEN, jobs, smoke, runs-on, steps, timeout-minutes, continue-on-error, env (+3 more)

### Community 95 - "Chapters and edit list tools"
Cohesion: 0.29
Nodes (7): keywords(), main(), mmss(), load(), main(), norm(), parse_ts()

### Community 96 - "Workflow inputs"
Cohesion: 0.20
Nodes (10): default, description, required, base, stories, workflow_dispatch, default, description (+2 more)

### Community 97 - "Script stage limits"
Cohesion: 0.22
Nodes (4): _Done, editor_format(), Limit, make_script()

### Community 98 - "Publication gate"
Cohesion: 0.31
Nodes (6): check_music(), check_visuals(), full_name_in(), group_of(), licence_accepted(), music_record()

### Community 99 - "Article reading and similarity"
Cohesion: 0.20
Nodes (5): closeness(), words(), decode_google(), gather_sources(), read_article()

### Community 108 - "Video Rendering and Face Focus"
Cohesion: 0.22
Nodes (8): render.py face_focus (face-aware crops/captions/motion), YuNet face detector model (face_detection_yunet_2023mar.onnx), Audience signals name-matching (D86, D87), Smoke test smoke.yml (D77), Stage 1/1b: headline collection and audience signals, Stage 5: video assembly (MP4), Anton Font - SIL Open Font License 1.1, Core dependencies (feedparser, trafilatura, google-api, pillow, googlenewsdecoder, opencv-python-headless)

### Community 109 - "GitHub Workflow Configuration"
Cohesion: 0.22
Nodes (9): runs-on, steps, timeout-minutes, jobs, eval, continue-on-error, name, run (+1 more)

### Community 110 - "Wikimedia HTTP Client"
Cohesion: 0.33
Nodes (4): fetch(), headers(), is_wiki(), _retry_after()

### Community 111 - "Video Source Trust"
Cohesion: 0.22
Nodes (5): commons_trusted(), meta_answer(), meta_ok(), pixabay_videos(), video_trust()

### Community 114 - "Player Commons Photo Category"
Cohesion: 0.33
Nodes (4): Category, spy(), no_wikidata(), fake()

### Community 123 - "Text Diff and Locating"
Cohesion: 0.25
Nodes (3): changed_lines(), locate(), locate_segment()

### Community 124 - "Eval Workflow and Model Pins"
Cohesion: 0.25
Nodes (8): Quality eval workflow eval.yml (23 stories), Article must be readable rule (D57), No-repeat rule (made.json 7 days, feud 48h, D53, D96), Pinned Claude models claude-sonnet-5-5 / claude-haiku-5-5 (D85), Rollback procedures, Stage 2: Claude editor story selection, Private state repo nba-rumors-state, Virality score (0-100, minimum 60, max 2 scripts/run)

### Community 125 - "Person and Media Rules"
Cohesion: 0.25
Nodes (8): Line's own person rule (D91, D92, D94), Media sources: Wikimedia Commons, Openverse, Flickr, Pixabay; no YouTube frames, Player's own Commons category (D79), Story person identification via Wikipedia (D73 suffixes), Photo tagger and photo_tags.json, Stage 4c: images and clips, Team/era rule for photos (jersey, pre-NBA, national team), Format: Shorts 25-35s (60-80 words), faceless licensed media, no logos

### Community 126 - "Eval Workflow Concurrency"
Cohesion: 0.25
Nodes (7): concurrency, cancel-in-progress, group, name, on, permissions, contents

### Community 127 - "Pipeline Environment Variables"
Cohesion: 0.25
Nodes (8): env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, DISABLE_AUTOUPDATER, MUSIC_UNDER_DB, SHORTS_PER_RUN

### Community 128 - "Workflow Dependency Caching"
Cohesion: 0.25
Nodes (8): with, cache, key, path, python-version, repository, restore-keys, token

### Community 129 - "Workflow Dependency Caching"
Cohesion: 0.25
Nodes (8): with, cache, key, path, python-version, repository, restore-keys, token

### Community 130 - "Script Stage Gate Decisions"
Cohesion: 0.32
Nodes (5): check_editorial(), check_final_read(), check_technical(), decide(), probe()

### Community 131 - "Picture Top-Up Ranking"
Cohesion: 0.25
Nodes (4): fresh_first(), pref(), fill_rank(), hoops()

### Community 143 - "Pipeline Run Order and Ops"
Cohesion: 0.33
Nodes (7): collect.yml NBA pipeline run order, NBA Rumors Operations Guide (Georgian), diagnose.yml, media-preview.yml, weekly.yml, Stage 4/4b: voice and pause trimming, Stage 4d: independent final read (D76, D80), Stage 4e: fix confirmed issues and recheck, Voice dependencies (chatterbox-tts, kokoro, soundfile, faster-whisper)

### Community 144 - "Smoke Workflow Concurrency"
Cohesion: 0.29
Nodes (6): concurrency, cancel-in-progress, group, name, permissions, contents

### Community 157 - "Case Library and Rules"
Cohesion: 0.33
Nodes (5): Case library tests/cases/ (p1_who, p2_uniform, e1_choice, f1_facts, d96_p_words, s1_style), FAILURE_CLASSES.md (P1, P2, P3, F1, F2, S1, E1, Q1, R1), Stage 6: publication gate (PASS/REVIEW/REJECT, 13 checks), Exact quotes; 12+ copied words gives REVIEW, Hook/title truth check against sources (D91 stricter side)

### Community 158 - "Thumbnail Sheet Fetching"
Cohesion: 0.40
Nodes (3): fetch_thumbs(), readable(), sheets()

### Community 172 - "YouTube Title Linting"
Cohesion: 0.53
Nodes (4): check(), main(), show(), words()

### Community 173 - "Workflow Trigger Config"
Cohesion: 0.40
Nodes (5): on, push, workflow_dispatch, branches, paths

### Community 188 - "Schema Field Definitions"
Cohesion: 0.50
Nodes (4): default, description, required, formats

### Community 189 - "Stage Input Schema"
Cohesion: 0.50
Nodes (4): default, description, required, from_stage

### Community 190 - "Input Field Labels"
Cohesion: 0.50
Nodes (4): label, default, description, required

### Community 191 - "Git File Reader"
Cohesion: 0.50
Nodes (3): git_reader(), read(), split_lines()

## Knowledge Gaps
- **37 isolated node(s):** `Smoke test smoke.yml (D77)`, `Anton Font - SIL Open Font License 1.1`, `Chapter Boundaries by Vocabulary Shift Across Pauses`, `YouTube Chapter Rules (00:00 first, >=3, >=10s each)`, `Comment Triage: Questions, Corrections, Praise, Bait` (+32 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1509 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **137 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Stage3` connect `Stage 3 script tests` to `Budget and resource tracking`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **What connects `Smoke test smoke.yml (D77)`, `Anton Font - SIL Open Font License 1.1`, `Chapter Boundaries by Vocabulary Shift Across Pauses` to the rest of the system?**
  _37 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Voice samples workflow` be split into smaller, more focused modules?**
  _Cohesion score 0.05403348554033485 - nodes in this community are weakly interconnected._
- **Should `Video rendering and captions` be split into smaller, more focused modules?**
  _Cohesion score 0.054987212276214836 - nodes in this community are weakly interconnected._
- **Should `Wikimedia category crawling` be split into smaller, more focused modules?**
  _Cohesion score 0.05662862159789289 - nodes in this community are weakly interconnected._
- **Should `Claim compliance checks` be split into smaller, more focused modules?**
  _Cohesion score 0.06830601092896176 - nodes in this community are weakly interconnected._
- **Should `Chosen stories evaluation` be split into smaller, more focused modules?**
  _Cohesion score 0.052600818234950324 - nodes in this community are weakly interconnected._