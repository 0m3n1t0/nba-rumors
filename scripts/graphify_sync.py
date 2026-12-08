"""Keeps the graphify knowledge graph in step with main through the `graphify-graph` branch.

  pull     copy the newest graph from origin/graphify-graph into graphify-out/ (local use;
           the CI restores it the same way)
  update   CI: bring graphify-out/ up to date with the checkout. Code is re-read by AST
           and deleted files are pruned (`graphify update`, no LLM); changed docs are
           re-extracted with the claude-cli backend. A doc that could not be re-extracted is
           listed in STALE_DOCS.txt next to a needs_update flag (and a warning on the run),
           never left stale silently, and is tried again on the next run.
           A doc is extracted on its own, so the links and hyperedges it shares with other
           files are carried through by graphify_reconcile.py: kept while their evidence
           text is still there, removed when it is gone, kept as unverified (and the doc
           listed in STALE_DOCS.txt) when it changed and nothing confirmed it yet. A failed
           reconciliation leaves graphify-out/ exactly as it was before the run.
           The model reconcile asks is off unless GRAPHIFY_RECONCILE_MODEL=claude-cli
           (graphify_model.py; caps: GRAPHIFY_MODEL_FIRST_RUN_MAX_CALLS, GRAPHIFY_MODEL_MAX_CALLS,
           GRAPHIFY_MODEL_BUDGET_USD a run, GRAPHIFY_MODEL_MONTHLY_BUDGET_USD; every call in
           graphify-out/model_calls.jsonl, which travels with the graph so the month adds up).
           More pending docs than GRAPHIFY_MAX_DOCS_PER_RUN: none is extracted that run. The public knowledge index
           (project_knowledge.py, knowledge-public.json) is rebuilt in the same run.
           graphify's own calls are metered (graphify_model.GraphifyMeter, the same ledger):
           extraction only when every call it plans fits GRAPHIFY_EXTRACT_MAX_CALLS and
           GRAPHIFY_EXTRACT_BUDGET_USD and the month (else the docs stay pending); community names
           within GRAPHIFY_LABEL_MAX_CALLS and GRAPHIFY_LABEL_BUDGET_USD. An extraction that leaves
           any of its docs pending is undone as a whole. Only names the model gave are kept as
           names; a community named by graphify's fallback is asked again on a later run.
  seed     once: in a fresh clone of main (LF line endings, as on the CI) that holds the
           current graph, stamp the manifest against this checkout, then publish
  publish  commit graphify-out/'s portable files to graphify-graph and push it; refused when
           a file carries private knowledge (a private record always; the private files'
           text too when GRAPHIFY_PRIVATE_DIR points at them)

Only the portable files travel. The local cache, graph.html and the machine-specific
.graphify_root / .graphify_python stay where they are; the private knowledge index never
lives under graphify-out/.
"""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import graphify_model as gm
import graphify_reconcile as reconcile
import project_knowledge as knowledge

BRANCH = "graphify-graph"
OUT = Path("graphify-out")
PORTABLE = ["graph.json", "manifest.json", ".graphify_labels.json", "GRAPH_REPORT.md",
            "evidence.json", "knowledge-public.json", "model_calls.jsonl", "needs_update", "STALE_DOCS.txt"]
LEDGER = "model_calls.jsonl"     # every model call reconcile and graphify made (public docs only; no text)
LABELS = ".graphify_labels.json"
FLAGS = ["needs_update", "STALE_DOCS.txt"]
SEMANTIC = ("document", "paper", "image")
EXTRACT, LABEL = gm.GRAPHIFY_KINDS


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, capture_output=True, check=True).stdout


def remote():
    return os.environ.get("GRAPHIFY_REMOTE", "origin")


def fetch():
    """The branch tip, or None while the branch does not exist yet."""
    ref = f"refs/remotes/{remote()}/{BRANCH}"
    try:
        git("fetch", "--quiet", remote(), f"+refs/heads/{BRANCH}:{ref}")
    except subprocess.CalledProcessError:
        return None
    return git("rev-parse", ref).decode().strip()


def graphify(*args, meter=None):
    """`graphify <args>`; with meter (graphify_model.meter_env), in graphify_model's process so
    every claude call it makes is admitted and logged there first."""
    print("$ graphify", *args, flush=True)
    if meter is None:
        return subprocess.run([sys.executable, "-m", "graphify", *args]).returncode
    return subprocess.run([sys.executable, str(Path(gm.__file__).resolve()), "graphify", *args],
                          env={**os.environ, **meter}).returncode


