# Graph Report - nba-rumors  (2026-12-08)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 3375 nodes · 6335 edges · 244 communities (107 shown, 137 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 255 edges (avg confidence: 0.8)
- Token cost: 11,454 input · 2,709 output

## Graph Freshness
- Built from commit: `3d522a95`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Short Script Fact-Checking
- Video rendering and captions
- Claim Compliance Checks
- Claim compliance checks
- Chosen Story Evaluation
- Face and image selection
- Regression Test Gates
- Media preview workflow
- Claude editor pipeline
- Calibration workflow
- Audio silence cutting
- Graphify Sync Workflow
- YouTube Shorts editing playbook
- Hook and Video Formulas
- Audio Silence Cutting
- Stage 3 script tests
- Graphify sync workflow
- Photo Selection by Era
- Google Trends momentum signals
- Eval Run Cleanup
- Weekly Pipeline Workflow
- Graphify Reconciliation
- National team photo rules
- Photo contact sheet judging
- Diagnose workflow
- Benchmark workflow
- API Keys and Pipeline Runs
- Diagnose Workflow
- Pipeline secrets workflow
- Text check replay
- Meaning library tests
- Quality eval set
- Eval run cleanup
- Graphify Knowledge Sync
- Music and Credits Ledger
- Quote Marking Tests
- Photo tagging
- Anchor verification tests
- RSS story collection
- Georgian Unicode Search Tests
- Hook readiness checks
- Graph failure and repeat tests
- Niche benchmark statistics
- Model Verification Anchors
- Workflow Dispatch Inputs
- Project knowledge indexing
- Publish Gate Decisions
- Niche Benchmark Analysis
- Historical beefs for weak days
- Category parent proof tests
- Photo Tagging
- Claude call budget
- Evergreen Historical Stories
- Release and token workflow
- Speech Line Detection
- Graph workspace tests
- Eval Workflow
- JSON answer retry tests
- Voice model installer
- Story test cases
- Ask-Again Parsing Tests
- Current team and photo era
- Historic beefs fill tests
- Fix-after-read loop tests
- Private knowledge guard
- Official NBA results check
- Story Truth Test Cases
- Picture word judgement tests
- Wikimedia polite requests
- CLAUDE.md graph and knowledge notes
- Private tier knowledge docs
- Knowledge retrieval and briefs
- Wikimedia Rate Limiting
- Thumbnail and Overlay Rendering
- Overstated hook checks
- Own-article-first source tests
- Scene spread photo tests
- Editorial rules and style
- Own Article First Reading
- Photo Scene Spread
- Repo Documentation and Privacy
- Editorial Style and Rules
- Screen-name photo tests
- Unknown career lock tests
- Hook scoring tool
- Screen Name Matching
- Project knowledge build
- Fix-after-read script
- Smoke test tool
- Channel state persistence
- Report repair tests
- Wikidata Career Teams
- Hook whole-line checks
- Photo fit scoring tests
- Story word judgement tests
- Chapters and edit list tools
- Ambiguous Attribution Judging
- Graph Reconcile Anchors
- Hook Whole-Line Faults
- Scored Photo Fit
- Graphify Sync Tests
- Copied Quote Marking
- Fill Reason Tracking
- Final Read Doubts
- Final Read Error Confirmation
- Voice Check and TTS
- Ambiguous Signal Word Judgment
- Line's Own Person Matching
- Video Rendering and Face Focus
- Pipeline Env Config
- Wikimedia HTTP Client
- Quote Location Tests
- Text Anchor Location Tests
- Article Sign Judgment
- Player Commons Photo Category
- Fact Sheet Prompts
- Fact Sheet Before Writing
- Pre-NBA College Photos
- Additional News Sources
- Non-Sports Person Search
- Past Year and Team Spells
- Audio Pause Timing
- Receipts Short Format
- Short Run Settings
- Eval Workflow and Model Pins
- Person and Media Rules
- Hook Truth Ordering
- Final Laws Tests
- Independent Final Read
- Workflow Dependency Caching
- One Feud Per 48 Hours
- One Surname Rule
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
- Openverse Fallback Caching
- Another Player's Team
- Calibration Set Scoring
- Hook Detail from Sources
- Real Name Fragments
- Exact Quote Only
- Openverse Fallback Kept
- Openverse Retry Handling
- Picture Reasons Archive
- Thumbnail Fetching
- Title Truth Check
- Quote Word Restoration
- Smoke Test Checks
- Case Library and Rules
- Eval Count Reporting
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
- Careful Truth Rules
- City-Team Rules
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
- Direct Quote Verification
- Reddit Hot Titles
- Magazine Not a Person
- Git File Reader
- Final Read Picture Rules
- Flexible Short Length
- Final Read Picture Rules
- Flexible Short Length
- Context Naming Rules
- Named Team Years
- Model Usage Recording
- One Page One Person
- Named Team Tenure Checks
- Replay and Dangling Reference Checks
- On-Record Beat Reporter Quotes
- Photo Owner Name Rules
- Photo Name Ownership Rules
- Private Reports Stay Private
- Private Report Handling
- Writer-Critic Two-Version Drafts
- Stated Shock Hook Rules
- Sheets Opened Once
- Who Said It Checks
- Source Attribution and Truth Checks
- Same Headline Repeats
- Top-Up Team Ordering
- Beef and Rumor Shapes
- Trend Hits and Surname Checks
- Test Settings Defaults
- Story Shape Templates
- Calibration Keeps Hook Parts
- Hook Names People
- National Colours Rules
- Shared Stage Definitions
- Receipts Toggle
- Unjudged Photo Top-Up
- Project README Overview

