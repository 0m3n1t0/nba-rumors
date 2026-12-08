# Graph Report - nba-rumors  (2026-12-08)

## Corpus Check
- 93 files · ~256,957 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .onnx 1, .ttf 1)

## Summary
- 3359 nodes · 6261 edges · 242 communities (101 shown, 141 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 245 edges (avg confidence: 0.8)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `74fb134d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Voice samples workflow
- Video rendering and captions
- fold
- Claim compliance checks
- QuickEval
- Face and image selection
- test_regressions.py
- Media preview workflow
- Claude editor pipeline
- Calibration workflow
- Audio silence cutting
- script.py
- YouTube Shorts editing playbook
- add_wiki_career
- refresh_checks
- Stage 3 script tests
- Graphify sync workflow
- graphify_reconcile.py
- Google Trends momentum signals
- collect_for
- Base
- collect.yml
- National team photo rules
- Photo contact sheet judging
- Diagnose workflow
- Benchmark workflow
- mark_copied_quotes
- graphify_model.py
- Pipeline secrets workflow
- Text check replay
- Meaning library tests
- Quality eval set
- Eval run cleanup
- Graphify model and ledger
- line_lock
- re
- Photo tagging
- Anchor verification tests
- RSS story collection
- env
- Hook readiness checks
- Graph failure and repeat tests
- Niche benchmark statistics
- get
- media.py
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
- snapshot
- JSON answer retry tests
- Voice model installer
- Story test cases
- TestGraphifyMeter
- Current team and photo era
- Historic beefs fill tests
- Fix-after-read loop tests
- Private knowledge guard
- Official NBA results check
- between
- Picture word judgement tests
- Wikimedia polite requests
- CLAUDE.md graph and knowledge notes
- Private tier knowledge docs
- Knowledge retrieval and briefs
- Music licence and Short credits
- QualityEval
- Overstated hook checks
- Own-article-first source tests
- Scene spread photo tests
- Editorial rules and style
- Ambiguous claim judgement
- WikipediaCareerJoinsWikidata
- Path
- HookTruthByParts
- Screen-name photo tests
- Unknown career lock tests
- Hook scoring tool
- env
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
- inputs
- TestAnchorAndMapRequests
- Publication gate
- fix_ok
- Graphify Sync Tests
- Copied Quote Marking
- Fill Reason Tracking
- Final Read Doubts
- Final Read Error Confirmation
- Voice Check and TTS
- Ambiguous Signal Word Judgment
- Line's Own Person Matching
- Video Rendering and Face Focus
- down
- Wikimedia HTTP Client
- weekly.py
- Text Anchor Location Tests
- Article Sign Judgment
- Player Commons Photo Category
- StaleWikidata
- Fact Sheet Before Writing
- Pre-NBA College Photos
- Additional News Sources
- Non-Sports Person Search
- Past Year and Team Spells
- Audio Pause Timing
- Receipts Short Format
- locate_segment
- Eval Workflow and Model Pins
- Person and Media Rules
- jersey_team
- env
- pathlib
- Workflow Dependency Caching
- Script Stage Gate Decisions
- .ask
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
- replay.py
- Title Truth Check
- Quote Word Restoration
- Smoke Test Checks
- Case Library and Rules
- MustKnowContext
- Stage2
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
- surname_of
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
- OwnCategoryTopUps
- SheetsOpenedAtOnce
- names
- Git File Reader
- RewriteKeepsTheHookRules
- Video Decision Record
- Final Read Picture Rules
- Flexible Short Length
- AQuestionIsNoAnswer
- EmptyBeats
- Model Usage Recording
- EvalSetKept
- Named Team Tenure Checks
- Replay and Dangling Reference Checks
- On-Record Beat Reporter Quotes
- OneEraRule
- Photo Name Ownership Rules
- Pick Sheets by Name
- Private Report Handling
- Writer-Critic Two-Version Drafts
- Stated Shock Hook Rules
- StephenASmithIsAPerson
- Source Attribution and Truth Checks
- Top-Up Team Ordering
- Repeated Headline Detection
- Trend Hits and Surname Checks
- Test Settings Defaults
- Story Shape Templates
- Calibration Keeps Hook Parts
- Shared Stage Definitions
- reddit_titles
- AMagazineIsNoPerson
- Project README Overview
- FreshFightBeatsOldFeud
- OnePageOnePerson

## God Nodes (most connected - your core abstractions)
1. `StubModel` - 71 edges
2. `build_short()` - 65 edges
3. `fold()` - 43 edges
4. `replace_line()` - 39 edges
5. `Stage3` - 31 edges
6. `collect_for()` - 30 edges
7. `between()` - 28 edges
8. `_Run` - 27 edges
9. `run()` - 27 edges
10. `render()` - 27 edges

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

## Communities (242 total, 141 thin omitted)

### Community 0 - "Voice samples workflow"
Cohesion: 0.05
Nodes (43): jobs, samples, name, on, workflow_dispatch, permissions, contents, runs-on (+35 more)

### Community 1 - "Video rendering and captions"
Cohesion: 0.05
Nodes (39): ass_time(), captions(), credit_of(), cta_card(), end_card_at(), engage_line(), face_focus(), focus_of() (+31 more)

### Community 2 - "fold"
Cohesion: 0.06
Nodes (26): college_photo(), fold(), full_name_in_title(), group_of(), his_own(), line_scope(), lock_allows(), look_alike_name() (+18 more)

### Community 3 - "Claim compliance checks"
Cohesion: 0.07
Nodes (35): ambiguous_deciders(), attributed_anywhere(), bare_claims(), check_claims(), check_fabrication(), check_headline(), check_originality(), check_social_proof() (+27 more)

### Community 5 - "Face and image selection"
Cohesion: 0.06
Nodes (30): college_faces(), count_scene(), count_scenes(), event_of(), fill_empty(), next_face(), next_spare(), pick_face() (+22 more)

### Community 6 - "test_regressions.py"
Cohesion: 0.04
Nodes (14): AptPackagesCached, GateKnowsOwnCategory, HisOwnCategoryIsHim, HookNamesPeople, Initials, NationalColoursOnlyOnNationalLines, NoNameBeforeItsImport, OneWhoRule (+6 more)

### Community 7 - "Media preview workflow"
Cohesion: 0.04
Nodes (43): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT (+35 more)

### Community 8 - "Claude editor pipeline"
Cohesion: 0.07
Nodes (28): ask_claude(), build_input(), check_limit(), check_model(), fold(), formats_on(), headline_people(), history_note() (+20 more)

### Community 9 - "Calibration workflow"
Cohesion: 0.05
Nodes (38): runs-on, steps, timeout-minutes, concurrency, cancel-in-progress, group, env, CHANNEL (+30 more)

### Community 10 - "Audio silence cutting"
Cohesion: 0.11
Nodes (17): apply_cuts(), main(), pcm(), shift(), silence_cut(), sound_end(), chapters_for(), main() (+9 more)

### Community 11 - "script.py"
Cohesion: 0.04
Nodes (47): add_cta(), ask_claude(), build_short(), check_limit(), check_title_truth(), closeness(), words(), closest() (+39 more)

### Community 12 - "YouTube Shorts editing playbook"
Cohesion: 0.08
Nodes (36): 21 Hook Formulas (hooks.json), chapters.py (validated chapters), deadair.py (edit decision list), hookscore.py (5-property hook panel), retention.py (where viewers left, and why), Six Dependency-free Python Tools, swipe.py (outliers by own-channel multiple), title.py (title + thumbnail linter) (+28 more)

### Community 13 - "add_wiki_career"
Cohesion: 0.11
Nodes (11): add_wiki_career(), _coach_present(), nbay_year(), spell_years(), wiki_career(), team_name(), wiki_coach_since(), wiki_coach_team() (+3 more)

### Community 14 - "refresh_checks"
Cohesion: 0.14
Nodes (7): refresh_checks(), ambiguous_speech_lines(), ambiguous_time_lines(), ambiguous_titles(), judged_short(), judged_time_lines(), short_questions()

### Community 15 - "Stage 3 script tests"
Cohesion: 0.05
Nodes (3): Stage3, fake(), down()

### Community 16 - "Graphify sync workflow"
Cohesion: 0.04
Nodes (45): concurrency, cancel-in-progress, group, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER, GIT_AUTHOR_EMAIL (+37 more)

### Community 17 - "graphify_reconcile.py"
Cohesion: 0.13
Nodes (14): cautious(), changed_lines(), digest(), ends_of(), file_reader(), files_of(), fingerprint(), make_anchor() (+6 more)

### Community 18 - "Google Trends momentum signals"
Cohesion: 0.15
Nodes (16): google_trends(), judge_signals(), judged(), main(), mentions(), nba_text(), noise(), reddit_heat() (+8 more)

### Community 19 - "collect_for"
Cohesion: 0.06
Nodes (26): ask_claude(), beat_seconds(), check_model(), collect_for(), contact_sheet(), fresh_first(), hook_text(), line_men() (+18 more)

### Community 20 - "Base"
Cohesion: 0.09
Nodes (8): Base, git(), make_public_repo(), TestGeorgianAndUnicode, TestIncremental, TestIndex, TestPrivacy, TestRetrieval

### Community 21 - "collect.yml"
Cohesion: 0.10
Nodes (16): concurrency, cancel-in-progress, group, jobs, pipeline, name, on, workflow_dispatch (+8 more)

### Community 22 - "National team photo rules"
Cohesion: 0.12
Nodes (4): HisNationalTeamWhenNoNBAPhoto, TheLinesManOnly, TopUpsReadTheNoteFirst, WhoTheWriterPutOnScreen

### Community 23 - "Photo contact sheet judging"
Cohesion: 0.11
Nodes (3): EveryPhotoLookedAt, thumbs(), ask()

### Community 24 - "Diagnose workflow"
Cohesion: 0.06
Nodes (30): runs-on, steps, timeout-minutes, NAMES, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, URL, WIKIMEDIA_TOKEN (+22 more)

### Community 25 - "Benchmark workflow"
Cohesion: 0.07
Nodes (28): runs-on, steps, timeout-minutes, env, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, CLAUDE_MODEL, DISABLE_AUTOUPDATER (+20 more)

### Community 26 - "mark_copied_quotes"
Cohesion: 0.33
Nodes (3): mark_copied_quotes(), names_of(), new_names_at_exit()

### Community 27 - "graphify_model.py"
Cohesion: 0.08
Nodes (20): cost_of(), estimate(), from_env(), graphify_caps(), graphify_cli_model(), GraphifyMeter, label_calls(), ledger_summary() (+12 more)

### Community 28 - "Pipeline secrets workflow"
Cohesion: 0.07
Nodes (27): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, OPENVERSE_CLIENT_ID, OPENVERSE_CLIENT_SECRET, PIXABAY_API_KEY, SAVE_RUN_REPORT, WIKIMEDIA_TOKEN, YT_CLIENT_SECRET (+19 more)

### Community 29 - "Text check replay"
Cohesion: 0.11
Nodes (14): fix_text(), checked_receipt(), missing_inside(), quote_check(), quote_match(), quoted_in_sources(), quotes_in(), quotes_outside_marks() (+6 more)

### Community 30 - "Meaning library tests"
Cohesion: 0.11
Nodes (8): D96MeaningLibrary, LibraryShape, load(), lookup_failed(), P1WhoLibrary, P2UniformLibrary, Q1HookPartsLibrary, Snapshot

### Community 31 - "Quality eval set"
Cohesion: 0.16
Nodes (12): confirmed(), doubt_is_error(), judge(), lines_of(), load(), main(), picture_line(), read() (+4 more)

### Community 32 - "Eval run cleanup"
Cohesion: 0.10
Nodes (19): class_counts(), classes_of(), clean_work(), _Done, editor_format(), git(), keep(), Limit (+11 more)

### Community 33 - "Graphify model and ledger"
Cohesion: 0.16
Nodes (14): community_names(), counts(), drop_semantic(), fetch(), git(), graphify(), is_semantic(), pending_docs() (+6 more)

### Community 34 - "line_lock"
Cohesion: 0.12
Nodes (11): is_speech_line(), judged_man(), _line_key(), line_lock(), locks_line(), name_words_ok(), outside_speaker(), people_names() (+3 more)

### Community 35 - "re"
Cohesion: 0.11
Nodes (16): check_hook_truth(), clash_count(), _clause_words(), hook_flaws(), hook_part_faults(), hook_repeats(), nba_hook_score(), _norm() (+8 more)

### Community 36 - "Photo tagging"
Cohesion: 0.09
Nodes (19): pref(), _apply(), _cache(), fetch_thumbs(), fill_ok(), fill_rank(), group_photo(), hoops() (+11 more)

### Community 37 - "Anchor verification tests"
Cohesion: 0.12
Nodes (4): StubModel, TestDeletionAndHyperedges, TestShortHeadingsAndInferred, TestSyncReport

### Community 38 - "RSS story collection"
Cohesion: 0.16
Nodes (11): cluster(), dedupe(), fetch_all(), judge_titles(), main(), normalize(), score(), spec_title() (+3 more)

### Community 39 - "env"
Cohesion: 0.22
Nodes (9): env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, DISABLE_AUTOUPDATER, MUSIC_UNDER_DB, NBA_FORMATS (+1 more)

### Community 40 - "Hook readiness checks"
Cohesion: 0.10
Nodes (11): bare_opinion(), borrowed_take(), content_words(), dangling_refs(), gives_reason(), loops_back(), re_asked(), repair_needed() (+3 more)

### Community 41 - "Graph failure and repeat tests"
Cohesion: 0.16
Nodes (4): replace_line(), TestFailureAndRepeat, cli(), TestGraphifyBudgets

### Community 42 - "Niche benchmark statistics"
Cohesion: 0.16
Nodes (11): drama(), judge_titles(), main(), off_niche(), pct(), save_niche(), seconds(), load_csv() (+3 more)

### Community 43 - "get"
Cohesion: 0.10
Nodes (18): keep(), ask(), caption(), main(), members(), category_files(), about(), files_in() (+10 more)

### Community 44 - "media.py"
Cohesion: 0.08
Nodes (25): birth_year(), check_limit(), clean(), commons_photos(), commons_trusted(), commons_videos(), flickr_photos(), keep_case() (+17 more)

### Community 45 - "Project knowledge indexing"
Cohesion: 0.17
Nodes (10): digest(), entries(), first_id(), keyed(), paragraphs(), parse_private(), parse_public_file(), rebuild() (+2 more)

### Community 46 - "Anchor placement tests"
Cohesion: 0.30
Nodes (4): anchor_text(), read(), location(), _Run

### Community 47 - "Quote finding and mapping"
Cohesion: 0.18
Nodes (8): find_quote(), is_ast(), line_set(), map_endpoint(), norm(), quote_ok(), spans(), whole_line()

### Community 48 - "Historical beefs for weak days"
Cohesion: 0.18
Nodes (11): about_them(), candidates(), fold(), fresh_news(), judge_about(), key_of(), mark_used(), names_both() (+3 more)

### Community 49 - "Category parent proof tests"
Cohesion: 0.11
Nodes (7): CategoryParentsProveIt, get(), _fake_media_get(), _fake_meta_judge(), Footage, MediaCase, _photo()

### Community 50 - "Graphify extraction regression tests"
Cohesion: 0.10
Nodes (7): base_text(), haiku_edits(), label_quotes(), load_graph(), renamed(), TestHaikuReplay, TestQuotes

### Community 51 - "Claude call budget"
Cohesion: 0.18
Nodes (3): block(), ClaudeCliModel, resolve_claude()

### Community 52 - "Formatting edit tests"
Cohesion: 0.16
Nodes (6): Base, insert_after(), TestFormatting, TestPartialExtraction, TestScope, TestTheFive

### Community 53 - "Release and token workflow"
Cohesion: 0.06
Nodes (34): concurrency, cancel-in-progress, group, env, CHANNEL, CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_VERSION, DISABLE_AUTOUPDATER (+26 more)

### Community 54 - "Claude CLI model adapter"
Cohesion: 0.15
Nodes (4): load_store(), Model, ModelUnavailable, ReconcileError

### Community 56 - "snapshot"
Cohesion: 0.20
Nodes (10): check(), dangling(), edge_key(), hyperedges(), links(), provenance(), same_spans(), snapshot() (+2 more)

### Community 58 - "Voice model installer"
Cohesion: 0.15
Nodes (11): concurrency, cancel-in-progress, group, name, permissions, contents, download(), installed() (+3 more)

### Community 59 - "Story test cases"
Cohesion: 0.16
Nodes (3): short(), src(), Story

### Community 60 - "TestGraphifyMeter"
Cohesion: 0.08
Nodes (8): Base, TestCall, TestGraphifyMeter, init(), TestGraphifyPlan, flaky(), ReadingAndQuestions, fetch()

### Community 64 - "Private knowledge guard"
Cohesion: 0.18
Nodes (9): check_public(), check_staged(), git(), guard_private(), main(), norm(), private_lines(), pull() (+1 more)

### Community 65 - "Official NBA results check"
Cohesion: 0.28
Nodes (9): annotate(), confirm(), _get(), recent_games(), record(), season_of(), team_games(), teams() (+1 more)

### Community 66 - "between"
Cohesion: 0.16
Nodes (7): between(), delete_lines(), reasons(), restored(), TestCliMapping, TestObsoleteAndNew, triples()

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
Cohesion: 0.10
Nodes (14): career_teams(), career_unknown(), credits(), file_hash(), flickr_licence(), load_json(), main(), music_kept() (+6 more)

### Community 73 - "QualityEval"
Cohesion: 0.14
Nodes (3): OnlyAHeadlineIsSkipped, QualityEval, make()

### Community 77 - "Editorial rules and style"
Cohesion: 0.21
Nodes (10): Article signals: official, fan reaction, accused response, reconciliation (D96), Fact sheet (D82): verbatim facts/quotes/attributions, Hook rule (8-12 words, first 3-4 seconds), Strategist -> writer -> critic editor, Stage 3: scripts, hooks and titles, Trusted sources (D29) and unsourced claim repair (D95), Words I never use (stock openers, catchphrases, AI filler), Short story structure (context line, middle of action, detail, why, take, question) (+2 more)

### Community 78 - "Ambiguous claim judgement"
Cohesion: 0.15
Nodes (7): gate_statuses(), attributed_in(), hook_order_key(), judge_ambiguous(), judged_attributions(), mark_bare_reports(), truth_order()

### Community 79 - "WikipediaCareerJoinsWikidata"
Cohesion: 0.05
Nodes (7): CollegeDaysBeforeTheDraft, DeadAddressOnce, get(), OnlyTheSpeaker, fake(), RetiredPlaysForNobody, WikipediaCareerJoinsWikidata

### Community 80 - "Path"
Cohesion: 0.17
Nodes (8): candidates(), download(), frames_of(), image_ok(), library_track(), photo_window(), pick_music(), sheet_names()

### Community 84 - "Hook scoring tool"
Cohesion: 0.24
Nodes (9): band(), brevity(), classify(), curiosity(), main(), report(), score(), specificity() (+1 more)

### Community 85 - "env"
Cohesion: 0.07
Nodes (29): BALLDONTLIE_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, EVAL_BASE, EVAL_FROM, EVAL_LABEL, EVAL_STORIES, NBA_FORMATS, OPENVERSE_CLIENT_ID (+21 more)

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
Cohesion: 0.29
Nodes (5): bundle_run(), copy_tree(), git(), restore(), save()

### Community 91 - "Smoke workflow"
Cohesion: 0.18
Nodes (11): WIKIMEDIA_TOKEN, jobs, smoke, runs-on, steps, timeout-minutes, continue-on-error, env (+3 more)

### Community 95 - "Chapters and edit list tools"
Cohesion: 0.29
Nodes (7): keywords(), main(), mmss(), load(), main(), norm(), parse_ts()

### Community 96 - "inputs"
Cohesion: 0.09
Nodes (23): default, description, required, default, description, required, default, description (+15 more)

### Community 98 - "Publication gate"
Cohesion: 0.31
Nodes (6): check_music(), check_visuals(), full_name_in(), group_of(), licence_accepted(), music_record()

### Community 99 - "fix_ok"
Cohesion: 0.24
Nodes (6): fix_ok(), banned_check(), first_words(), fix_hook_detail(), one_question(), rewrite_keeps_hook_rules()

### Community 108 - "Video Rendering and Face Focus"
Cohesion: 0.22
Nodes (8): render.py face_focus (face-aware crops/captions/motion), YuNet face detector model (face_detection_yunet_2023mar.onnx), Audience signals name-matching (D86, D87), Smoke test smoke.yml (D77), Stage 1/1b: headline collection and audience signals, Stage 5: video assembly (MP4), Anton Font - SIL Open Font License 1.1, Core dependencies (feedparser, trafilatura, google-api, pillow, googlenewsdecoder, opencv-python-headless)

### Community 110 - "Wikimedia HTTP Client"
Cohesion: 0.33
Nodes (4): fetch(), headers(), is_wiki(), _retry_after()

### Community 111 - "weekly.py"
Cohesion: 0.21
Nodes (10): build(), evergreen_topic(), load(), channel_videos(), comments(), creds(), main(), retention() (+2 more)

### Community 114 - "Player Commons Photo Category"
Cohesion: 0.33
Nodes (4): Category, spy(), no_wikidata(), fake()

### Community 124 - "Eval Workflow and Model Pins"
Cohesion: 0.25
Nodes (8): Quality eval workflow eval.yml (23 stories), Article must be readable rule (D57), No-repeat rule (made.json 7 days, feud 48h, D53, D96), Pinned Claude models claude-sonnet-5-5 / claude-haiku-5-5 (D85), Rollback procedures, Stage 2: Claude editor story selection, Private state repo nba-rumors-state, Virality score (0-100, minimum 60, max 2 scripts/run)

### Community 125 - "Person and Media Rules"
Cohesion: 0.25
Nodes (8): Line's own person rule (D91, D92, D94), Media sources: Wikimedia Commons, Openverse, Flickr, Pixabay; no YouTube frames, Player's own Commons category (D79), Story person identification via Wikipedia (D73 suffixes), Photo tagger and photo_tags.json, Stage 4c: images and clips, Team/era rule for photos (jersey, pre-NBA, national team), Format: Shorts 25-35s (60-80 words), faceless licensed media, no logos

### Community 126 - "jersey_team"
Cohesion: 0.17
Nodes (6): era_allowed(), jersey_team(), national_photo(), photo_era_of(), team_fits(), topup_ok()

### Community 127 - "env"
Cohesion: 0.25
Nodes (8): env, CHANNEL, CLAUDE_CODE_VERSION, CLAUDE_MODEL, CLAUDE_MODEL_LIGHT, DISABLE_AUTOUPDATER, MUSIC_UNDER_DB, SHORTS_PER_RUN

### Community 128 - "pathlib"
Cohesion: 0.10
Nodes (5): _ask_once(), check_model(), safe_text(), TestCliContract, TestThisRepository

### Community 129 - "Workflow Dependency Caching"
Cohesion: 0.25
Nodes (8): with, cache, key, path, python-version, repository, restore-keys, token

### Community 130 - "Script Stage Gate Decisions"
Cohesion: 0.32
Nodes (5): check_editorial(), check_final_read(), check_technical(), decide(), probe()

### Community 131 - ".ask"
Cohesion: 0.17
Nodes (4): OneJsonOrAskAgain, run(), run(), spy()

### Community 143 - "Pipeline Run Order and Ops"
Cohesion: 0.33
Nodes (7): collect.yml NBA pipeline run order, NBA Rumors Operations Guide (Georgian), diagnose.yml, media-preview.yml, weekly.yml, Stage 4/4b: voice and pause trimming, Stage 4d: independent final read (D76, D80), Stage 4e: fix confirmed issues and recheck, Voice dependencies (chatterbox-tts, kokoro, soundfile, faster-whisper)

### Community 144 - "Smoke Workflow Concurrency"
Cohesion: 0.29
Nodes (6): concurrency, cancel-in-progress, group, name, permissions, contents

### Community 153 - "replay.py"
Cohesion: 0.18
Nodes (8): members(), picture_findings(), replay(), spoken_of(), text_findings(), then_findings(), fact_check(), numbers()

### Community 157 - "Case Library and Rules"
Cohesion: 0.33
Nodes (5): Case library tests/cases/ (p1_who, p2_uniform, e1_choice, f1_facts, d96_p_words, s1_style), FAILURE_CLASSES.md (P1, P2, P3, F1, F2, S1, E1, Q1, R1), Stage 6: publication gate (PASS/REVIEW/REJECT, 13 checks), Exact quotes; 12+ copied words gives REVIEW, Hook/title truth check against sources (D91 stricter side)

### Community 172 - "surname_of"
Cohesion: 0.29
Nodes (4): _fold(), key_for(), surname_of(), surname_owners()

### Community 173 - "Workflow Trigger Config"
Cohesion: 0.40
Nodes (5): on, push, workflow_dispatch, branches, paths

### Community 190 - "names"
Cohesion: 0.33
Nodes (3): names(), momentum(), topic_keys()

### Community 191 - "Git File Reader"
Cohesion: 0.50
Nodes (3): git_reader(), read(), split_lines()

## Knowledge Gaps
- **37 isolated node(s):** `/graphify --update`, `pre-commit hook`, `Indexed record types`, `Private state repo`, `BACKLOG.md (private)` (+32 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1548 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **141 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Stage3` connect `Stage 3 script tests` to `pathlib`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **What connects `/graphify --update`, `pre-commit hook`, `Indexed record types` to the rest of the system?**
  _37 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Voice samples workflow` be split into smaller, more focused modules?**
  _Cohesion score 0.05403348554033485 - nodes in this community are weakly interconnected._
- **Why does `StubModel` connect `Anchor verification tests` to `TestAnchorAndMapRequests`, `between`, `Graph failure and repeat tests`, `Graphify extraction regression tests`, `Formatting edit tests`, `Graph workspace tests`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **Should `Video rendering and captions` be split into smaller, more focused modules?**
  _Cohesion score 0.054987212276214836 - nodes in this community are weakly interconnected._
- **Should `fold` be split into smaller, more focused modules?**
  _Cohesion score 0.06037414965986394 - nodes in this community are weakly interconnected._
- **Should `Claim compliance checks` be split into smaller, more focused modules?**
  _Cohesion score 0.06830601092896176 - nodes in this community are weakly interconnected._