def counts():
    g = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    return len(g["nodes"]), len(g.get("links", g.get("edges", [])))


def is_semantic(path):
    from graphify.detect import DOC_EXTENSIONS, IMAGE_EXTENSIONS, PAPER_EXTENSIONS
    return Path(path).suffix.lower() in DOC_EXTENSIONS | PAPER_EXTENSIONS | IMAGE_EXTENSIONS


def pending_docs():
    """Docs, papers and images whose content differs from the manifest, or that were deleted."""
    from graphify.detect import detect_incremental
    from graphify.paths import out_path
    from graphify.watch import _read_build_excludes, _read_build_gitignore

    r = detect_incremental(Path("."), extra_excludes=_read_build_excludes(out_path()),
                           gitignore=_read_build_gitignore(out_path()))
    found = [f for t in SEMANTIC for f in r.get("new_files", {}).get(t, [])]
    found += [f for f in r.get("deleted_files", []) if is_semantic(f)]
    root = Path(".").resolve()
    rel = lambda f: Path(f).resolve().relative_to(root).as_posix() if Path(f).is_absolute() else Path(f).as_posix()
    return sorted({rel(f) for f in found})


def drop_semantic(docs):
    """Removes the old LLM-extracted nodes of the docs about to be re-extracted.

    graphify refuses a re-extraction that yields fewer nodes for a file than the graph holds
    (its guard against a truncated LLM answer). A doc that lost a section, or a model that
    groups the same text into fewer concepts, trips it on every run, so the doc would stay
    stale for good. These docs are re-extracted anyway, so their old nodes go first. A
    truncated answer is still caught: graphify leaves such a file unstamped, so it stays
    pending and is flagged. Their links and hyperedges to other files go with them;
    reconcile puts back the ones that still hold.
    """
    from graphify.build import _is_ast_tier

    path = OUT / "graph.json"
    g = json.loads(path.read_text(encoding="utf-8"))
    gone = {n["id"] for n in g["nodes"] if n.get("source_file") in docs and not _is_ast_tier(n)}
    g["nodes"] = [n for n in g["nodes"] if n["id"] not in gone]
    key = "links" if "links" in g else "edges"
    g[key] = [l for l in g[key] if l["source"] not in gone and l["target"] not in gone]
    for holder in (g, g.get("graph") or {}):
        if "hyperedges" in holder:
            holder["hyperedges"] = [h for h in holder["hyperedges"] if not gone & set(h.get("nodes", []))]
    path.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")


def extract_meter(docs, run, purpose):
    """The meter for extracting these docs this run, or why they are not extracted: every call
    graphify plans has to fit, worst case, before the first one starts. No estimate, no call."""
    from graphify.detect import IMAGE_EXTENSIONS

    max_calls, budget = gm.graphify_caps(EXTRACT)
    present = [d for d in docs if Path(d).exists()]
    try:
        worst = gm.plan_extraction(present)
    except Exception as exc:
        return f"no cost estimate ({exc})"
    why = gm.preflight(OUT / LEDGER, EXTRACT, worst, max_calls, budget, gm.monthly_budget(), run)
    images = sum(1 for d in present if Path(d).suffix.lower() in IMAGE_EXTENSIONS)
    return why or gm.meter_env(EXTRACT, OUT / LEDGER, run, purpose, max_calls, budget, gm.monthly_budget(), images)


def community_names():
    """The communities in graph.json, their saved names, and the name graphify's fallback gives
    each (cluster.label_communities_by_hub on the graph built as `graphify label` builds it)."""
    from graphify.build import build_from_json
    from graphify.cluster import label_communities_by_hub

    raw = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    communities = {}
    for n in raw["nodes"]:
        if n.get("community") is not None:
            communities.setdefault(int(n["community"]), []).append(n["id"])
    hub = label_communities_by_hub(build_from_json(raw, directed=bool(raw.get("directed", False))), communities)
    path = OUT / LABELS
    saved = {int(k): v for k, v in json.loads(path.read_text(encoding="utf-8")).items()} if path.is_file() else {}
    return communities, saved, hub


def unnamed_communities():
    """Marks every community without a name from the model ("Community N", no name, or the
    fallback's name) with the placeholder graphify's --missing-only asks for. Returns them."""
    communities, saved, hub = community_names()
    unnamed = sorted(c for c in communities if saved.get(c) in (None, f"Community {c}", hub.get(c)))
    names = {**{c: v for c, v in saved.items() if c in communities}, **{c: f"Community {c}" for c in unnamed}}
    if communities:
        (OUT / LABELS).write_text(json.dumps({str(c): names[c] for c in sorted(names)}, ensure_ascii=False),
                                  encoding="utf-8")
    return unnamed