## God Nodes (most connected - your core abstractions)
1. `StubModel` - 78 edges
2. `build_short()` - 65 edges
3. `replace_line()` - 44 edges
4. `fold()` - 43 edges
5. `Stage3` - 31 edges
6. `collect_for()` - 30 edges
7. `between()` - 29 edges
8. `_Run` - 28 edges
9. `run()` - 27 edges
10. `render()` - 27 edges

## Surprising Connections (you probably didn't know these)
- `Short story structure (context line, middle of action, detail, why, take, question)` --semantically_similar_to--> `Hook rule (8-12 words, first 3-4 seconds)`  [INFERRED] [semantically similar]
  voice.md → docs/OPERATIONS.md
- `What I will not claim (sourced facts only, rumors attributed)` --semantically_similar_to--> `Trusted sources (D29) and unsourced claim repair (D95)`  [INFERRED] [semantically similar]
  voice.md → docs/OPERATIONS.md
- `keep()` --calls--> `ask()`  [INFERRED]
  src/calib.py → src/diagnose_commons.py
- `render.py face_focus (face-aware crops/captions/motion)` --conceptually_related_to--> `Stage 5: video assembly (MP4)`  [INFERRED]
  assets/models/README.md → docs/OPERATIONS.md
- `Core dependencies (feedparser, trafilatura, google-api, pillow, googlenewsdecoder, opencv-python-headless)` --conceptually_related_to--> `Stage 1/1b: headline collection and audience signals`  [INFERRED]
  requirements.txt → docs/OPERATIONS.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Model call budget** — claude_model_call_caps, claude_monthly_budget, claude_reconciliation, graphify_out_model_calls [EXTRACTED 0.90]
