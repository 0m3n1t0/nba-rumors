## Graph sync

- graphify-out/ is not committed. After every push to main the `graphify-sync` workflow updates the graph on the `graphify-graph` branch. At the start of a session, run `python scripts/graphify_sync.py pull` to fetch it into graphify-out/ (it leaves the local cache and settings alone).
- If graphify-out/needs_update exists, the docs listed in graphify-out/STALE_DOCS.txt either could not be re-extracted on GitHub yet (run `/graphify --update` for them before relying on their part of the graph) or still have cross-document links or evidence to verify (the next sync retries them; its run summary says which and why). A link left unverified because one of its ends could only be restored is the exception: it is not asked about again until the content of a file it rests on, or its evidence, changes; meanwhile it stays unverified and its doc stays listed.
- graphify's own model calls (re-extracting changed docs, naming communities) are capped per run (`GRAPHIFY_EXTRACT_*`, `GRAPHIFY_LABEL_*`) and share the monthly budget with reconciliation (`GRAPHIFY_MODEL_MONTHLY_BUDGET_USD`); every call is in graphify-out/model_calls.jsonl. A doc that does not fit stays pending and is listed in STALE_DOCS.txt.

## Project knowledge

Decisions, permanent rules, failure classes, regressions, deferred work and version pins are indexed by
`scripts/project_knowledge.py`: each record points to the file and lines where it is written. Old chats are
never a source.

Rules:
- Before starting a task, and before the first graphify query for it, run
  `python scripts/project_knowledge.py query "<the task in one sentence>"`, then a second query with its key
  terms in English and in Georgian, with synonyms (add `--files <path> ...` when the files are known). Read only
  the lines each record's `read` points to, and follow every standing rule the answer lists. Records under
  "Current state" come from HANDOFF.md: temporary context, never a rule.
- Then, before any grep, search or source-file read for the task, use the graph in graphify-out/, populated by the Graph sync process above:
  1. Run graphify query "TASK_DESCRIPTION".
  2. Run graphify explain "FILE_OR_NODE" for the most relevant result.
  3. Run graphify path "SOURCE" "TARGET" when you need to understand the relationship between two results.
  Read only the source lines identified by Project Knowledge and Graphify. Open more of a file only when necessary.
- The private tier (the private state repo's PROJECT.md, DECISIONS.md, DEFERRED.md, FAILURE_CLASSES.md,
  BACKLOG.md, CLAUDE.md and HANDOFF.md) lives only on GitHub, in `0m3n1t0/nba-rumors-state` (main). A session
  works on a temporary copy in the private folder (`<temp>/nba-rumors-private/`, `NBA_RUMORS_PRIVATE_DIR` to
  move it), which must never be inside this repository and is never kept: the SessionEnd hook deletes it
  unless a change in it is not written back yet.
- Session start (`.claude/settings.json` runs `scripts/session_hooks.py start`, the same on Windows and in
  Claude Code on the web): graphify at the version `graphify-sync.yml` pins, the graph pull, the private
  `pull`, `build`, and the pre-commit hook; in a cloud session also the state repo's own hooks. Read its
  "Session start" line and its warnings; by hand: `python scripts/graphify_sync.py pull`, then
  `python scripts/project_knowledge.py pull` and `python scripts/project_knowledge.py build`.
- Writeback: after editing a private file, in the same step run
  `python scripts/project_knowledge.py push -m "<what changed and why>"` (one commit on the state repo's main),
  then `build`. A push refused because the file also changed on GitHub leaves `FILE.remote` beside it: merge
  it into the file, delete `FILE.remote`, push again. `pull` never overwrites a change not written back yet.
- This repository and its graphify-graph branch are public. Never copy text from the private files into a file,
  commit message, pull request, issue, comment or graph artifact here. Before every commit run
  `python scripts/project_knowledge.py check-staged` (the pre-commit hook runs it when it is installed).