def relationships():
    """What labeling must never change: the node ids, and the links (with their tier, _origin)
    and hyperedges, as graphify_reconcile sees them."""
    g = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    keep = ("relation", "confidence", "confidence_score", "source_file", "_origin", "_reconcile")
    return (sorted(n["id"] for n in g["nodes"]),
            sorted(json.dumps([reconcile.edge_key(e), [e.get(k) for k in keep]], sort_keys=True) for e in reconcile.links(g)),
            sorted(json.dumps([h.get("id"), sorted(h.get("nodes", [])), h.get("relation")]) for h in reconcile.hyperedges(g)))


def label(run, purpose):
    """Names the communities the model has not named yet, within the label caps (none when even
    one call would not fit: graphify still rewrites the report, with fallback names). A name the
    model did not give is not kept as one, so a later run asks again; a labeling run that changed
    a relationship is undone. Returns a line for the summary."""
    asked = unnamed_communities()
    calls = gm.label_calls(len(asked), OUT / LEDGER, run)
    _, budget = gm.graphify_caps(LABEL)
    before = {n: (OUT / n).read_bytes() for n in ("graph.json", "GRAPH_REPORT.md", LABELS) if (OUT / n).is_file()}
    rels = relationships()
    code = graphify("label", ".", "--missing-only", "--backend", "claude-cli",
                    meter=gm.meter_env(LABEL, OUT / LEDGER, run, purpose, calls, budget, gm.monthly_budget()))
    undone = relationships() != rels
    if undone:
        for n, data in before.items():
            (OUT / n).write_bytes(data)
    left = unnamed_communities()
    line = (f"Community names: {len(asked)} without a name from the model, {calls} call(s) allowed, "
            f"{len(left)} still without one (asked again on a later run)")
    if code != 0:
        line += f"; graphify label exited {code}"
    if undone:
        line += "; labeling changed relationships and was undone"
    return line


def pull():
    tip = fetch()
    if tip is None:
        sys.exit(f"no {BRANCH} branch on {remote()} yet: seed it first (see the docstring)")
    names = set(git("ls-tree", "--name-only", tip).decode().split())
    OUT.mkdir(exist_ok=True)
    for name in PORTABLE:
        if name in names:
            (OUT / name).write_bytes(git("show", f"{tip}:{name}"))
        elif name in FLAGS:
            (OUT / name).unlink(missing_ok=True)
    nodes, edges = counts()
    print(f"graphify-out/ now holds {BRANCH} @ {tip[:7]}: {nodes} nodes, {edges} edges")
    if (OUT / "needs_update").exists():
        print("Some docs are not re-extracted yet (STALE_DOCS.txt): run /graphify --update for them.")
    if (OUT / "graph.html").exists():
        print("graph.html is from the older graph: `graphify export html` redraws it.")