- **Per-line photo selection rules** — docs_operations_line_person_rule, docs_operations_team_era_rule, docs_operations_own_category, docs_operations_photo_tagger, docs_operations_person_identification [EXTRACTED 1.00]
- **NBA pipeline stage sequence (collect.yml)** — docs_operations_stage1_collection, docs_operations_stage2_editor, docs_operations_stage3_scripts, docs_operations_stage4_voice, docs_operations_stage4c_media, docs_operations_stage4d_final_read, docs_operations_stage4e_fix, docs_operations_stage5_render, docs_operations_publication_gate [EXTRACTED 1.00]
- **Skills that score hooks with hookscore.py** — vendor_youtube_agent_skill_readme_hookscore_tool, vendor_youtube_agent_skill_skills_yt_script_skill_yt_script, vendor_youtube_agent_skill_skills_yt_shorts_skill_yt_shorts, vendor_youtube_agent_skill_skills_yt_audit_skill_yt_audit [EXTRACTED 1.00]
- **Retention diagnosis: hook leak, cliffs, slide** — vendor_youtube_agent_skill_skills_yt_retention_skill_hook_leak, vendor_youtube_agent_skill_skills_yt_retention_skill_cliffs, vendor_youtube_agent_skill_skills_yt_retention_skill_slide, vendor_youtube_agent_skill_readme_retention_tool [EXTRACTED 1.00]
- **Skills ending in the ship-it-or-change-it gate** — vendor_youtube_agent_skill_readme_ship_it_or_change_it_gate, vendor_youtube_agent_skill_skills_yt_audit_skill_yt_audit, vendor_youtube_agent_skill_skills_yt_chapters_skill_yt_chapters, vendor_youtube_agent_skill_skills_yt_comment_skill_yt_comment, vendor_youtube_agent_skill_skills_yt_edit_skill_yt_edit, vendor_youtube_agent_skill_skills_yt_package_skill_yt_package, vendor_youtube_agent_skill_skills_yt_plan_skill_yt_plan, vendor_youtube_agent_skill_skills_yt_retention_skill_yt_retention, vendor_youtube_agent_skill_skills_yt_script_skill_yt_script, vendor_youtube_agent_skill_skills_yt_seo_skill_yt_seo, vendor_youtube_agent_skill_skills_yt_shorts_skill_yt_shorts, vendor_youtube_agent_skill_skills_yt_viral_skill_yt_viral [EXTRACTED 1.00]
- **Script writing templates and craft** — voice_story_structure, voice_beef_shape, voice_rumor_shape, voice_but_so_rule, voice_writing_craft [EXTRACTED 1.00]
- **Graph sync flow** — scripts_graphify_sync, graphify_out_needs_update, graphify_out_stale_docs, claude_graphify_sync_workflow, claude_graphify_graph_branch [INFERRED 0.75]
- **Private tier knowledge flow** — scripts_project_knowledge, claude_project_knowledge, claude_private_tier, handoff, claude_check_staged [INFERRED 0.75]

## Communities (244 total, 137 thin omitted)

### Community 0 - "Short Script Fact-Checking"
Cohesion: 0.04
Nodes (45): add_cta(), ask_claude(), build_short(), check_limit(), check_title_truth(), closeness(), closest(), decode_google() (+37 more)

### Community 1 - "Video rendering and captions"
Cohesion: 0.05
Nodes (43): jobs, samples, name, on, workflow_dispatch, permissions, contents, runs-on (+35 more)

### Community 2 - "Claim Compliance Checks"
Cohesion: 0.06
Nodes (39): ambiguous_deciders(), attributed_anywhere(), bare_claims(), check_claims(), check_fabrication(), check_headline(), check_originality(), check_social_proof() (+31 more)

### Community 3 - "Claim compliance checks"
Cohesion: 0.05
Nodes (36): ask(), caption(), main(), members(), add_wiki_career(), category_files(), files_in(), subcats() (+28 more)

### Community 4 - "Chosen Story Evaluation"
Cohesion: 0.05
Nodes (8): ChosenStoriesEval, HookTruthByParts, OnlyAHeadlineIsSkipped, QualityEval, make(), QuickEval, run(), spy()

### Community 5 - "Face and image selection"
Cohesion: 0.07
Nodes (27): college_faces(), count_scene(), count_scenes(), download(), event_of(), fill_empty(), next_face(), next_spare() (+19 more)

### Community 6 - "Regression Test Gates"
Cohesion: 0.04
Nodes (15): AptPackagesCached, EmptyBeats, GateKnowsOwnCategory, GateUsesMediaRules, Initials, ModelIsRecorded, NoNameBeforeItsImport, OneEraRule (+7 more)

### Community 7 - "Media preview workflow"
Cohesion: 0.08
Nodes (8): Base, TestCall, TestGraphifyMeter, init(), TestGraphifyPlan, flaky(), ReadingAndQuestions, fetch()

### Community 8 - "Claude editor pipeline"
Cohesion: 0.06
Nodes (29): ask_claude(), birth_year(), about(), check_limit(), check_model(), clean(), commons_trusted(), commons_videos() (+21 more)

### Community 9 - "Calibration workflow"
Cohesion: 0.07
Nodes (30): ask_claude(), build_input(), check_limit(), check_model(), fold(), formats_on(), headline_people(), history_note() (+22 more)

### Community 10 - "Audio silence cutting"
Cohesion: 0.05
Nodes (39): runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, env, CHANNEL (+31 more)

### Community 11 - "Graphify Sync Workflow"
Cohesion: 0.04
Nodes (45): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER, GIT_AUTHOR_EMAIL (+37 more)

### Community 12 - "YouTube Shorts editing playbook"
Cohesion: 0.05
Nodes (5): ArticleSignsByMeaning, down(), PictureWordsByMeaning, SignalWordsByMeaning, StoryWordsByMeaning

### Community 13 - "Hook and Video Formulas"
Cohesion: 0.08
Nodes (36): 21 Hook Formulas (hooks.json), chapters.py (validated chapters), deadair.py (edit decision list), hookscore.py (5-property hook panel), retention.py (where viewers left, and why), Six Dependency-free Python Tools, swipe.py (outliers by own-channel multiple), title.py (title + thumbnail linter) (+28 more)

### Community 14 - "Audio Silence Cutting"
Cohesion: 0.09
Nodes (24): apply_cuts(), main(), pcm(), shift(), silence_cut(), sound_end(), chapters_for(), main() (+16 more)

### Community 15 - "Stage 3 script tests"
Cohesion: 0.08
Nodes (20): cost_of(), estimate(), from_env(), graphify_caps(), graphify_cli_model(), GraphifyMeter, label_calls(), ledger_summary() (+12 more)

### Community 16 - "Graphify sync workflow"
Cohesion: 0.05
Nodes (3): Stage3, fake(), down()

### Community 17 - "Photo Selection by Era"
Cohesion: 0.06
Nodes (23): beat_seconds(), collect_for(), contact_sheet(), fresh_first(), hook_text(), line_men(), not_a_person(), page_person() (+15 more)

### Community 18 - "Google Trends momentum signals"
Cohesion: 0.08
Nodes (21): banned_check(), check_hook_truth(), clash_count(), _clause_words(), first_words(), fix_hook_detail(), hook_flaws(), hook_part_faults() (+13 more)

### Community 19 - "Eval Run Cleanup"
Cohesion: 0.10
Nodes (19): class_counts(), classes_of(), clean_work(), _Done, editor_format(), git(), keep(), Limit (+11 more)

### Community 20 - "Weekly Pipeline Workflow"
Cohesion: 0.06
Nodes (34): concurrency, cancel-in-progress, group, env, CHANNEL, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER (+26 more)

### Community 21 - "Graphify Reconciliation"
Cohesion: 0.10
Nodes (17): cautious(), changed_lines(), digest(), ends_of(), file_reader(), files_of(), fingerprint(), locate_segment() (+9 more)

### Community 22 - "National team photo rules"
Cohesion: 0.09
Nodes (8): _ask_once(), check_model(), safe_text(), TestCliContract, git(), make_public_repo(), TestIncremental, TestThisRepository

### Community 23 - "Photo contact sheet judging"
Cohesion: 0.08
Nodes (18): errors_of(), fix_ok(), fix_short(), fix_text(), load(), main(), refresh_checks(), refused_pictures() (+10 more)

### Community 24 - "Diagnose workflow"
Cohesion: 0.12
Nodes (4): HisNationalTeamWhenNoNBAPhoto, TheLinesManOnly, TopUpsReadTheNoteFirst, WhoTheWriterPutOnScreen

### Community 25 - "Benchmark workflow"
Cohesion: 0.11
Nodes (8): D96MeaningLibrary, LibraryShape, load(), lookup_failed(), P1WhoLibrary, P2UniformLibrary, Q1HookPartsLibrary, Snapshot

### Community 26 - "API Keys and Pipeline Runs"
Cohesion: 0.06
Nodes (31): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, PIXABAY_API_KEY, SAVE_RUN_REPORT, WIKIMEDIA_TOKEN, YT_CLIENT_SECRET (+23 more)

### Community 27 - "Diagnose Workflow"
Cohesion: 0.06
Nodes (30): runs-on, steps, timeout-minutes, NAMES, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, URL, WIKIMEDIA_TOKEN (+22 more)

### Community 28 - "Pipeline secrets workflow"
Cohesion: 0.08
Nodes (15): full_name_in_title(), group_of(), his_own(), lock_allows(), name_parts(), name_suffix(), names_him(), photo_owner() (+7 more)

### Community 29 - "Text check replay"
Cohesion: 0.11
Nodes (18): end_card_at(), item_key(), key_words(), main(), mark_receipt(), no_repeats(), norm(), opening_picture() (+10 more)

### Community 30 - "Meaning library tests"
Cohesion: 0.07
Nodes (28): runs-on, steps, timeout-minutes, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, CLAUDE_MODEL, DISABLE_AUTOUPDATER (+20 more)