def update(model=None):
    if not (OUT / "graph.json").exists():
        sys.exit("no graph to update: restore it with `pull` first")
    before = counts()
    changed = pending_docs()
    start = {n: (OUT / n).read_bytes() for n in PORTABLE if (OUT / n).is_file()}

    # The cross-file relationships of the changed and deleted docs, with their evidence,
    # before graphify drops them.
    graph = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    store = reconcile.load_store(OUT)
    baseline = reconcile.git_reader(graph.get("built_at_commit"))
    plan = reconcile.snapshot(graph, changed, store, baseline, current=reconcile.file_reader())
    deleted = [d for d in changed if not Path(d).exists()]

    # Code, and the nodes of deleted files, by AST; no LLM.
    if graphify("update", ".") != 0:
        sys.exit("graphify update failed")
    docs = pending_docs()
    extracted = []
    notes = []
    run = getattr(model, "run", None) or f"{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}-{uuid.uuid4().hex[:8]}"
    purpose = getattr(model, "purpose", None) or f"graphify-sync {os.environ.get('GITHUB_SHA', 'local')[:7]}"
    limit = int(os.environ.get("GRAPHIFY_MAX_DOCS_PER_RUN") or 0)
    over = bool(limit) and len(docs) > limit
    meter = extract_meter(docs, run, purpose) if docs and not over else None
    if over:
        # graphify extracts every pending doc in one go: past the limit, none this run (the
        # model is not called); they stay pending and are listed. /graphify --update does them.
        print(f"::warning::{len(docs)} docs to re-extract, more than GRAPHIFY_MAX_DOCS_PER_RUN={limit}: "
              "none is extracted this run")
    elif isinstance(meter, str):
        # Over the extraction caps (or no estimate): no call; the docs stay pending.
        print(f"::warning::{len(docs)} doc(s) not extracted this run: {meter}")
        notes.append(f"Extraction not started: {meter}; all left pending")
    elif docs:
        print("Docs to re-extract with Claude:", *docs, sep="\n  ")
        saved = {n: (OUT / n).read_bytes() for n in PORTABLE if (OUT / n).is_file() and n != LEDGER}
        drop_semantic(docs)
        code = graphify("extract", ".", "--backend", "claude-cli", meter=meter)
        # A doc is extracted when graphify stamped it, not because graphify exited 0: an answer it
        # did not accept (truncated, hollow, a refused call) leaves the doc pending, with its old
        # nodes already dropped. Then the whole attempt goes back, as for a failed one.
        partial = [d for d in docs if d in pending_docs()] if code == 0 else []
        if code == 0 and not partial:
            extracted = docs
            notes.append(label(run, purpose))
        else:
            # Back to the graph before the attempt: the old nodes stay, the docs stay pending
            # (a portable file the attempt created goes too).
            for n in PORTABLE:
                if n != LEDGER and n not in saved:
                    (OUT / n).unlink(missing_ok=True)
            for n, data in saved.items():
                (OUT / n).write_bytes(data)
            if partial:
                print(f"::warning::graphify extract left {len(partial)} of {len(docs)} doc(s) pending "
                      f"({', '.join(partial)}): the extraction was undone")
                notes.append(f"Extraction incomplete ({', '.join(partial)} not accepted): undone, all left pending")

    # Still pending after the attempt: not extracted (failed run, or an answer graphify did not
    # accept). Reconciliation status is reported apart from this.
    not_extracted = pending_docs() if docs else []
    try:
        result = reconcile.run(OUT, plan, store, extracted=extracted, deleted=deleted,
                               unsynced=[d for d in not_extracted if d not in extracted], model=model,
                               baseline=baseline, commit=os.environ.get("GITHUB_SHA", "")[:7])
        knowledge.build_public(".", OUT)
    except Exception as exc:
        # All or nothing: the code update and the extraction go back too, so the docs stay
        # pending and the next run starts from the same graph. The ledger of model calls stays:
        # the calls were made and count against the budgets.
        for n in PORTABLE:
            if n != LEDGER:
                (OUT / n).unlink(missing_ok=True)
        for n, data in start.items():
            if n != LEDGER:
                (OUT / n).write_bytes(data)
        sys.exit(f"relationship reconciliation failed; graphify-out/ is as it was before this run: {exc}")
    waiting = {d: why for d, why in sorted(result.reasons.items()) if d not in not_extracted}
    stale = sorted(set(not_extracted) | set(waiting))
    for name in FLAGS:
        (OUT / name).unlink(missing_ok=True)
    if stale:
        (OUT / "STALE_DOCS.txt").write_text("\n".join(stale) + "\n", encoding="utf-8")
        (OUT / "needs_update").write_text("1", encoding="utf-8")
    if not_extracted:
        print(f"::warning::{len(not_extracted)} doc(s) could not be re-extracted and are marked stale: "
              + ", ".join(not_extracted))
    if waiting:
        print(f"::warning::{len(waiting)} doc(s) have relationships or evidence still to verify and "
              "are marked stale: " + ", ".join(waiting))

    after = counts()
    lines = [f"Graph: {before[0]} -> {after[0]} nodes, {before[1]} -> {after[1]} edges",
             f"Docs changed or deleted: {len(changed)}" + (f" ({', '.join(changed)})" if changed else ""),
             f"Docs re-extracted with Claude: {len([d for d in extracted if d not in not_extracted])} of {len(docs)}",
             *result.lines()]
    if over:
        lines.append(f"Over the limit of {limit} docs a run: none extracted, all left pending")
    lines += notes
    spent = lambda s: max(s["cost_reported_usd"], s["cost_estimated_usd"])
    for kind in gm.GRAPHIFY_KINDS:
        s = gm.ledger_summary(OUT / LEDGER, run=run, kinds=(kind,))
        if s["calls_made"] or s["refused"]:
            max_calls, budget = gm.graphify_caps(kind)
            lines.append(f"{kind}: {s['calls_made']} call(s) of {max_calls}, ${spent(s):.4f} of ${budget:.2f} "
                         f"(CLI-reported ${s['cost_reported_usd']:.4f}, estimated ${s['cost_estimated_usd']:.4f}; "
                         f"{s['input_tokens'] + s['cache_creation_input_tokens'] + s['cache_read_input_tokens']} "
                         f"input / {s['output_tokens']} output tokens), {s['refused']} refused")
    if getattr(model, "run", None):
        r = gm.ledger_summary(model.ledger, run=model.run, kinds="reconcile")
        month = gm.ledger_summary(model.ledger, month=time.strftime("%Y-%m", time.gmtime()))
        lines.append(f"Model {model.model}: this run {r['calls_made']} call(s) of {model.max_calls}, "
                     f"${spent(r):.4f} of ${model.budget:.2f}; "
                     f"this month (every kind) ${spent(month):.4f}"
                     + (f" of ${model.monthly:.2f}" if model.monthly is not None else ""))
    lines += [f"Not re-extracted (retried next run): {f}" for f in not_extracted]
    lines += [f"Still to verify (retried next run): {d} ({', '.join(sorted(why))})"
              for d, why in waiting.items()]
    print(*lines, sep="\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("### graphify\n" + "".join(f"- {l}\n" for l in lines))
    return result


def seed():
    # The manifest hashes file bytes, so one written on a CRLF checkout reads every file
    # as changed on the CI's LF checkout. Stamp it again against this checkout (the same
    # commit the graph was built from, so the graph itself is unchanged).
    from graphify.cli import _stamped_manifest_files
    from graphify.detect import detect, save_manifest
    from graphify.paths import out_path
    from graphify.watch import _read_build_excludes, _read_build_gitignore

    if git("status", "--porcelain", "--", ".", ":!graphify-out").strip():
        sys.exit("the checkout has changes: seed from a clean clone of the commit the graph was built from")
    root = Path(".").resolve()
    corpus = detect(root, extra_excludes=_read_build_excludes(out_path()),
                    gitignore=_read_build_gitignore(out_path()))["files"]
    graph = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    stamped = _stamped_manifest_files(corpus, graph, root)
    save_manifest(stamped, root=str(root), scan_corpus={f for fl in corpus.values() for f in fl})
    print("manifest stamped against this checkout")
    publish()


def publish():
    # The manifest hashes file bytes: one stamped on a CRLF checkout makes the CI read every
    # file as changed and re-extract every doc with Claude.
    if subprocess.run(["git", "config", "--get", "core.autocrlf"], capture_output=True, text=True).stdout.strip() == "true":
        sys.exit("refusing to publish from a CRLF checkout (core.autocrlf=true): "
                 "use a clone made with `git clone -c core.autocrlf=false`")
    names = [n for n in PORTABLE if (OUT / n).is_file()]
    problems = knowledge.check_public([OUT / n for n in names], os.environ.get("GRAPHIFY_PRIVATE_DIR"), ".")
    if problems:
        sys.exit("refusing to publish private knowledge to a public branch:\n  " + "\n  ".join(problems))
    entries = [f"100644 blob {git('hash-object', '-w', '--no-filters', str(OUT / n)).decode().strip()}\t{n}"
               for n in names]
    tree = git("mktree", data=("\n".join(entries) + "\n").encode()).decode().strip()
    tip = fetch()
    if tip and git("rev-parse", f"{tip}^{{tree}}").decode().strip() == tree:
        print(f"{BRANCH} already holds this graph: nothing to publish")
        return
    source = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD").decode().strip()
    commit = git("commit-tree", tree, *(["-p", tip] if tip else []),
                 "-m", f"graphify: graph of {source[:7]}").decode().strip()
    git("push", "--quiet", remote(), f"{commit}:refs/heads/{BRANCH}")
    print(f"published {commit[:7]} to {BRANCH} ({', '.join(names)})")


if __name__ == "__main__":
    commands = {"pull": pull, "update": update, "seed": seed, "publish": publish}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(f"usage: python {sys.argv[0]} {{{'|'.join(commands)}}}")
    if sys.argv[1] == "update" and os.environ.get("GRAPHIFY_RECONCILE_MODEL") == "claude-cli":
        update(model=gm.from_env(OUT / LEDGER, f"graphify-sync {os.environ.get('GITHUB_SHA', 'local')[:7]}"))
    else:
        commands[sys.argv[1]]()