### Community 31 - "Quality eval set"
Cohesion: 0.07
Nodes (29): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, EVAL_BASE, EVAL_FROM, EVAL_LABEL, EVAL_STORIES, NBA_FORMATS, OPENVERSE_CLIENT_ID (+21 more)

### Community 32 - "Eval run cleanup"
Cohesion: 0.14
Nodes (6): insert_after(), reasons(), restored(), TestCliMapping, TestFormatting, TestTheFive

### Community 33 - "Graphify Knowledge Sync"
Cohesion: 0.15
Nodes (15): community_names(), counts(), drop_semantic(), fetch(), git(), graphify(), is_semantic(), pending_docs() (+7 more)

### Community 34 - "Music and Credits Ledger"
Cohesion: 0.09
Nodes (16): career_teams(), career_unknown(), credits(), file_hash(), flickr_licence(), load_json(), locks_line(), main() (+8 more)

### Community 35 - "Quote Marking Tests"
Cohesion: 0.10
Nodes (3): CopiedQuoteGetsMarks, ReceiptsFormat, Script

### Community 36 - "Photo tagging"
Cohesion: 0.10
Nodes (9): Base, base_text(), haiku_edits(), label_quotes(), load_graph(), renamed(), TestHaikuReplay, TestPartialExtraction (+1 more)

### Community 37 - "Anchor verification tests"
Cohesion: 0.15
Nodes (16): google_trends(), judge_signals(), judged(), main(), mentions(), nba_text(), noise(), reddit_heat() (+8 more)

### Community 38 - "RSS story collection"
Cohesion: 0.12
Nodes (5): replace_line(), TestFailureAndRepeat, cli(), TestGraphifyBudgets, TestSyncReport

### Community 39 - "Georgian Unicode Search Tests"
Cohesion: 0.12
Nodes (5): Base, TestGeorgianAndUnicode, TestIndex, TestPrivacy, TestRetrieval

### Community 40 - "Hook readiness checks"
Cohesion: 0.11
Nodes (3): EveryPhotoLookedAt, thumbs(), ask()

### Community 41 - "Graph failure and repeat tests"
Cohesion: 0.11
Nodes (14): checked_receipt(), words(), missing_inside(), quote_check(), quote_match(), quoted_in_sources(), quotes_in(), quotes_outside_marks() (+6 more)

### Community 43 - "Model Verification Anchors"
Cohesion: 0.15
Nodes (3): StubModel, TestDeletionAndHyperedges, TestShortHeadingsAndInferred

### Community 44 - "Workflow Dispatch Inputs"
Cohesion: 0.09
Nodes (23): default, description, required, default, description, required, default, description (+15 more)

### Community 45 - "Project knowledge indexing"
Cohesion: 0.25
Nodes (5): anchor_text(), read(), locate(), location(), _Run

### Community 46 - "Publish Gate Decisions"
Cohesion: 0.16
Nodes (13): check_editorial(), check_final_read(), check_music(), check_technical(), check_visuals(), decide(), full_name_in(), group_of() (+5 more)

### Community 47 - "Niche Benchmark Analysis"
Cohesion: 0.16
Nodes (11): drama(), judge_titles(), main(), off_niche(), pct(), save_niche(), seconds(), load_csv() (+3 more)

### Community 48 - "Historical beefs for weak days"
Cohesion: 0.16
Nodes (11): decision_ids(), digest(), entries(), first_id(), keyed(), paragraphs(), parse_commits(), parse_private() (+3 more)

### Community 49 - "Category parent proof tests"
Cohesion: 0.18
Nodes (8): find_quote(), is_ast(), line_set(), map_endpoint(), norm(), quote_ok(), spans(), whole_line()

### Community 50 - "Photo Tagging"
Cohesion: 0.14
Nodes (12): _apply(), _cache(), group_photo(), parse_answer(), parse_tags(), photo_line(), _save(), shortlists() (+4 more)

### Community 51 - "Claude call budget"
Cohesion: 0.16
Nodes (11): cluster(), dedupe(), fetch_all(), judge_titles(), main(), normalize(), score(), spec_title() (+3 more)

### Community 52 - "Evergreen Historical Stories"
Cohesion: 0.18
Nodes (11): about_them(), candidates(), fold(), fresh_news(), judge_about(), key_of(), mark_used(), names_both() (+3 more)

### Community 53 - "Release and token workflow"
Cohesion: 0.18
Nodes (3): block(), ClaudeCliModel, resolve_claude()

### Community 54 - "Speech Line Detection"
Cohesion: 0.12
Nodes (11): is_person_desc(), is_speech_line(), judged_man(), _line_key(), line_lock(), name_words_ok(), outside_person(), outside_speaker() (+3 more)

### Community 55 - "Graph workspace tests"
Cohesion: 0.12
Nodes (12): concurrency, cancel-in-progress, group, name, on, workflow_dispatch, permissions, contents (+4 more)

### Community 56 - "Eval Workflow"
Cohesion: 0.16
Nodes (11): concurrency, cancel-in-progress, group, name, permissions, contents, download(), installed() (+3 more)

### Community 57 - "JSON answer retry tests"
Cohesion: 0.20
Nodes (10): check(), dangling(), edge_key(), hyperedges(), links(), provenance(), same_spans(), snapshot() (+2 more)

### Community 58 - "Voice model installer"
Cohesion: 0.20
Nodes (10): confirmed(), doubt_is_error(), judge(), lines_of(), load(), main(), picture_line(), read() (+2 more)

### Community 59 - "Story test cases"
Cohesion: 0.17
Nodes (5): between(), delete_lines(), TestObsoleteAndNew, TestScope, triples()

### Community 60 - "Ask-Again Parsing Tests"
Cohesion: 0.15
Nodes (3): OneJsonOrAskAgain, run(), StyleWordsByMeaning

### Community 61 - "Current team and photo era"
Cohesion: 0.17
Nodes (10): check_public(), check_staged(), git(), guard_private(), main(), norm(), private_lines(), pull() (+2 more)

### Community 62 - "Historic beefs fill tests"
Cohesion: 0.15
Nodes (4): load_store(), Model, ModelUnavailable, ReconcileError

### Community 63 - "Fix-after-read loop tests"
Cohesion: 0.12
Nodes (15): concurrency, cancel-in-progress, group, jobs, smoke, name, on, push (+7 more)

### Community 64 - "Private knowledge guard"
Cohesion: 0.12
Nodes (9): era_allowed(), jersey_team(), look_alike_name(), national_photo(), photo_era_of(), same_first(), team_fits(), topup_ok() (+1 more)

### Community 65 - "Official NBA results check"
Cohesion: 0.14
Nodes (8): face_focus(), motion(), photo_bg(), run(), sfx_track(), still_segment(), video_segment(), yunet_faces()

### Community 66 - "Story Truth Test Cases"
Cohesion: 0.16
Nodes (3): short(), src(), Story

### Community 69 - "CLAUDE.md graph and knowledge notes"
Cohesion: 0.28
Nodes (9): annotate(), confirm(), _get(), recent_games(), record(), season_of(), team_games(), teams() (+1 more)

### Community 70 - "Private tier knowledge docs"
Cohesion: 0.13
Nodes (15): CLAUDE_CODE_OAUTH_TOKEN, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, PIXABAY_API_KEY, RUN, WIKIMEDIA_TOKEN, jobs, preview (+7 more)

### Community 71 - "Knowledge retrieval and briefs"
Cohesion: 0.13
Nodes (15): WIKIMEDIA_TOKEN, steps, continue-on-error, env, name, run, uses, with (+7 more)

### Community 73 - "Thumbnail and Overlay Rendering"
Cohesion: 0.18
Nodes (8): credit_of(), cta_card(), engage_line(), font(), gradient(), overlay(), vs_frame(), wrap_px()

### Community 74 - "Overstated hook checks"
Cohesion: 0.19
Nodes (4): family(), Knowledge, stems(), words()

### Community 80 - "Repo Documentation and Privacy"
Cohesion: 0.18
Nodes (12): BACKLOG.md, check-staged command, pre-commit hook, Private tier, Project knowledge, Public repository rule, DECISIONS.md, DEFERRED.md (+4 more)

### Community 81 - "Editorial Style and Rules"
Cohesion: 0.21
Nodes (10): Article signals: official, fan reaction, accused response, reconciliation (D96), Fact sheet (D82): verbatim facts/quotes/attributions, Hook rule (8-12 words, first 3-4 seconds), Strategist -> writer -> critic editor, Stage 3: scripts, hooks and titles, Trusted sources (D29) and unsourced claim repair (D95), Words I never use (stock openers, catchphrases, AI filler), Short story structure (context line, middle of action, detail, why, take, question) (+2 more)

### Community 82 - "Screen-name photo tests"
Cohesion: 0.15
Nodes (7): bare_opinion(), borrowed_take(), content_words(), gives_reason(), retention_check(), stage_of(), weak_payoff()

### Community 83 - "Unknown career lock tests"
Cohesion: 0.15
Nodes (4): CategoryParentsProveIt, Footage, MediaCase, _photo()

### Community 87 - "Fix-after-read script"
Cohesion: 0.24
Nodes (9): band(), brevity(), classify(), curiosity(), main(), report(), score(), specificity() (+1 more)

### Community 88 - "Smoke test tool"
Cohesion: 0.23
Nodes (5): check(), fixed_track(), main(), pictures(), prepare()

### Community 89 - "Channel state persistence"
Cohesion: 0.27
Nodes (5): bundle_run(), copy_tree(), git(), restore(), save()

### Community 93 - "Photo fit scoring tests"
Cohesion: 0.18
Nodes (10): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, name (+2 more)

### Community 94 - "Story word judgement tests"
Cohesion: 0.22
Nodes (5): candidates(), frames_of(), image_ok(), photo_window(), sheet_names()

### Community 95 - "Chapters and edit list tools"
Cohesion: 0.29
Nodes (5): members(), replay(), spoken_of(), text_findings(), then_findings()

### Community 96 - "Ambiguous Attribution Judging"
Cohesion: 0.18
Nodes (6): attributed_in(), hook_order_key(), judge_ambiguous(), judged_attributions(), mark_bare_reports(), truth_order()

### Community 100 - "Graphify Sync Tests"
Cohesion: 0.29
Nodes (7): keywords(), main(), mmss(), load(), main(), norm(), parse_ts()

### Community 101 - "Copied Quote Marking"
Cohesion: 0.22
Nodes (10): Graph sync, graphify-graph branch, graphify-sync workflow, /graphify --update, Per-run model call caps (GRAPHIFY_EXTRACT_*, GRAPHIFY_LABEL_*), GRAPHIFY_MODEL_MONTHLY_BUDGET_USD, Reconciliation, graphify-out/model_calls.jsonl (+2 more)

### Community 102 - "Fill Reason Tracking"
Cohesion: 0.27
Nodes (7): build_private(), build_public(), check_records(), load(), public_files(), rebuild(), write()

### Community 108 - "Video Rendering and Face Focus"
Cohesion: 0.22
Nodes (8): render.py face_focus (face-aware crops/captions/motion), YuNet face detector model (face_detection_yunet_2023mar.onnx), Audience signals name-matching (D86, D87), Smoke test smoke.yml (D77), Stage 1/1b: headline collection and audience signals, Stage 5: video assembly (MP4), Anton Font - SIL Open Font License 1.1, Core dependencies (feedparser, trafilatura, google-api, pillow, googlenewsdecoder, opencv-python-headless)

### Community 109 - "Pipeline Env Config"
Cohesion: 0.22
Nodes (9): env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, DISABLE_AUTOUPDATER, MUSIC_UNDER_DB, NBA_FORMATS (+1 more)

### Community 110 - "Wikimedia HTTP Client"
Cohesion: 0.33
Nodes (4): fetch(), headers(), is_wiki(), _retry_after()

### Community 112 - "Text Anchor Location Tests"
Cohesion: 0.33
Nodes (4): Category, spy(), no_wikidata(), fake()

### Community 113 - "Article Sign Judgment"
Cohesion: 0.25
Nodes (4): get(), _fake_media_get(), get(), _fake_meta_judge()

### Community 121 - "Audio Pause Timing"
Cohesion: 0.25
Nodes (8): Quality eval workflow eval.yml (23 stories), Article must be readable rule (D57), No-repeat rule (made.json 7 days, feud 48h, D53, D96), Pinned Claude models claude-sonnet-5-5 / claude-haiku-5-5 (D85), Rollback procedures, Stage 2: Claude editor story selection, Private state repo nba-rumors-state, Virality score (0-100, minimum 60, max 2 scripts/run)

### Community 122 - "Receipts Short Format"
Cohesion: 0.25
Nodes (8): Line's own person rule (D91, D92, D94), Media sources: Wikimedia Commons, Openverse, Flickr, Pixabay; no YouTube frames, Player's own Commons category (D79), Story person identification via Wikipedia (D73 suffixes), Photo tagger and photo_tags.json, Stage 4c: images and clips, Team/era rule for photos (jersey, pre-NBA, national team), Format: Shorts 25-35s (60-80 words), faceless licensed media, no logos

### Community 123 - "Short Run Settings"
Cohesion: 0.25
Nodes (8): env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, DISABLE_AUTOUPDATER, MUSIC_UNDER_DB, SHORTS_PER_RUN

### Community 124 - "Eval Workflow and Model Pins"
Cohesion: 0.25
Nodes (8): with, cache, name, path, python-version, repository, retention-days, token

### Community 135 - "Final Publication Laws"
Cohesion: 0.33
Nodes (7): collect.yml NBA pipeline run order, NBA Rumors Operations Guide (Georgian), diagnose.yml, media-preview.yml, weekly.yml, Stage 4/4b: voice and pause trimming, Stage 4d: independent final read (D76, D80), Stage 4e: fix confirmed issues and recheck, Voice dependencies (chatterbox-tts, kokoro, soundfile, faster-whisper)

### Community 136 - "Independent Final Read"
Cohesion: 0.29
Nodes (7): run_archive, on, workflow_dispatch, default, description, required, inputs

### Community 137 - "Last Lists Pair Matching"
Cohesion: 0.38
Nodes (3): main(), shots(), tile()

### Community 138 - "Feud Repeat Limit"
Cohesion: 0.29
Nodes (4): _fold(), key_for(), surname_of(), surname_owners()

### Community 150 - "Openverse Fallback Kept"
Cohesion: 0.33
Nodes (5): Case library tests/cases/ (p1_who, p2_uniform, e1_choice, f1_facts, d96_p_words, s1_style), FAILURE_CLASSES.md (P1, P2, P3, F1, F2, S1, E1, Q1, R1), Stage 6: publication gate (PASS/REVIEW/REJECT, 13 checks), Exact quotes; 12+ copied words gives REVIEW, Hook/title truth check against sources (D91 stricter side)

### Community 151 - "Openverse Retry Handling"
Cohesion: 0.33
Nodes (3): names(), momentum(), topic_keys()

### Community 152 - "Picture Reasons Archive"
Cohesion: 0.53
Nodes (3): build(), evergreen_topic(), load()

### Community 153 - "Thumbnail Fetching"
Cohesion: 0.40
Nodes (3): fetch_thumbs(), readable(), sheets()

### Community 154 - "Title Truth Check"
Cohesion: 0.33
Nodes (3): ass_time(), captions(), phrase_groups()

### Community 155 - "Quote Word Restoration"
Cohesion: 0.33
Nodes (3): mark_copied_quotes(), names_of(), new_names_at_exit()

### Community 170 - "Short Picture Redo"
Cohesion: 0.40
Nodes (3): pref(), fill_rank(), hoops()

### Community 171 - "Named Time Team Role"
Cohesion: 0.40
Nodes (3): nbay_year(), wiki_career(), team_name()

### Community 187 - "Verdict Reasons"
Cohesion: 0.50
Nodes (3): git_reader(), read(), split_lines()

## Knowledge Gaps
- **37 isolated node(s):** `graphify-graph branch`, `Reconciliation`, `graphify-out/model_calls.jsonl`, `Smoke test smoke.yml (D77)`, `Anton Font - SIL Open Font License 1.1` (+32 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1553 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **137 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `StubModel` connect `Model Verification Anchors` to `Eval run cleanup`, `Graph Reconcile Anchors`, `Photo tagging`, `RSS story collection`, `Niche benchmark statistics`, `Own-article-first source tests`, `Story test cases`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **What connects `graphify-graph branch`, `Reconciliation`, `graphify-out/model_calls.jsonl` to the rest of the system?**
  _37 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Short Script Fact-Checking` be split into smaller, more focused modules?**
  _Cohesion score 0.03967087863649721 - nodes in this community are weakly interconnected._
- **Why does `jobs` connect `API Keys and Pipeline Runs` to `Graph workspace tests`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._
- **Should `Video rendering and captions` be split into smaller, more focused modules?**
  _Cohesion score 0.05403348554033485 - nodes in this community are weakly interconnected._
- **Should `Claim Compliance Checks` be split into smaller, more focused modules?**
  _Cohesion score 0.06010230179028133 - nodes in this community are weakly interconnected._
- **Should `Claim compliance checks` be split into smaller, more focused modules?**
  _Cohesion score 0.0496031746031746 - nodes in this community are weakly interconnected._