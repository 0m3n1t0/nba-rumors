"""Regression tests for scripts/graphify_reconcile.py, driven through graphify_sync.update().

Run with the interpreter graphify is installed in (the tests use the graphify package):
  <graphify python> -m unittest tests.test_graphify_reconcile -v

The graph is the document part of the real one, limited to files whose text is that of the
published commit fe89f4a, with those texts (tests/fixtures/graphify_graph_subset.json, or GRAPHIFY_TEST_GRAPH), so no git
history and no graphify-out/ is needed (CI checkouts are shallow); the docs go into a
throwaway git repo per test. No model is called: the model is a stub, and graphify's `update`, `extract` and `label`
are replaced by FakeGraphify, which changes graph.json as they do (graphify's own
merge_raw_extraction for the owner-replace merge and the deletion prune).
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))   # also when run by name
import clean_env  # noqa: F401,E402  D90d: the tests see the code's defaults, here and on GitHub

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import graphify_reconcile as rc  # noqa: E402
import graphify_sync as sync  # noqa: E402

BASE = "fe89f4a"           # the published commit the fixture's texts are from
GRAPH_PATH = Path(os.environ.get("GRAPHIFY_TEST_GRAPH", ROOT / "tests" / "fixtures" / "graphify_graph_subset.json"))
VOICE, OPS = "voice.md", "docs/OPERATIONS.md"
FIVE = {
    ("voice_story_structure", "semantically_similar_to", "docs_operations_hook_rule"),
    ("voice_claim_limits", "conceptually_related_to", "docs_operations_fact_sheet"),
    ("voice_format", "conceptually_related_to", "docs_operations_media_sources"),
    ("voice_voice_profile", "conceptually_related_to", "docs_operations_stage3_scripts"),
    ("voice_claim_limits", "semantically_similar_to", "docs_operations_trusted_sources"),
}
SEO = "vendor/youtube-agent-skill/skills/yt-seo/SKILL.md"
SKILL = "vendor/youtube-agent-skill/skills/{}/SKILL.md"
README = "vendor/youtube-agent-skill/README.md"


def load_graph():
    try:
        import graphify  # noqa: F401
    except ImportError:
        raise unittest.SkipTest("graphify is not installed (run with the interpreter it is installed in)")
    if not GRAPH_PATH.is_file():
        raise unittest.SkipTest(f"no graph at {GRAPH_PATH}")
    g = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    if not str(g.get("built_at_commit", "")).startswith(BASE):
        raise unittest.SkipTest(f"{GRAPH_PATH} is not the graph of {BASE}")
    return g


def base_text(graph, path):
    """A file as it was at BASE: from the fixture, else from git."""
    if "texts" in graph:
        text = graph["texts"].get(path)
        return rc.split_lines(text) if text is not None else None
    return rc.git_reader(BASE, ROOT)(path)


class StubModel(rc.Model):
    """verify: True / False / None (unavailable) / callable; discover: {node id: proposals};
    mapping: {old id: [{"node", "quote"}]}, a callable, or "unavailable"; anchors: {node id:
    quote} over a careful model's quotes, a callable(request) -> answer, or "unavailable".

    The careful model quotes, for a node, the first line of its true place (FakeGraphify.truth)
    that has enough words to be a quote, and for an edge the quote of its source node."""

    def __init__(self, verify=None, discover=None, mapping=None, anchors=None):
        self.answer, self.proposals, self.calls = verify, discover or {}, []
        self.mapping = {} if mapping is None else mapping
        self.anchors = {} if anchors is None else anchors
        self.truth = {}

    def verify(self, request):
        """A True/False answer comes with the first quotable line of the new texts it was shown."""
        self.calls.append(("verify", request))
        answer = self.answer(request) if callable(self.answer) else self.answer
        if answer is None:
            raise rc.ModelUnavailable("stub")
        if isinstance(answer, bool):
            sides = request["members"] if request["kind"] == "hyperedge" else \
                [request["source"], request["target"], request["evidence"]]
            lines = [l for s in sides for l in (s.get("new_text") or "").split("\n")]
            return {"holds": answer, "quote": next((l for l in lines if rc.quote_ok(l)), None)}
        return answer

    def discover(self, request):
        self.calls.append(("discover", request))
        return self.proposals.get(request["node"]["id"], [])

    def careful_quote(self, lines, node_id):
        for a, b in self.truth.get(node_id, [])[:1]:
            for line in lines[a - 1:b]:
                if rc.quote_ok(line):
                    return line
        return None

    def anchor(self, request):
        self.calls.append(("anchor", request))
        if self.anchors == "unavailable":
            raise rc.ModelUnavailable("stub")
        if callable(self.anchors):
            return self.anchors(request)
        lines = request["text"].split("\n")
        quote = lambda i: self.anchors.get(i, self.careful_quote(lines, i))
        return {"nodes": {n["id"]: quote(n["id"]) for n in request["nodes"] if quote(n["id"])},
                "edges": [{**e, "quote": quote(e["source"])} for e in request["edges"] if quote(e["source"])]}

    def map(self, request):
        self.calls.append(("map", request))
        if self.mapping == "unavailable":
            raise rc.ModelUnavailable("stub")
        if callable(self.mapping):
            return self.mapping(request)
        return self.mapping.get(request["old"]["id"], [])

    def count(self, kind):
        return sum(1 for k, _ in self.calls if k == kind)


class FakeGraphify:
    """`graphify update/extract/label` on graph.json, without a model.

    update   prunes the deleted docs (graphify's merge_raw_extraction with prune_sources),
             then drops what would dangle, as graphify's build does
    extract  re-extracts each pending doc as a model would: each old node is found again by
             the first line of its text and keeps its length; nodes whose first line is gone
             disappear; `renames` give nodes new ids (and labels); `drop` leaves nodes out;
             `extra` adds nodes (their true place in "_truth"). The doc's own edges and
             hyperedges follow its nodes. Merged by merge_raw_extraction.
             cli=True: as graphify's claude-cli backend, no doc node or edge gets a
             source_location; where each node really is goes to `truth` (for StubModel).
             replay={"nodes", "edges", "hyperedges"}: that extraction instead (a real one).
             partial=(docs): graphify exits 0 but did not accept these (a truncated or refused
             call): they get no nodes and stay pending.
    label    with communities=True, extract puts every node in its file's community and label
             names them as `graphify label --missing-only` does: a community without a saved
             name or with "Community N" gets a model name, or graphify's fallback (the hub's
             name) for those in label_fail; label_breaks (a bug the sync must undo): True or
             "link" drops a link, "node" adds a node, "origin" changes a link's _origin.
    Every call is kept in `calls` with the meter environment it was given.
    """

    def __init__(self, ws, changed, renames=None, extra=None, fail_extract=False, truncated=(),
                 cli=False, drop=(), replay=None, partial=(), communities=False, label_fail=(),
                 label_breaks=False):
        self.ws, self.changed = ws, sorted(changed)
        self.renames, self.extra, self.drop = renames or {}, extra or [], set(drop)
        self.fail_extract, self.truncated = fail_extract, sorted(truncated)
        self.cli, self.replay, self.partial = cli, replay, sorted(partial)
        self.communities, self.label_fail, self.label_breaks = communities, set(label_fail), label_breaks
        self.truth = getattr(ws, "truth", {})          # kept by the workspace across runs
        self.updated = self.extracted = False
        self.before = None
        self.calls, self.asked = [], None

    def pending(self):
        """As graphify reads the manifest: a doc extracted this run is stamped in manifest.json
        (by this instance), so a rollback of the manifest makes it pending again."""
        if not self.updated:
            return list(self.changed)
        live = [d for d in self.changed if d not in self.ws.deleted]
        if not self.extracted:
            return live
        path = self.ws.out("manifest.json")
        stamped = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return sorted({d for d in live if stamped.get(d) != id(self)} | set(self.truncated) | set(self.partial))

    def __call__(self, *args, meter=None):
        self.calls.append((args[0], meter))
        if args[0] == "update":
            self.before = self.ws.graph()
            self.prune()
            self.updated = True
            return 0
        if args[0] == "extract":
            if self.fail_extract:
                return 1
            self.extract([d for d in self.changed if d not in self.ws.deleted and d not in self.partial])
            self.extracted = True
            return 0
        if args[0] == "label":
            self.label()
        return 0

    def label(self):
        from graphify.build import build_from_json
        from graphify.cluster import label_communities_by_hub
        g = self.ws.graph()
        communities = {}
        for n in g["nodes"]:
            if n.get("community") is not None:
                communities.setdefault(n["community"], []).append(n["id"])
        hub = label_communities_by_hub(build_from_json(g, directed=bool(g.get("directed"))), communities)
        path = self.ws.out(sync.LABELS)
        saved = {int(k): v for k, v in json.loads(path.read_text(encoding="utf-8")).items()} if path.is_file() else {}
        self.asked = sorted(c for c in communities if saved.get(c) in (None, f"Community {c}"))
        names = {c: saved.get(c, hub[c]) for c in communities}
        names.update({c: hub[c] if c in self.label_fail else f"Model name {c}" for c in self.asked})
        path.write_text(json.dumps({str(c): v for c, v in names.items()}), encoding="utf-8")
        if self.label_breaks:
            if self.label_breaks == "node":
                g["nodes"].append({"id": "label_added_node", "label": "Added", "source_file": VOICE, "community": 0})
            elif self.label_breaks == "origin":
                g["links"][0]["_origin"] = "ast" if g["links"][0].get("_origin") != "ast" else "semantic"
            else:
                g["links"] = g["links"][1:]
            self.ws.out("graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")

    def write(self, merged):
        g = self.ws.graph()
        nodes = {}
        for n in merged["nodes"]:
            nodes[n["id"]] = n
        ids = set(nodes)
        g["nodes"] = list(nodes.values())
        g["links"] = [e for e in merged["edges"] if e["source"] in ids and e["target"] in ids]
        hs = []
        for h in merged.get("hyperedges", []):
            members = [m for m in h.get("nodes", []) if m in ids]
            if len(members) >= 2:
                hs.append({**h, "nodes": members})
        rc.set_hyperedges(g, hs)
        self.ws.out("graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")

    def prune(self):
        from graphify.build import merge_raw_extraction
        gone = sorted(d for d in self.changed if d in self.ws.deleted)
        if not gone:
            return
        merged = merge_raw_extraction({"nodes": [], "edges": []}, self.ws.out("graph.json"),
                                      prune_sources=gone or None, root=self.ws.dir)
        self.write(merged)

    def extract(self, docs):
        from graphify.build import merge_raw_extraction
        new = {"nodes": [], "edges": [], "hyperedges": []}
        for d in docs:
            if self.replay is not None:
                new["nodes"] += [dict(n) for n in self.replay["nodes"] if n["source_file"] == d]
                new["edges"] += [dict(e) for e in self.replay["edges"] if e["source_file"] == d]
                new["hyperedges"] += [dict(h) for h in self.replay["hyperedges"] if h["source_file"] == d]
                continue
            old_lines, lines = self.ws.extracted_text[d], self.ws.lines(d)
            ids = {}
            for n in self.before["nodes"]:
                if n.get("source_file") != d or rc.is_ast(n) or n["id"] in self.drop:
                    continue
                segments = []
                for lo, hi in rc.spans(n.get("source_location")):
                    text = [l for l in old_lines[lo - 1:hi] if l.strip()]
                    where = [i for i, l in enumerate(lines) if text and l == text[0]]
                    if not where and text and len(text[0]) >= 20:     # an edited first line
                        where = [i for i, l in enumerate(lines) if l.startswith(text[0][:20])]
                    if where:
                        a = min(where, key=lambda i: abs(i + 1 - lo)) + 1
                        segments.append((a, min(len(lines), a + hi - lo)))
                if not segments:
                    continue
                r = self.renames.get(n["id"], n["id"])
                new_id, label = r if isinstance(r, tuple) else (r, None)
                m = {**n, "id": new_id, "source_location": rc.location(segments)}
                if label:
                    m["label"], m["norm_label"] = label, label.lower()
                ids[n["id"]] = new_id
                new["nodes"].append(m)
            for e in rc.links(self.before):
                if e.get("source_file") == d and e["source"] in ids and e["target"] in ids:
                    new["edges"].append({**e, "source": ids[e["source"]], "target": ids[e["target"]]})
            for h in rc.hyperedges(self.before):
                members = [ids[m] for m in h.get("nodes", []) if m in ids]
                if h.get("source_file") == d and len(members) == len(h.get("nodes", [])):
                    new["hyperedges"].append({**h, "nodes": members})
            for n in self.extra:
                if n["source_file"] == d:
                    n = dict(n)
                    truth = n.pop("_truth", None)
                    n.setdefault("source_location", rc.location(truth) if truth else None)
                    new["nodes"].append(n)
            if self.cli:
                for n in new["nodes"]:
                    if n["source_file"] == d:
                        self.truth[n["id"]] = rc.spans(n.get("source_location"))
                        n["source_location"] = None
                for e in new["edges"]:
                    if e["source_file"] == d:
                        e["source_location"] = None
        merged = merge_raw_extraction(new, self.ws.out("graph.json"), root=self.ws.dir)
        self.write(merged)
        for d in docs:
            self.ws.extracted_text[d] = self.ws.lines(d)
        path = self.ws.out("manifest.json")
        stamped = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        path.write_text(json.dumps({**stamped, **{d: id(self) for d in docs}}), encoding="utf-8")
        if self.communities:
            g = self.ws.graph()
            files = sorted({n.get("source_file") or "" for n in g["nodes"]})
            for n in g["nodes"]:
                n["community"] = files.index(n.get("source_file") or "")
            self.ws.out("graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")


class Workspace:
    """A throwaway repo holding the docs at BASE, committed, and the graph built from them."""

    template = None

    @classmethod
    def build_template(cls, graph):
        cls.template = Path(tempfile.mkdtemp(prefix="reconcile-template-"))
        files = {n.get("source_file") for n in graph["nodes"] if not rc.is_ast(n)} | {"README.md"}
        for f in sorted(x for x in files if x):
            lines = base_text(graph, f)
            if lines is not None:
                p = cls.template / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes("\n".join(lines).encode("utf-8"))
        git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.autocrlf=false"]
        subprocess.run(["git", "init", "-q"], cwd=cls.template, check=True)
        subprocess.run([*git, "add", "-A"], cwd=cls.template, check=True)
        subprocess.run([*git, "commit", "-qm", "base"], cwd=cls.template, check=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cls.template, check=True,
                              capture_output=True, text=True).stdout.strip()
        (cls.template / "graphify-out").mkdir()
        plain = {k: v for k, v in graph.items() if k not in ("texts", "about")}
        (cls.template / "graphify-out" / "graph.json").write_text(
            json.dumps({**plain, "built_at_commit": head}, ensure_ascii=False), encoding="utf-8")

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="reconcile-"))
        shutil.copytree(self.template, self.dir, dirs_exist_ok=True)
        self.deleted, self.dirty = set(), set()
        self.extracted_text, self.truth = {}, {}

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def out(self, name):
        return self.dir / "graphify-out" / name

    def graph(self):
        return json.loads(self.out("graph.json").read_text(encoding="utf-8"))

    def lines(self, path):
        return rc.split_lines((self.dir / path).read_text(encoding="utf-8"))

    def remember(self, path):
        self.extracted_text.setdefault(path, self.lines(path))

    def edit(self, path, change):
        self.remember(path)
        p = self.dir / path
        p.write_bytes(change(p.read_text(encoding="utf-8")).encode("utf-8"))
        self.dirty.add(path)

    def delete(self, path):
        self.remember(path)
        (self.dir / path).unlink()
        self.deleted.add(path)
        self.dirty.add(path)

    def portable(self):
        return {n: self.out(n).read_bytes() for n in sync.PORTABLE if self.out(n).is_file()}

    def update(self, model=None, changed=None, **fake_args):
        changed = sorted(self.dirty if changed is None else changed)
        for d in changed:
            if d not in self.deleted:
                self.remember(d)
        fake = FakeGraphify(self, changed, **fake_args)
        self.fake = fake
        model = model if model is not None else StubModel()
        if isinstance(model, StubModel):
            model.truth = fake.truth
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            with mock.patch.object(sync, "graphify", fake), mock.patch.object(sync, "pending_docs", fake.pending), \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                result = sync.update(model=model)
        finally:
            os.chdir(cwd)
        self.dirty.clear()
        self.log = log.getvalue()
        return result

    def stale(self):
        p = self.out("STALE_DOCS.txt")
        return set(p.read_text(encoding="utf-8").split()) if p.is_file() else set()


def between(g, a, b):
    """Edges with one endpoint in file a and the other in file b."""
    sf = {n["id"]: n.get("source_file") for n in g["nodes"]}
    return [e for e in rc.links(g) if {sf.get(e["source"]), sf.get(e["target"])} == {a, b}]


def triples(edges):
    return {(e["source"], e["relation"], e["target"]) for e in edges}


def replace_line(n, change):
    def edit(text):
        lines = text.split("\n")
        lines[n - 1] = change(lines[n - 1])
        return "\n".join(lines)
    return edit


def insert_after(n, new_lines):
    def edit(text):
        lines = text.split("\n")
        return "\n".join(lines[:n] + new_lines + lines[n:])
    return edit


def delete_lines(a, b):
    def edit(text):
        lines = text.split("\n")
        return "\n".join(lines[:a - 1] + lines[b:])
    return edit


VOICE_RENAMES = {"voice_claim_limits": "voice_claims_policy", "voice_story_structure": "voice_story_arc",
                 "voice_format": "voice_format_rules", "voice_voice_profile": "voice_profile"}
OPS_RENAMES = {"docs_operations_hook_rule": "docs_operations_hook_length_rule",
               "docs_operations_media_sources": "docs_operations_image_sources",
               "docs_operations_trusted_sources": "docs_operations_source_trust"}


def renamed(triple_set, *maps):
    m = {k: v for d in maps for k, v in d.items()}
    return {(m.get(s, s), r, m.get(t, t)) for s, r, t in triple_set}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = load_graph()
        if Workspace.template is None:
            Workspace.build_template(cls.original)
        cls.orig_edges = {(e["source"], e["relation"], e["target"]): e for e in rc.links(cls.original)}

    def setUp(self):
        self.ws = Workspace()
        self.addCleanup(self.ws.cleanup)

    def assertFiveKeepProvenance(self, g, maps=()):
        edges = between(g, VOICE, OPS)
        self.assertEqual(triples(edges), renamed(FIVE, *maps))
        back = {v: k for d in maps for k, v in d.items()}
        for e in edges:
            orig = self.orig_edges[(back.get(e["source"], e["source"]), e["relation"], back.get(e["target"], e["target"]))]
            for k in ("relation", "confidence", "confidence_score", "_origin", "source_file", "weight"):
                self.assertEqual(e.get(k), orig.get(k), k)
        return edges


class TestLocate(unittest.TestCase):
    lines = ["# T", "", "alpha beta gamma", "delta epsilon", "", "zeta eta theta", "alpha beta gamma", "iota"]

    def anchor(self, *segments):
        return rc.make_anchor("f", self.lines, list(segments))

    def test_intact_after_a_move(self):
        a = self.anchor((6, 6))
        self.assertEqual(rc.locate(a, ["new", "new"] + self.lines), ("intact", [(8, 8)]))

    def test_duplicate_text_resolved_by_context(self):
        a = self.anchor((7, 7))           # the second "alpha beta gamma", after "zeta eta theta"
        self.assertEqual(rc.locate(a, self.lines), ("intact", [(7, 7)]))
        self.assertEqual(rc.locate(self.anchor((3, 3)), self.lines), ("intact", [(3, 3)]))

    def test_multi_range_locations(self):
        self.assertEqual(rc.spans("L33-L34, L42, L46-L48"), [(33, 34), (42, 42), (46, 48)])
        self.assertEqual(rc.location([(33, 34), (42, 42)]), "L33-L34, L42")
        a = self.anchor((3, 4), (6, 6))
        self.assertEqual(rc.locate(a, ["x"] + self.lines), ("intact", [(4, 5), (7, 7)]))
        partly = ["# T", "", "alpha beta gamma", "delta epsilon", "", "something else entirely now"]
        self.assertEqual(rc.locate(a, partly), ("changed", [(3, 4)]))

    def test_whitespace_and_line_breaks_only(self):
        a = self.anchor((3, 4))
        self.assertEqual(rc.locate(a, ["# T", "", "alpha  beta", "  gamma delta", "epsilon", ""])[0], "reflowed")

    def test_markup_is_not_formatting_only(self):
        a = self.anchor((3, 4))
        self.assertEqual(rc.locate(a, ["# T", "", "alpha **beta** gamma", "delta epsilon"])[0], "changed")

    def test_weak_anchor_needs_its_context(self):
        skill = ["---", "name: yt-seo", "description: >-", "  Titles.", "---"]
        a = rc.make_anchor("f", skill, [(1, 1)])
        self.assertEqual(rc.locate(a, skill + [""]), ("intact", [(1, 1)]))
        self.assertEqual(rc.locate(a, ["---", "name: yt-thumbs", "description: >-"])[0], "changed")
        self.assertEqual(rc.locate(a, ["no front matter at all"]), ("removed", []))

    def test_gone(self):
        self.assertEqual(rc.locate(self.anchor((6, 6)), ["# T", "completely different words here"]), ("removed", []))
        self.assertEqual(rc.locate(self.anchor((6, 6)), None), ("removed", []))


class TestTheFive(Base):
    def test_original_five_are_in_the_graph(self):
        edges = between(self.original, VOICE, OPS)
        self.assertEqual(triples(edges), FIVE)
        for e in edges:
            self.assertEqual((e["source_file"], e["_origin"], e["confidence"]), (VOICE, "semantic", "INFERRED"))

    def test_current_sync_loses_them(self):
        """The bug: drop_semantic + a single-doc extraction, with no reconciliation."""
        self.ws.edit(VOICE, replace_line(13, lambda l: l.replace("25-year-old", "26-year-old")))
        self.ws.remember(VOICE)
        fake = FakeGraphify(self.ws, [VOICE])
        fake.before = self.ws.graph()
        cwd = os.getcwd()
        os.chdir(self.ws.dir)
        try:
            sync.drop_semantic([VOICE])
            fake.extract([VOICE])
        finally:
            os.chdir(cwd)
        self.assertEqual(between(self.ws.graph(), VOICE, OPS), [])

    def test_survive_voice_reextraction_with_new_ids(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l.replace("25-year-old", "26-year-old")))
        self.ws.edit(VOICE, insert_after(3, ["", "Read this before every script."]))
        model = StubModel()
        res = self.ws.update(model, renames=VOICE_RENAMES)
        g = self.ws.graph()
        edges = self.assertFiveKeepProvenance(g, [VOICE_RENAMES])
        for e in edges:
            self.assertEqual(e["_reconcile"]["status"], "confirmed")
            self.assertEqual(e["_reconcile"]["basis"], "anchor")
            self.assertIn("source", e["_reconcile"]["was"])
        moved = {e["relation"] + e["target"]: e["source_location"] for e in edges}
        self.assertEqual(moved["semantically_similar_todocs_operations_hook_rule"], "L33")   # was L31
        self.assertEqual(model.count("verify"), 0)
        self.assertEqual(res.removed, [])
        self.assertEqual(self.ws.stale(), set())

    def test_survive_operations_reextraction(self):
        self.ws.edit(OPS, insert_after(3, ["", "<!-- reviewed -->"]))
        self.ws.edit(OPS, replace_line(9, lambda l: l + " (v2)"))     # the old line 7
        model = StubModel()
        self.ws.update(model, renames=OPS_RENAMES)
        edges = self.assertFiveKeepProvenance(self.ws.graph(), [OPS_RENAMES])
        self.assertTrue(all(e["_reconcile"]["status"] == "confirmed" for e in edges))
        self.assertEqual(model.count("verify"), 0)


class TestObsoleteAndNew(Base):
    def test_obsolete_relationship_removed(self):
        self.ws.edit(VOICE, delete_lines(119, 125))       # "What I will not claim"
        model = StubModel()
        res = self.ws.update(model)
        got = triples(between(self.ws.graph(), VOICE, OPS))
        gone = {t for t in FIVE if t[0] == "voice_claim_limits"}
        self.assertEqual(got, FIVE - gone)
        self.assertEqual(len(res.removed), 2)
        self.assertTrue(all("gone" in why for _, why in res.removed))
        self.assertEqual(model.count("verify"), 0)
        self.assertNotIn("voice_claim_limits", {n["id"] for n in self.ws.graph()["nodes"]})

    def test_new_relationship_discovered(self):
        self.ws.edit(VOICE, lambda t: t.rstrip("\n") + "\n\n## Pictures\n\n"
                     "- Every picture is openly licensed and picked to match the line; we never use YouTube frames.\n")
        n = len(self.ws.lines(VOICE))
        node = {"id": "voice_pictures", "label": "Pictures: openly licensed, never YouTube frames",
                "norm_label": "pictures: openly licensed, never youtube frames", "file_type": "concept",
                "source_file": VOICE, "source_location": f"L{n - 3}-L{n - 1}", "_origin": "semantic", "community": 0}
        proposals = {"voice_pictures": [
            {"target": "docs_operations_media_sources", "relation": "conceptually_related_to",
             "confidence_score": 0.8, "evidence": "we never use YouTube frames"},
            {"target": "docs_operations_media_sources", "relation": "semantically_similar_to",
             "confidence_score": 0.8, "evidence": "we always use YouTube frames"},
            {"target": "voice_format", "relation": "conceptually_related_to", "confidence_score": 0.9,
             "evidence": "Every picture is openly licensed"},
            {"target": "docs_operations_media_sources", "relation": "is_like", "confidence_score": 0.9,
             "evidence": "Every picture is openly licensed"},
        ]}
        model = StubModel(discover=proposals)
        res = self.ws.update(model, extra=[node])
        g = self.ws.graph()
        new = [e for e in rc.links(g) if e["source"] == "voice_pictures"]
        self.assertEqual(len(new), 1)
        e = new[0]
        self.assertEqual((e["target"], e["relation"], e["confidence"], e["_origin"]),
                         ("docs_operations_media_sources", "conceptually_related_to", "INFERRED", "semantic"))
        self.assertEqual(e["_reconcile"]["status"], "inferred")
        self.assertEqual(e["source_location"], f"L{n - 1}")
        self.assertEqual(sorted(why for _, why in res.rejected),
                         ["quote not in the text", "target was not offered", "unknown relation"])
        asked = [r["node"]["id"] for k, r in model.calls if k == "discover"]
        self.assertEqual(asked, ["voice_pictures"])              # only the changed section
        self.assertIn("docs_operations_media_sources",
                      [c["id"] for k, r in model.calls if k == "discover" for c in r["candidates"]])
        self.assertEqual(triples(between(g, VOICE, OPS)) - {("voice_pictures", "conceptually_related_to",
                                                             "docs_operations_media_sources")}, FIVE)

    def test_discovery_waits_without_a_model(self):
        self.ws.edit(VOICE, lambda t: t.rstrip("\n") + "\n\n## Pictures\n\n- We never use YouTube frames for pictures.\n")
        n = len(self.ws.lines(VOICE))
        node = {"id": "voice_pictures", "label": "Pictures: never YouTube frames", "file_type": "concept",
                "source_file": VOICE, "source_location": f"L{n - 3}-L{n - 1}", "_origin": "semantic"}
        self.ws.update(rc.Model(), extra=[node])
        self.assertEqual(self.ws.stale(), {VOICE})
        self.assertEqual(rc.load_store(self.ws.dir / "graphify-out")["docs"][VOICE]["discovery"], "pending")
        model = StubModel(discover={"voice_pictures": [{"target": "docs_operations_media_sources",
                                                        "relation": "conceptually_related_to", "confidence_score": 0.7,
                                                        "evidence": "We never use YouTube frames"}]})
        self.ws.update(model, changed=[])                      # the retry: no doc re-extracted
        self.assertEqual(self.ws.stale(), set())
        self.assertIn(("voice_pictures", "conceptually_related_to", "docs_operations_media_sources"),
                      triples(between(self.ws.graph(), VOICE, OPS)))


class TestFormatting(Base):
    def test_whitespace_reflow_keeps_them_without_a_model(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace(" not in the source material", "\n  not in the source material")))
        self.ws.edit(VOICE, replace_line(132, lambda l: l + "   "))
        model = StubModel()
        self.ws.update(model)
        edges = self.assertFiveKeepProvenance(self.ws.graph())
        basis = {e["relation"] + e["target"]: e["_reconcile"]["basis"] for e in edges}
        self.assertEqual(basis["conceptually_related_todocs_operations_fact_sheet"], "anchor-whitespace")
        self.assertTrue(all(e["_reconcile"]["status"] == "confirmed" for e in edges))
        self.assertEqual(model.count("verify"), 0)

    def test_markup_change_goes_to_the_model(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        model = StubModel(verify=True)
        self.ws.update(model)
        edges = self.assertFiveKeepProvenance(self.ws.graph())
        claim = [e for e in edges if e["source"] == "voice_claim_limits"]
        # the model's verdict alone never confirms: these two are inferred, not confirmed
        self.assertEqual({(e["_reconcile"]["status"], e["_reconcile"]["basis"]) for e in claim},
                         {("inferred", "model-verified")})
        self.assertEqual(model.count("verify"), 2)
        req = [r for k, r in model.calls if k == "verify"][0]
        self.assertIn("**No**", req["source"]["new_text"])
        self.assertNotIn("**No**", req["source"]["old_text"])

    def test_unverified_kept_flagged_then_model_verified_on_retry(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        self.ws.update(rc.Model())
        edges = self.assertFiveKeepProvenance(self.ws.graph())
        status = {e["relation"] + e["target"]: e["_reconcile"]["status"] for e in edges}
        self.assertEqual(sorted(status.values()), ["confirmed"] * 3 + ["unverified"] * 2)
        self.assertEqual(self.ws.stale(), {VOICE})
        self.assertTrue(self.ws.out("needs_update").is_file())
        model = StubModel(verify=True)
        self.ws.update(model, changed=[])
        edges = self.assertFiveKeepProvenance(self.ws.graph())
        status = {e["relation"] + e["target"]: e["_reconcile"]["status"] for e in edges}
        self.assertEqual(sorted(status.values()), ["confirmed"] * 3 + ["inferred"] * 2)
        self.assertEqual(model.count("verify"), 2)
        self.assertEqual(self.ws.stale(), set())
        self.assertFalse(self.ws.out("needs_update").exists())
        self.ws.update(StubModel(), changed=[VOICE])              # unchanged text keeps them inferred
        status = {e["relation"] + e["target"]: e["_reconcile"]["status"] for e in between(self.ws.graph(), VOICE, OPS)}
        self.assertEqual(sorted(status.values()), ["confirmed"] * 3 + ["inferred"] * 2)

    def test_a_verdict_needs_a_supporting_quote(self):
        """A verdict with a made-up quote, or none, counts as no answer: kept, unverified."""
        for answer, why in (({"holds": True, "quote": "a passage that is in neither text at all"}, "quote not in the new text"),
                            ({"holds": False}, "no supporting quote"), ({"quote": "No fact, number, quote"}, "no verdict")):
            with self.subTest(why=why):
                ws = Workspace()
                self.addCleanup(ws.cleanup)
                ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
                res = ws.update(StubModel(verify=answer))
                claim = [e for e in between(ws.graph(), VOICE, OPS) if e["source"] == "voice_claim_limits"]
                self.assertEqual([e["_reconcile"]["status"] for e in claim], ["unverified", "unverified"])
                self.assertIn(why, reasons(res))

    def test_model_rejection_removes(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        self.ws.update(StubModel(verify=False))
        self.assertEqual(triples(between(self.ws.graph(), VOICE, OPS)),
                         {t for t in FIVE if t[0] != "voice_claim_limits"})

    def test_model_crash_counts_as_unavailable(self):
        def boom(_):
            raise RuntimeError("backend exploded")
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        self.ws.update(StubModel(verify=boom))
        edges = self.assertFiveKeepProvenance(self.ws.graph())
        self.assertEqual(sorted(e["_reconcile"]["status"] for e in edges), ["confirmed"] * 3 + ["unverified"] * 2)


class TestScope(Base):
    def test_unrelated_doc_update_touches_nothing(self):
        before = self.ws.graph()
        self.ws.edit("README.md", lambda t: t + "\nOne more line.\n")
        model = StubModel()
        self.ws.update(model)
        after = self.ws.graph()
        self.assertEqual(between(after, VOICE, OPS), between(before, VOICE, OPS))
        keep = lambda g: sorted(json.dumps(e, sort_keys=True) for k, (kind, e) in rc.tracked(g).items())
        self.assertEqual(keep(after), keep(before))
        self.assertEqual(model.count("verify"), 0)

    def test_multi_document_update_remaps_both_ends(self):
        self.ws.edit(VOICE, insert_after(3, ["", "Read this before every script."]))
        self.ws.edit(VOICE, replace_line(15, lambda l: l.replace("25-year-old", "26-year-old")))
        self.ws.edit(OPS, insert_after(3, ["", "<!-- reviewed -->", ""]))
        model = StubModel()
        self.ws.update(model, renames={**VOICE_RENAMES, **OPS_RENAMES})
        edges = self.assertFiveKeepProvenance(self.ws.graph(), [VOICE_RENAMES, OPS_RENAMES])
        self.assertTrue(all(e["_reconcile"]["status"] == "confirmed" for e in edges))
        both = [e for e in edges if set(e["_reconcile"]["was"]) == {"source", "target"}]
        self.assertEqual(len(both), 3)          # hook_rule, media_sources, trusted_sources ends renamed too
        self.assertEqual(model.count("verify"), 0)

    def test_ambiguous_new_ids_are_not_guessed(self):
        """fact_sheet and stage3_scripts share line 11; renamed and relabelled, neither can be told apart."""
        self.ws.edit(OPS, insert_after(3, [""]))
        self.ws.update(StubModel(), renames={"docs_operations_fact_sheet": ("docs_operations_x", "X"),
                                            "docs_operations_stage3_scripts": ("docs_operations_y", "Y")})
        g = self.ws.graph()
        edges = {e["target"]: e for e in between(g, VOICE, OPS)}
        self.assertEqual(len(edges), 5)
        for old in ("docs_operations_fact_sheet", "docs_operations_stage3_scripts"):
            self.assertEqual(edges[old]["_reconcile"]["status"], "unverified")
            node = next(n for n in g["nodes"] if n["id"] == old)
            self.assertEqual(node["_reconcile"]["basis"], "restored-endpoint")
            self.assertEqual(node["source_location"], "L12")
        self.assertEqual(self.ws.stale(), {OPS})
        self.ws.update(StubModel(verify=True), changed=[])     # a retry does not launder the restored node
        edges = {e["target"]: e for e in between(self.ws.graph(), VOICE, OPS)}
        self.assertEqual(edges["docs_operations_fact_sheet"]["_reconcile"]["status"], "unverified")
        self.assertEqual(self.ws.stale(), {OPS})


class TestDeletionAndHyperedges(Base):
    def hyper(self, g, hid):
        return next((h for h in rc.hyperedges(g) if h["id"] == hid), None)

    def test_deleted_document(self):
        self.ws.delete(OPS)
        res = self.ws.update(StubModel())
        g = self.ws.graph()
        ids = {n["id"] for n in g["nodes"]}
        self.assertEqual(between(g, VOICE, OPS), [])
        self.assertFalse(any(n.get("source_file") == OPS for n in g["nodes"]))
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in rc.links(g)))
        five = {rc.edge_key({"source": s, "relation": r, "target": t}) for s, r, t in FIVE}
        self.assertLessEqual(five, {k for k, _ in res.removed})
        self.assertTrue({"voice_claim_limits", "voice_format"} <= ids)
        self.assertEqual(g["hyperedges"], g["graph"]["hyperedges"])

    def test_member_deleted_keeps_hyperedge_unverified(self):
        self.ws.delete(SEO)
        self.ws.update(StubModel())
        g = self.ws.graph()
        h = self.hyper(g, "vendor_youtube_agent_skill_ship_gate_skills")
        self.assertEqual(len(h["nodes"]), 11)
        self.assertEqual(h["_reconcile"]["status"], "unverified")
        self.assertEqual(len(h["_reconcile"]["lost"]), 1)
        self.assertIn(README, self.ws.stale())
        ids = {n["id"] for n in g["nodes"]}
        self.assertTrue(all(m in ids for h in rc.hyperedges(g) for m in h["nodes"]))

    def test_two_left_kept_one_left_removed(self):
        for s in ("yt-script", "yt-audit"):
            self.ws.delete(SKILL.format(s))
        self.ws.update(StubModel())
        h = self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_hook_scoring_users")
        self.assertEqual((len(h["nodes"]), h["_reconcile"]["status"]), (2, "unverified"))
        self.ws.delete(SKILL.format("yt-shorts"))
        self.ws.update(StubModel())
        self.assertIsNone(self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_hook_scoring_users"))

    def test_owner_deleted_removes_it(self):
        self.ws.delete(SKILL.format("yt-retention"))
        self.ws.update(StubModel())
        self.assertIsNone(self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_retention_diagnosis_model"))

    def test_member_changed_needs_validation(self):
        g = self.ws.graph()
        h = self.hyper(g, "vendor_youtube_agent_skill_ship_gate_skills")
        member = next(n for n in g["nodes"] if n["id"] in h["nodes"] and n["source_file"] == README)
        (a, _), = rc.spans(member["source_location"])
        self.ws.edit(README, replace_line(a, lambda l: l + " Also check the thumbnail text."))
        self.ws.update(rc.Model())
        h = self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_ship_gate_skills")
        self.assertEqual((len(h["nodes"]), h["_reconcile"]["status"]), (12, "unverified"))
        self.ws.update(StubModel(verify=True), changed=[])
        h = self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_ship_gate_skills")
        self.assertEqual((len(h["nodes"]), h["_reconcile"]["status"]), (12, "inferred"))   # the model's word only

    def test_rewritten_skill_is_not_confirmed_by_its_front_matter(self):
        """yt-seo's member is anchored on its line 1, '---': renaming the skill must not pass."""
        self.ws.edit(SEO, replace_line(2, lambda l: "name: yt-titles"))
        model = StubModel()
        self.ws.update(model)
        h = self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_ship_gate_skills")
        self.assertEqual(h["_reconcile"]["status"], "unverified")
        self.assertEqual(sum(1 for k, r in model.calls if k == "verify" and r["kind"] == "hyperedge"), 1)

    def test_member_doc_reextracted_unchanged_text_confirms(self):
        self.ws.edit(SEO, lambda t: t + "\n")
        model = StubModel()
        self.ws.update(model)
        h = self.hyper(self.ws.graph(), "vendor_youtube_agent_skill_ship_gate_skills")
        self.assertEqual((len(h["nodes"]), h["_reconcile"]["status"]), (12, "confirmed"))
        self.assertEqual(model.count("verify"), 0)


class TestFailureAndRepeat(Base):
    def assertUntouched(self, before):
        self.assertEqual(self.ws.portable(), before)
        self.assertEqual(list(self.ws.dir.joinpath("graphify-out").glob("*.tmp")), [])

    def test_check_failure_leaves_graph_as_it_was(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        before = self.ws.portable()
        with mock.patch.object(rc, "check", side_effect=rc.ReconcileError("injected")):
            with self.assertRaises(SystemExit) as ctx:
                self.ws.update(StubModel(), renames=VOICE_RENAMES)
        self.assertIn("as it was before this run", str(ctx.exception))
        self.assertUntouched(before)

    def test_write_failure_after_the_store_leaves_graph_as_it_was(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        before = self.ws.portable()
        real, calls = rc.write_atomic, []

        def flaky(path, text):
            calls.append(path.name)
            if path.name == "graph.json":
                raise OSError("disk full")
            return real(path, text)
        with mock.patch.object(rc, "write_atomic", flaky):
            with self.assertRaises(SystemExit):
                self.ws.update(StubModel(), renames=VOICE_RENAMES)
        self.assertEqual(calls, ["evidence.json", "graph.json"])
        self.assertUntouched(before)
        self.assertFalse(self.ws.out("evidence.json").exists())

    def test_a_broken_unrelated_relationship_is_caught(self):
        """A change the run had no business with (here: an unrelated edge lost) aborts it."""
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        before = self.ws.portable()
        real_run = rc.run

        def sabotage(out, plan, store, **kw):
            g = json.loads((Path(out) / "graph.json").read_text(encoding="utf-8"))
            victim = json.loads(next(v for k, v in plan["protected"].items() if k.startswith("edge:")))
            rc.set_links(g, [e for e in rc.links(g) if (e["source"], e["target"], e["relation"]) != tuple(victim[:3])])
            (Path(out) / "graph.json").write_text(json.dumps(g), encoding="utf-8")
            return real_run(out, plan, store, **kw)
        with mock.patch.object(rc, "run", sabotage):
            with self.assertRaises(SystemExit) as ctx:
                self.ws.update(StubModel())
        self.assertIn("changed or lost", str(ctx.exception))
        self.assertUntouched(before)

    def test_failed_extraction_keeps_old_relationships(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        model = StubModel(verify=True)
        self.ws.update(model, fail_extract=True)
        self.assertEqual(between(self.ws.graph(), VOICE, OPS), between(self.original, VOICE, OPS))
        self.assertEqual(self.ws.stale(), {VOICE})
        self.assertEqual(model.calls, [])

    def test_repeated_runs_add_nothing(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l.replace("25-year-old", "26-year-old")))
        self.ws.update(StubModel(), renames=VOICE_RENAMES)
        first = self.ws.graph()
        self.ws.update(StubModel(), changed=[VOICE])             # the same doc re-extracted again
        second = self.ws.graph()
        self.assertEqual(between(second, VOICE, OPS), between(first, VOICE, OPS))
        self.assertEqual(len(rc.links(second)), len(rc.links(first)))
        keys = [rc.edge_key(e) for e in rc.links(second) if not rc.is_ast(e)]
        self.assertEqual(len(keys), len(set(keys)))
        snap = self.ws.portable()
        res = self.ws.update(StubModel(), changed=[])             # nothing to do
        self.assertFalse(res.written)
        self.assertEqual(self.ws.portable(), snap)

    def test_inventory_and_queries(self):
        self.ws.edit(VOICE, insert_after(3, ["", "Read this before every script."]))
        self.ws.edit(OPS, insert_after(3, ["", "<!-- reviewed -->", ""]))
        self.ws.update(StubModel(), renames={**VOICE_RENAMES, **OPS_RENAMES})
        g = self.ws.graph()
        self.assertEqual(len(g["nodes"]), len(self.original["nodes"]))
        self.assertEqual(len(rc.links(g)), len(rc.links(self.original)))
        self.assertEqual(len(rc.hyperedges(g)), len(rc.hyperedges(self.original)))
        self.assertEqual(len(rc.tracked(g)), len(rc.tracked(self.original)))
        store = rc.load_store(self.ws.dir / "graphify-out")
        self.assertEqual(set(store["relationships"]), set(rc.tracked(g)))
        graph = str(self.ws.out("graph.json"))
        env = {**os.environ, "GRAPHIFY_NO_TIPS": "1"}

        def cli(*args):
            p = subprocess.run([sys.executable, "-m", "graphify", *args, "--graph", graph], cwd=self.ws.dir,
                               capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(p.returncode, 0, p.stderr)
            return p.stdout
        out = cli("explain", "voice_claims_policy")
        self.assertIn("Fact sheet", out)
        self.assertIn("Trusted sources", out)
        out = cli("path", "voice_claims_policy", "docs_operations_source_trust")
        self.assertIn("semantically_similar_to", out)
        out = cli("query", "what will the voice not claim about sources")
        self.assertIn("claim", out.lower())


class TestQuotes(unittest.TestCase):
    def test_georgian_quote_across_lines_and_spaces(self):
        lines = ["# სათაური", "5. **Stage 3:** სცენარები, ჰუკები და", "სათაურები. სცენარისტამდე"]
        self.assertEqual(rc.find_quote("სცენარები, ჰუკები და   \n სათაურები.", lines), [(2, 3)])
        self.assertTrue(rc.quote_ok("სცენარები ჰუკები და"))

    def test_unicode_forms_are_one(self):
        composed, decomposed = "Le café est ouvert ce matin", "caf" + "é" + " est ouvert"
        self.assertEqual(rc.find_quote(decomposed, [composed]), [(1, 1)])

    def test_repeated_quote_and_scope(self):
        lines = ["same three words", "other text here", "same three words"]
        self.assertEqual(rc.find_quote("same three words", lines), [(1, 1), (3, 3)])
        self.assertEqual(rc.find_quote("same three words", lines, within=[(2, 3)]), [(3, 3)])
        self.assertFalse(rc.quote_ok("say so"))
        self.assertEqual(rc.find_quote("same three", ["Same Three words"]), [])     # case is not normalised


VOICE_SHIFT = [("insert", 3, ["", "Read this before every script."]),
               ("line", 15, lambda l: l.replace("25-year-old", "26-year-old"))]
VOICE_MAP = {   # old concept -> the renamed node, with a quote from the old concept's text
    "voice_claim_limits": [{"node": "voice_claims_policy", "quote": "Rumors are always framed as rumors and attributed"}],
    "voice_story_structure": [{"node": "voice_story_arc", "quote": "Every Short tells a STORY, not a list of facts:"}],
    "voice_format": [{"node": "voice_format_rules", "quote": "Faceless: real, openly licensed photos and footage"}],
    "voice_voice_profile": [{"node": "voice_profile", "quote": "The voice profile every script follows"}],
}


def restored(g):
    return [n["id"] for n in g["nodes"] if (n.get("_reconcile") or {}).get("basis") == "restored-endpoint"]


def reasons(res):
    return {why for _, why in res.rejected}


class TestCliMapping(Base):
    """The extraction gives doc nodes no source_location, as graphify's claude-cli backend does."""

    def shift_voice(self):
        for kind, n, what in VOICE_SHIFT:
            self.ws.edit(VOICE, insert_after(n, what) if kind == "insert" else replace_line(n, what))

    def old_quote(self, node_id):
        """The first quotable line of a node's text at BASE."""
        n = next(n for n in self.original["nodes"] if n["id"] == node_id)
        lines = base_text(self.original, n["source_file"])
        (a, b), *_ = rc.spans(n["source_location"])
        return next(l for l in lines[a - 1:b] if rc.quote_ok(l))

    def test_same_id_with_intact_evidence_needs_no_mapping(self):
        self.shift_voice()
        model = StubModel()
        res = self.ws.update(model, cli=True)
        g = self.ws.graph()
        edges = self.assertFiveKeepProvenance(g)
        self.assertTrue(all(e["_reconcile"]["status"] == "confirmed" and "mapped" not in e["_reconcile"] for e in edges))
        self.assertEqual((model.count("map"), model.count("anchor"), model.count("verify")), (0, 1, 0))
        voice = [n for n in g["nodes"] if n["source_file"] == VOICE]
        self.assertTrue(all(n.get("source_location") and n.get("_evidence") == "model-quote" for n in voice))
        self.assertEqual((restored(g), self.ws.stale(), res.unanchored), ([], set(), []))
        a = rc.load_store(self.ws.dir / "graphify-out")["evidence"]["node:voice_claim_limits"]
        self.assertEqual((a["file"], a["segments"][0]["text"]), (VOICE, "## What I will not claim"))
        self.assertEqual(a["segments"][0]["sha256"], hashlib.sha256(b"## What I will not claim").hexdigest())

    def test_same_id_is_not_trusted_when_the_evidence_changed(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        elsewhere = "- Long videos: 8-10 minutes, 3-5 connected stories, chapters, a recap at the end."
        self.ws.update(StubModel(anchors={"voice_claim_limits": elsewhere}), cli=True)
        g = self.ws.graph()
        claim = [e for e in between(g, VOICE, OPS) if e["source"].startswith("voice_claim_limits")]
        self.assertEqual({e["source"] for e in claim}, {"voice_claim_limits__restored"})
        self.assertEqual({e["_reconcile"]["status"] for e in claim}, {"unverified"})

    def test_same_id_is_not_trusted_when_its_evidence_is_elsewhere(self):
        self.ws.edit(VOICE, lambda t: t + "\n")
        elsewhere = "- Long videos: 8-10 minutes, 3-5 connected stories, chapters, a recap at the end."
        self.ws.update(StubModel(anchors={"voice_claim_limits": elsewhere}), cli=True)
        claim = [e for e in between(self.ws.graph(), VOICE, OPS) if e["source"].startswith("voice_claim_limits")]
        self.assertEqual({(e["source"], e["_reconcile"]["status"]) for e in claim},
                         {("voice_claim_limits__restored", "unverified")})

    def test_changed_ids_mapped_by_verified_quotes(self):
        self.shift_voice()
        model = StubModel(mapping=VOICE_MAP)
        res = self.ws.update(model, cli=True, renames=VOICE_RENAMES)
        edges = self.assertFiveKeepProvenance(self.ws.graph(), [VOICE_RENAMES])
        for e in edges:
            self.assertEqual((e["_reconcile"]["status"], e["_reconcile"]["mapped"]), ("confirmed", {"source": "model-quote"}))
            self.assertIn(e["_reconcile"]["was"]["source"], VOICE_RENAMES)
        self.assertEqual((model.count("map"), model.count("verify")), (4, 0))     # one per concept, not per edge
        self.assertEqual(sorted(res.mapped), sorted((o, n, "model-quote") for o, n in VOICE_RENAMES.items()))
        self.assertEqual(restored(self.ws.graph()), [])

    def test_split_concept_follows_the_edge_evidence_and_ambiguity_is_refused(self):
        self.shift_voice()                                        # "What I will not claim" is now L121-L126
        parts = [{"id": "voice_no_invented_facts", "label": "No invented facts", "file_type": "concept",
                  "source_file": VOICE, "_origin": "semantic", "_truth": [(123, 123)]},
                 {"id": "voice_rumor_attribution", "label": "Rumors are attributed", "file_type": "concept",
                  "source_file": VOICE, "_origin": "semantic", "_truth": [(124, 124)]}]
        mapping = {"voice_claim_limits": [
            {"node": "voice_no_invented_facts", "quote": "No fact, number, quote or source that is not in the source material"},
            {"node": "voice_rumor_attribution", "quote": "Rumors are always framed as rumors and attributed"}]}
        res = self.ws.update(StubModel(mapping=mapping), cli=True, drop={"voice_claim_limits"}, extra=parts)
        g = self.ws.graph()
        by_target = {e["target"]: e for e in between(g, VOICE, OPS)}
        fact = by_target["docs_operations_fact_sheet"]             # its evidence is the "No fact" line
        self.assertEqual((fact["source"], fact["_reconcile"]["status"]), ("voice_no_invented_facts", "confirmed"))
        trusted = by_target["docs_operations_trusted_sources"]     # its evidence is the whole section
        self.assertEqual((trusted["source"], trusted["_reconcile"]["status"]), ("voice_claim_limits", "unverified"))
        self.assertIn("voice_claim_limits", restored(g))
        self.assertTrue(any(r.startswith("ambiguous") for r in reasons(res)))

    def test_unsupported_fabricated_and_incomplete_answers_are_rejected(self):
        self.ws.edit(VOICE, delete_lines(124, 124))               # "- If two outlets disagree, say so."
        anchors = {"voice_story_arc": "This sentence is not in the document at all.",
                   "voice_format_rules": "Never swear"}        # short, and not the whole line ("- Never swear.")
        rumor = "Rumors are always framed as rumors and attributed"
        mapping = {
            "voice_claim_limits": [{"node": "voice_claims_policy", "quote": "No fact is ever invented here at all"},
                                   {"node": "voice_claims_policy"},
                                   {"node": "voice_banned_words", "quote": rumor},
                                   {"node": "docs_operations_fact_sheet", "quote": rumor},
                                   {"node": "voice_claims_policy", "quote": "If two outlets disagree, say so."},
                                   {"node": "voice_claims_policy", "quote": "say so"}],
            "voice_story_structure": [{"node": "voice_story_arc", "quote": "Every Short tells a STORY, not a list of facts:"}],
            "voice_voice_profile": [{"node": "voice_profile", "quote": "Like a real 25-year-old woman who is obsessed"}]}
        res = self.ws.update(StubModel(anchors=anchors, mapping=mapping), cli=True, renames=VOICE_RENAMES)
        g = self.ws.graph()
        # A node whose own anchor lies outside the concept's text is no longer offered (it could never
        # hold up), so naming it is "node was not offered": rejected as before, by the earlier check.
        self.assertEqual(reasons(res) >= {"quote not in the stored evidence", "incomplete", "node was not offered",
                                          "quote not in the current text", "quote too short", "quote not in the doc"},
                         True, reasons(res))
        self.assertIn(("map", "voice_claim_limits", {"node": "voice_banned_words", "quote": rumor}),
                      [r for r, why in res.rejected if why == "node was not offered"])
        edges = between(g, VOICE, OPS)
        self.assertEqual(len(edges), 5)
        self.assertEqual({e["_reconcile"]["status"] for e in edges}, {"unverified"})
        self.assertEqual(set(restored(g)), {"voice_claim_limits", "voice_story_structure", "voice_format", "voice_voice_profile"})
        self.assertEqual(res.reasons[VOICE], {"evidence not anchored", "unverified relationships"})
        self.assertTrue({"voice_story_arc", "voice_format_rules"} <= set(res.unanchored))

    def test_georgian_evidence(self):
        self.ws.edit(OPS, insert_after(3, ["", "<!-- reviewed -->"]))   # the Stage 3 line moves to L13
        words = self.ws.lines(OPS)[12].split()
        renames = {"docs_operations_fact_sheet": ("docs_operations_fact_sheet_d82", "Fact sheet D82"),
                   "docs_operations_stage3_scripts": ("docs_operations_stage3", "Stage 3")}
        mapping = {"docs_operations_fact_sheet": [{"node": "docs_operations_fact_sheet_d82", "quote": "  \n ".join(words[4:10])}],
                   "docs_operations_stage3_scripts": [{"node": "docs_operations_stage3", "quote": " ".join(words[2:7])}]}
        self.assertTrue(re.search("[ა-ჿ]", " ".join(words[4:10])))   # the quote is Georgian
        self.ws.update(StubModel(mapping=mapping), cli=True, renames=renames)
        g = self.ws.graph()
        targets = {e["target"]: e for e in between(g, VOICE, OPS)}
        for new in ("docs_operations_fact_sheet_d82", "docs_operations_stage3"):
            self.assertEqual((targets[new]["_reconcile"]["status"], targets[new]["_reconcile"]["mapped"]),
                             ("confirmed", {"target": "model-quote"}))
        raw = self.ws.out("evidence.json").read_text(encoding="utf-8")
        a = json.loads(raw)["evidence"]["node:docs_operations_fact_sheet_d82"]["segments"][0]
        self.assertEqual(a["text"], self.ws.lines(OPS)[12])
        self.assertEqual(a["sha256"], hashlib.sha256(a["text"].encode("utf-8")).hexdigest())
        self.assertIn(words[5], raw)                               # stored as text, not \u escapes
        self.assertEqual(restored(g), [])

    def test_restored_nodes_merged_once_mapped(self):
        self.shift_voice()
        self.ws.update(StubModel(mapping="unavailable"), cli=True, renames=VOICE_RENAMES)
        g = self.ws.graph()
        self.assertEqual(set(restored(g)), set(VOICE_RENAMES))
        self.assertEqual({e["_reconcile"]["status"] for e in between(g, VOICE, OPS)}, {"unverified"})
        res = self.ws.update(StubModel(mapping=VOICE_MAP), changed=[])           # the retry
        g = self.ws.graph()
        edges = self.assertFiveKeepProvenance(g, [VOICE_RENAMES])
        self.assertEqual({e["_reconcile"]["status"] for e in edges}, {"confirmed"})
        self.assertEqual((restored(g), sorted(res.merged)), ([], sorted(VOICE_RENAMES.items())))
        self.assertEqual(len(g["nodes"]), len(self.original["nodes"]))           # no duplicate concepts left
        self.assertEqual(rc.dangling(g), 0)
        self.assertFalse(any(k[5:] in VOICE_RENAMES for k in rc.load_store(self.ws.dir / "graphify-out")["evidence"]
                             if k.startswith("node:")))
        self.assertEqual(self.ws.stale(), set())

    def test_restored_hyperedge_member_merged_once_mapped(self):
        old, new = "vendor_youtube_agent_skill_readme_hookscore_tool", "vendor_youtube_agent_skill_readme_hook_scorer"
        hid = "vendor_youtube_agent_skill_hook_scoring_users"
        self.ws.edit(README, lambda t: t + "\n")
        # no model at all: the renamed node gets no anchor, so nothing can stand for the old member
        res = self.ws.update(StubModel(anchors="unavailable", mapping="unavailable"), cli=True, renames={old: new})
        h = next(h for h in rc.hyperedges(self.ws.graph()) if h["id"] == hid)
        self.assertEqual((old in h["nodes"], h["_reconcile"]["status"]), (True, "unverified"))
        self.assertIn("evidence not anchored", res.reasons[README])
        # the retry anchors the new node, maps the old member to it and merges the restored one
        res = self.ws.update(StubModel(mapping={old: [{"node": new, "quote": self.old_quote(old)}]}), changed=[])
        g = self.ws.graph()
        h = next(h for h in rc.hyperedges(g) if h["id"] == hid)
        self.assertEqual((old in h["nodes"], new in h["nodes"], len(h["nodes"]), h["_reconcile"]["status"]),
                         (False, True, 4, "confirmed"))
        self.assertIn((old, new), res.merged)
        self.assertNotIn(old, {n["id"] for n in g["nodes"]})
        self.assertEqual(rc.dangling(g), 0)

    def test_repeated_reconciliation_is_stable(self):
        self.shift_voice()
        self.ws.update(StubModel(mapping=VOICE_MAP), cli=True, renames=VOICE_RENAMES)
        first = between(self.ws.graph(), VOICE, OPS)
        model = StubModel(mapping=VOICE_MAP)
        self.ws.update(model, changed=[VOICE], cli=True)          # the same doc extracted again
        second = self.ws.graph()
        self.assertEqual(between(second, VOICE, OPS), first)
        self.assertEqual(model.count("map"), 0)                   # the renamed ids now map by id
        keys = [rc.edge_key(e) for e in rc.links(second) if not rc.is_ast(e)]
        self.assertEqual(len(keys), len(set(keys)))
        snap = self.ws.portable()
        self.assertFalse(self.ws.update(StubModel(), changed=[]).written)
        self.assertEqual(self.ws.portable(), snap)


class TestShortHeadingsAndInferred(Base):
    def test_a_short_whole_line_anchors_but_a_fragment_or_a_repeat_does_not(self):
        self.ws.edit(VOICE, lambda t: t + "\nRepeat me\nRepeat me\n")
        anchors = {"voice_format": "My format",                 # the heading "## My format", once: kept
                   "voice_banned_words": "Never swear.",        # the line "- Never swear.", once: kept
                   "voice_claim_limits": "No fact,",            # part of a longer line: refused
                   "voice_beef_shape": "Repeat me"}             # a whole line, but twice: refused
        res = self.ws.update(StubModel(anchors=anchors), cli=True)
        g = self.ws.graph()
        loc = {n["id"]: n.get("source_location") for n in g["nodes"] if n["source_file"] == VOICE}
        lines = self.ws.lines(VOICE)
        self.assertEqual(lines[rc.spans(loc["voice_format"])[0][0] - 1], "## My format")
        self.assertEqual(lines[rc.spans(loc["voice_banned_words"])[0][0] - 1], "- Never swear.")
        self.assertIsNone(loc["voice_claim_limits"])
        self.assertIsNone(loc["voice_beef_shape"])
        self.assertEqual(sorted(w[1] for w, _ in res.rejected if w[0] == "anchor"), ["voice_beef_shape", "voice_claim_limits"])
        a = rc.make_anchor(VOICE, lines, rc.spans(loc["voice_format"]))
        self.assertLess(len(re.findall(r"\w+", a["segments"][0]["text"])), rc.WEAK)   # weak: found again only with its context

    def make_inferred(self):
        self.ws.edit(VOICE, replace_line(121, lambda l: l.replace("- No fact", "- **No** fact")))
        self.ws.update(StubModel(verify=True))
        claim = [e for e in between(self.ws.graph(), VOICE, OPS) if e["source"] == "voice_claim_limits"]
        self.assertEqual({e["_reconcile"]["status"] for e in claim}, {"inferred"})

    def test_inferred_survives_a_rebuild_that_drops_the_marks(self):
        self.make_inferred()
        g = self.ws.graph()
        for e in rc.links(g):
            e.pop("_reconcile", None)                            # as a full /graphify rebuild leaves it
        self.ws.out("graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
        self.ws.update(StubModel(), changed=[])                  # nothing to re-extract: the marks come back
        status = {e["target"]: e.get("_reconcile", {}).get("status") for e in between(self.ws.graph(), VOICE, OPS)}
        self.assertEqual((status["docs_operations_fact_sheet"], status["docs_operations_trusted_sources"]), ("inferred", "inferred"))
        g = self.ws.graph()
        for e in rc.links(g):
            e.pop("_reconcile", None)
        self.ws.out("graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
        self.ws.update(StubModel(), changed=[VOICE])             # re-extracted: still inferred, never confirmed
        claim = [e for e in between(self.ws.graph(), VOICE, OPS) if e["source"] == "voice_claim_limits"]
        self.assertEqual({e["_reconcile"]["status"] for e in claim}, {"inferred"})

    def test_an_upgrade_from_inferred_to_confirmed_stops_the_run(self):
        self.make_inferred()
        before = self.ws.portable()
        with mock.patch.object(rc._Run, "held", staticmethod(lambda prior, states: ("confirmed", "anchor"))):
            with self.assertRaises(SystemExit) as ctx:
                self.ws.update(StubModel(), changed=[VOICE])
        self.assertIn("went from inferred to confirmed", str(ctx.exception))
        self.assertEqual(self.ws.portable(), before)


class TestSyncReport(Base):
    def test_extracted_but_waiting_for_evidence(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(anchors="unavailable"), cli=True)
        self.assertIn("Docs re-extracted with Claude: 1 of 1", self.ws.log)
        self.assertIn("Still to verify (retried next run): voice.md (evidence not anchored", self.ws.log)
        self.assertNotIn("could not be re-extracted", self.ws.log)
        self.assertEqual(self.ws.stale(), {VOICE})

    def test_too_many_docs_are_left_for_later(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.edit(OPS, lambda t: t + "\n")
        model = StubModel()
        with mock.patch.dict(os.environ, {"GRAPHIFY_MAX_DOCS_PER_RUN": "1"}):
            self.ws.update(model)
        self.assertIn("Over the limit of 1 docs a run: none extracted", self.ws.log)
        self.assertIn("Docs re-extracted with Claude: 0 of 2", self.ws.log)
        self.assertEqual(self.ws.stale(), {VOICE, OPS})
        self.assertEqual(model.calls, [])
        self.assertEqual(between(self.ws.graph(), VOICE, OPS), between(self.original, VOICE, OPS))

    def test_a_failed_run_keeps_the_ledger_of_calls_made(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        ledger = self.ws.out(sync.LEDGER)
        ledger.write_text('{"made": true, "run": "earlier"}\n', encoding="utf-8")

        def calls_then_fails(out, *a, **kw):
            with ledger.open("a", encoding="utf-8") as fh:
                fh.write('{"made": true, "run": "this one"}\n')
            raise rc.ReconcileError("injected")
        with mock.patch.object(rc, "run", calls_then_fails):
            with self.assertRaises(SystemExit):
                self.ws.update(StubModel())
        self.assertEqual(len(ledger.read_text(encoding="utf-8").splitlines()), 2)

    def test_not_extracted(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), fail_extract=True)
        self.assertIn("Docs re-extracted with Claude: 0 of 1", self.ws.log)
        self.assertIn("Not re-extracted (retried next run): voice.md", self.ws.log)
        self.assertIn("could not be re-extracted", self.ws.log)


class TestPartialExtraction(Base):
    """R1: graphify exits 0 but did not accept one of the docs (a truncated, hollow or refused
    call); its old nodes are already dropped. That is not an extraction."""

    def test_a_doc_graphify_did_not_accept_undoes_the_extraction(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.edit(OPS, lambda t: t + "\n")
        before = self.ws.portable()
        model = StubModel(verify=True)
        self.ws.update(model, partial=(OPS,))
        g = self.ws.graph()
        self.assertFiveKeepProvenance(g)
        self.assertEqual(between(g, VOICE, OPS), between(self.original, VOICE, OPS))
        self.assertEqual({n["id"] for n in g["nodes"]}, {n["id"] for n in self.original["nodes"]})
        self.assertEqual(self.ws.stale(), {VOICE, OPS})
        self.assertIn("Docs re-extracted with Claude: 0 of 2", self.ws.log)
        self.assertIn(f"Extraction incomplete ({OPS} not accepted): undone", self.ws.log)
        self.assertNotIn("label", [c for c, _ in self.ws.fake.calls])
        self.assertEqual(self.ws.out("manifest.json").is_file(), "manifest.json" in before)
        self.assertEqual(model.calls, [])

    def test_the_next_run_extracts_them(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), partial=(VOICE,))
        self.assertEqual(self.ws.stale(), {VOICE})
        self.ws.update(StubModel(), changed=[VOICE])
        self.assertEqual(self.ws.stale(), set())
        self.assertFiveKeepProvenance(self.ws.graph())


class TestGraphifyBudgets(Base):
    def ledger(self, *rows):
        self.ws.out(sync.LEDGER).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def test_extract_and_label_run_metered(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel())
        meters = dict(self.ws.fake.calls)
        self.assertIsNone(meters["update"])
        ext, lab = meters["extract"], meters["label"]
        self.assertEqual((ext["GRAPHIFY_METER_KIND"], ext["GRAPHIFY_METER_MAX_CALLS"], ext["GRAPHIFY_METER_BUDGET_USD"]),
                         ("graphify-extract", "4", "0.1"))
        self.assertEqual((ext["GRAPHIFY_MAX_RETRY_DEPTH"], ext["PYTHONHASHSEED"]), ("0", "0"))
        self.assertIn("--tools ''", ext["GRAPHIFY_CLAUDE_CLI_ARGS"])
        self.assertEqual(lab["GRAPHIFY_METER_KIND"], "graphify-label")
        self.assertEqual(ext["GRAPHIFY_METER_RUN"], lab["GRAPHIFY_METER_RUN"])

    def test_over_the_extraction_budget_nothing_starts(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        model = StubModel()
        with mock.patch.dict(os.environ, {"GRAPHIFY_EXTRACT_BUDGET_USD": "0.001"}):
            self.ws.update(model)
        self.assertEqual([c for c, _ in self.ws.fake.calls], ["update"])
        self.assertIn("Extraction not started: worst case $", self.ws.log)
        self.assertEqual(self.ws.stale(), {VOICE})
        self.assertFiveKeepProvenance(self.ws.graph())
        self.assertEqual(model.calls, [])

    def test_over_the_call_cap_nothing_starts(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.edit(OPS, lambda t: t + "\n")
        with mock.patch.dict(os.environ, {"GRAPHIFY_EXTRACT_MAX_CALLS": "0"}):
            self.ws.update(StubModel())
        self.assertIn("Extraction not started: 1 call(s) planned, cap 0", self.ws.log)   # graphify packs both into one
        self.assertEqual(self.ws.stale(), {VOICE, OPS})
        self.assertEqual([c for c, _ in self.ws.fake.calls], ["update"])

    def test_a_spent_month_stops_extraction_and_counts_every_kind(self):
        month = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
        self.ledger({"utc": month, "time": month, "run": "earlier", "kind": "verify", "made": True, "cost_reported_usd": 0.60},
                    {"utc": month, "time": month, "run": "earlier", "kind": "graphify-label", "made": True,
                     "cost_estimated_usd": 0.39})
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel())
        self.assertIn("over what is left of the $1.00 a month", self.ws.log)
        self.assertEqual(self.ws.stale(), {VOICE})
        self.assertEqual(len(self.ws.out(sync.LEDGER).read_text(encoding="utf-8").splitlines()), 2)

    def test_no_estimate_no_call(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        with mock.patch.object(sync.gm, "plan_extraction", side_effect=ValueError("no estimate for x.pdf")):
            self.ws.update(StubModel())
        self.assertIn("Extraction not started: no cost estimate (no estimate for x.pdf)", self.ws.log)
        self.assertEqual(self.ws.stale(), {VOICE})


class TestCommunityNames(Base):
    def names(self):
        return {int(k): v for k, v in json.loads(self.ws.out(sync.LABELS).read_text(encoding="utf-8")).items()}

    def test_fallback_names_are_not_kept_and_are_asked_again(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), communities=True, label_fail={0, 1})
        first, names = self.ws.fake.asked, self.names()
        self.assertTrue({0, 1} <= set(first))
        self.assertEqual((names[0], names[1]), ("Community 0", "Community 1"))
        named = [c for c in first if c not in (0, 1)]
        self.assertTrue(all(names[c] == f"Model name {c}" for c in named))
        self.assertIn("Community names: ", self.ws.log)
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " y"))
        self.ws.update(StubModel(), communities=True)
        self.assertEqual(self.ws.fake.asked, [0, 1])              # only the two without a model name
        self.assertEqual((self.names()[0], self.names()[1]), ("Model name 0", "Model name 1"))

    def test_a_fallback_name_saved_by_graphify_is_asked_again(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), communities=True)
        _, saved, hub = self.in_ws(sync.community_names)
        names = {**saved, 2: hub[2]}                                # graphify's reuse saved a hub name
        self.ws.out(sync.LABELS).write_text(json.dumps({str(c): v for c, v in names.items()}), encoding="utf-8")
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " y"))
        self.ws.update(StubModel(), communities=True)
        self.assertEqual(self.ws.fake.asked, [2])

    def test_failed_labeling_changes_no_relationship(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), communities=True, label_fail=set(range(100)))
        self.assertFiveKeepProvenance(self.ws.graph())
        self.assertTrue(all(v == f"Community {c}" for c, v in self.names().items()))

    def test_labeling_that_changes_a_relationship_is_undone(self):
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(), communities=True, label_breaks=True)
        self.assertIn("labeling changed relationships and was undone", self.ws.log)
        self.assertFiveKeepProvenance(self.ws.graph())
        same = Workspace()                                          # the same run with a well-behaved label
        self.addCleanup(same.cleanup)
        same.edit(VOICE, replace_line(13, lambda l: l + " x"))
        same.update(StubModel(), communities=True)
        self.assertEqual(self.in_ws(sync.relationships), self.in_ws(sync.relationships, same))
        self.assertTrue(all(v == f"Community {c}" for c, v in self.names().items()))

    def test_labeling_that_changes_a_node_or_a_link_tier_is_undone(self):
        same = Workspace()                                          # the same run with a well-behaved label
        self.addCleanup(same.cleanup)
        same.edit(VOICE, replace_line(13, lambda l: l + " x"))
        same.update(StubModel(), communities=True)
        expected = {n: same.out(n).read_bytes() for n in ("graph.json", "GRAPH_REPORT.md", sync.LABELS) if same.out(n).is_file()}
        self.assertNotIn("undone", same.log)
        for breaks in ("node", "origin"):
            with self.subTest(breaks=breaks):
                ws = Workspace()
                self.addCleanup(ws.cleanup)
                ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
                ws.update(StubModel(), communities=True, label_breaks=breaks)
                self.assertIn("labeling changed relationships and was undone", ws.log)
                self.assertEqual(self.in_ws(sync.relationships, ws), self.in_ws(sync.relationships, same))
                self.assertNotIn("label_added_node", {n["id"] for n in ws.graph()["nodes"]})
                self.assertFiveKeepProvenance(ws.graph())
                names = json.loads(ws.out(sync.LABELS).read_text(encoding="utf-8"))
                self.assertTrue(all(v == f"Community {c}" for c, v in names.items()))   # the model's names went too
                self.assertEqual(ws.out("GRAPH_REPORT.md").is_file(), "GRAPH_REPORT.md" in expected)

    def in_ws(self, fn, ws=None):
        cwd = os.getcwd()
        os.chdir((ws or self.ws).dir)
        try:
            return fn()
        finally:
            os.chdir(cwd)


class TestAnchorAndMapRequests(unittest.TestCase):
    """What reconcile asks the model, on a small doc: the anchor request names every edge end
    (a heading of the doc, a node of another file); a map question is asked only when a new
    node's anchor lies in the concept's text, the one place a mapping can hold up."""

    DOC = ["# Guide", "", "## Sync", "Run the sync script before every session starts.",
           "Keep the graph branch current at all times.", "", "## Knowledge", "Query the index before each new task."]

    def setUp(self):
        try:
            import graphify  # noqa: F401
        except ImportError:
            self.skipTest("graphify is not installed")

    def run_for(self, graph, model):
        g = json.loads(json.dumps(graph))
        return g, rc._Run(g, ["guide.md"], [], lambda p: self.DOC if p == "guide.md" else None, model, "", rc.Result())

    def test_the_anchor_request_names_every_edge_end(self):
        graph = {"nodes": [
            {"id": "guide_sync", "label": "Sync", "source_file": "guide.md", "source_location": "L3", "_origin": "ast"},
            {"id": "guide_session_rule", "label": "Run sync before a session", "source_file": "guide.md",
             "source_location": None, "_origin": "semantic"},
            {"id": "scripts_sync", "label": "sync.py", "source_file": "scripts/sync.py", "source_location": "L1",
             "_origin": "ast"}],
            "links": [
            {"source": "guide_sync", "target": "guide_session_rule", "relation": "references", "source_file": "guide.md",
             "source_location": None, "_origin": "semantic"},
            {"source": "guide_session_rule", "target": "scripts_sync", "relation": "references", "source_file": "guide.md",
             "source_location": None, "_origin": "semantic"}]}
        seen = []

        def anchors(request):
            seen.append(request)
            q = "Run the sync script before every session starts."
            return {"nodes": {"guide_session_rule": q},
                    "edges": [{**e, "quote": q} for e in request["edges"]]}
        g, run = self.run_for(graph, StubModel(anchors=anchors))
        self.assertEqual(run.anchor_new("guide.md"), "done")
        (request,) = seen
        self.assertEqual(request["endpoints"], {
            "guide_sync": {"label": "Sync", "file": "guide.md", "heading": True},
            "guide_session_rule": {"label": "Run sync before a session", "file": "guide.md", "heading": False},
            "scripts_sync": {"label": "sync.py", "file": "scripts/sync.py", "heading": False}})
        self.assertTrue(all(rc.spans(e["source_location"]) for e in g["links"]))     # acceptance unchanged: anchored
        self.assertTrue(all(e["_evidence"] == "model-quote" for e in g["links"]))

    def graph_with(self, *candidates):
        """The new extraction: only these nodes (the old concept is not among them)."""
        return {"nodes": [{"id": i, "label": i, "source_file": "guide.md", "source_location": loc, "_origin": "semantic"}
                          for i, loc in candidates], "links": []}

    def ask(self, graph, model):
        g, run = self.run_for(graph, model)
        old = {"id": "guide_old_rule_before", "label": "Old rule", "source_file": "guide.md"}
        anchor = rc.make_anchor("guide.md", self.DOC, [(4, 4)])
        return run, run.ask_map(old, anchor, [(4, 4)], run.fresh("guide.md"))

    def test_no_map_call_when_no_new_node_lies_in_the_text(self):
        model = StubModel(mapping={"guide_old_rule_before": [{"node": "guide_branch", "quote": "Run the sync script before"}]})
        run, answer = self.ask(self.graph_with(("guide_branch", "L5"), ("guide_query", "L8")), model)
        self.assertEqual(answer, [])
        self.assertEqual(model.count("map"), 0)
        self.assertEqual(run.res.model_calls, 0)

    def test_an_overlapping_candidate_is_still_asked_and_mapped(self):
        quote = "Run the sync script before every session"
        model = StubModel(mapping={"guide_old_rule_before": [{"node": "guide_session", "quote": quote}]})
        run, answer = self.ask(self.graph_with(("guide_session", "L4"), ("guide_branch", "L5")), model)
        self.assertEqual(model.count("map"), 1)
        (request,) = [r for k, r in model.calls if k == "map"]
        self.assertEqual([c["id"] for c in request["candidates"]], ["guide_session"])   # only the one in the text
        self.assertEqual(answer, [("guide_session", (4, 4))])
        self.assertEqual(run.res.rejected, [])


class TestDeferredRestoredEndpoints(Base):
    """An unverified relationship with a restored endpoint waits for a document change: no
    question again while every file it rests on and its evidence are the same. A re-extraction
    leaves voice_claim_limits (L119-L124, an end of two of the five links) out; its text stays,
    so it is restored. voice_banned_words is anchored on a line of that text, so it overlaps it
    too little to map by overlap but enough for a map question: the question that would recur."""
    def first_run(self, ws=None):
        ws = ws or self.ws
        ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        model = StubModel(anchors={"voice_banned_words": self.inside(ws)})
        res = ws.update(model, cli=True, drop=("voice_claim_limits",))
        self.assertEqual(len(self.waiting(ws)), 2)
        self.assertEqual({self.mark(ws, k) for k in self.waiting(ws)}, {("unverified", "restored-endpoint")})
        self.assertGreaterEqual(model.count("map"), 1)                  # the question that would recur
        return res

    def waiting(self, ws=None):
        """The keys of the relationships on the restored voice_claim_limits."""
        return sorted(rc.edge_key(e) for e in rc.links((ws or self.ws).graph()) if "voice_claim_limits" in (e["source"], e["target"]))

    def mark(self, ws=None, key=None):
        e = next(e for e in rc.links((ws or self.ws).graph()) if rc.edge_key(e) == key)
        return e["_reconcile"]["status"], e["_reconcile"]["basis"]

    def state(self, ws=None):
        ws = ws or self.ws
        g = ws.graph()
        return (sorted(json.dumps(e, sort_keys=True) for e in rc.links(g)), sorted(json.dumps(h, sort_keys=True) for h in rc.hyperedges(g)),
                json.loads(ws.out("evidence.json").read_text(encoding="utf-8"))["relationships"])

    def still_unverified(self, ws=None):
        self.assertEqual({self.mark(ws, k) for k in self.waiting(ws)}, {("unverified", "restored-endpoint")})

    def test_unchanged_document_no_repeated_calls(self):
        self.first_run()
        before = self.state()
        model = StubModel()
        res = self.ws.update(model, changed=[])
        self.assertEqual(model.calls, [])
        self.assertEqual(sorted(res.deferred), self.waiting())
        self.assertEqual(self.state(), before)                       # left exactly as it was
        self.still_unverified()
        self.assertIn(VOICE, self.ws.stale())                       # still visible
        self.assertIn("Unverified, waiting for a document change (not asked again): 2", self.ws.log)
        self.assertIn("unverified relationships, waiting for a document change", res.reasons[VOICE])
        model = StubModel()
        self.ws.update(model, changed=[])                           # and again: still nothing asked
        self.assertEqual(model.calls, [])

    def test_changed_document_makes_it_eligible(self):
        self.first_run()
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " y"))   # the doc changed (pending in the manifest)
        model = StubModel(anchors={"voice_banned_words": self.inside()})
        res = self.ws.update(model, cli=True, drop=("voice_claim_limits",))
        self.assertEqual(res.deferred, [])
        self.assertGreaterEqual(model.count("map"), 1)
        self.still_unverified()                                     # nothing confirmed it: still unverified

    def test_changed_content_or_new_evidence_makes_it_eligible(self):
        self.first_run()
        # content changed although the run was not told so (a file the relationship rests on)
        self.ws.edit(VOICE, replace_line(121, lambda l: l + " still"))
        model = StubModel()
        res = self.ws.update(model, changed=[])
        self.assertEqual(res.deferred, [])
        self.assertGreaterEqual(model.count("map"), 1)
        # new evidence for it in the store: asked again
        ws = Workspace()
        self.addCleanup(ws.cleanup)
        self.first_run(ws)
        store = json.loads(ws.out("evidence.json").read_text(encoding="utf-8"))
        key = self.waiting(ws)[0]
        rec = store["relationships"][key]
        rec["anchors"]["evidence"] = rec["anchors"]["source"] or rec["anchors"]["target"]
        ws.out("evidence.json").write_text(json.dumps(store, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        model = StubModel()
        res = ws.update(model, changed=[])
        self.assertNotIn(key, res.deferred)
        self.assertIn(self.waiting(ws)[1], res.deferred)            # the other one, unchanged, still waits
        self.assertGreaterEqual(model.count("map"), 1)

    def test_an_unanswered_question_is_asked_again(self):
        # the model could not answer the map question (unavailable, failed or over a cap): no
        # `wait`, so the next run asks again although nothing changed
        self.ws.edit(VOICE, replace_line(13, lambda l: l + " x"))
        self.ws.update(StubModel(anchors={"voice_banned_words": self.inside()}, mapping="unavailable"),
                       cli=True, drop=("voice_claim_limits",))
        self.still_unverified()
        store = json.loads(self.ws.out("evidence.json").read_text(encoding="utf-8"))
        self.assertFalse(any("wait" in store["relationships"][k] for k in self.waiting()))
        model = StubModel()
        res = self.ws.update(model, changed=[])
        self.assertEqual(res.deferred, [])
        self.assertGreaterEqual(model.count("map"), 1)
        model = StubModel()                                         # answered now: it waits from here on
        self.ws.update(model, changed=[])
        self.assertEqual(model.calls, [])

    def test_verified_relationships_unchanged_and_deferred_stay_unverified(self):
        self.first_run()
        g = self.ws.graph()
        five = between(g, VOICE, OPS)
        others = {rc.edge_key(e): e for e in rc.links(g) if rc.edge_key(e) not in self.waiting()}
        model = StubModel(verify=True)                              # even a model that would say yes is not asked
        self.ws.update(model, changed=[])
        g = self.ws.graph()
        self.assertEqual(model.calls, [])
        self.assertEqual(between(g, VOICE, OPS), five)
        self.assertFiveKeepProvenance(g)
        self.assertEqual({rc.edge_key(e): e for e in rc.links(g) if rc.edge_key(e) in others}, others)
        self.still_unverified()

    def test_waiting_survives_serialization_and_a_reload(self):
        self.first_run()
        for key in self.waiting():
            rec = json.loads(self.ws.out("evidence.json").read_text(encoding="utf-8"))["relationships"][key]
            self.assertEqual(set(rec["wait"]), {"files", "anchors"})
            self.assertEqual(set(rec["wait"]["files"]), {VOICE, OPS})
            self.assertTrue(all(isinstance(h, str) and len(h) == 64 for h in rec["wait"]["files"].values()))
        # as CI does: the portable files come back from the branch into another checkout of the same commit
        other = Workspace()
        self.addCleanup(other.cleanup)
        other.edit(VOICE, replace_line(13, lambda l: l + " x"))
        other.dirty.clear()
        for name in sync.PORTABLE:
            if self.ws.out(name).is_file():
                data = self.ws.out(name).read_text(encoding="utf-8")
                if name == "evidence.json":                         # re-serialized differently
                    data = json.dumps(json.loads(data), ensure_ascii=False)
                other.out(name).write_text(data, encoding="utf-8")
        model = StubModel()
        res = other.update(model, changed=[])
        self.assertEqual(model.calls, [])
        self.assertEqual(sorted(res.deferred), self.waiting(other))
        self.still_unverified(other)

    def inside(self, ws=None):
        lines = (ws or self.ws).lines(VOICE)
        return next(lines[i - 1] for i in range(120, 125) if rc.quote_ok(lines[i - 1]) and len(rc.find_quote(lines[i - 1], lines)) == 1)


HAIKU = Path(__file__).resolve().parent / "fixtures" / "graphify_haiku_voice.json"
HAIKU_MAP = {
    "voice_claim_limits": [{"node": "voice_factual_constraints", "quote": "No predictions stated as facts. No made-up quotes."}],
    "voice_story_structure": [{"node": "voice_story_not_list", "quote": "Every Short tells a STORY, not a list of facts:"}],
    "voice_format": [   # Haiku split "My format" into several nodes
        {"node": "voice_faceless_media", "quote": "Faceless: real, openly licensed photos and footage of the people and the action, picked"},
        {"node": "voice_shorts_format", "quote": "Shorts: 25-35 seconds (60-80 words), the length of the niche's top Shorts."}],
}


def haiku_edits(text):
    """The edits voice.md had when Haiku extracted it (haiku_run/run_haiku.py)."""
    lines = text.split("\n")
    lines[12] = lines[12].replace("25-year-old", "26-year-old")
    lines[120] = lines[120].replace("- No fact", "- **No** fact", 1)
    lines[3:3] = ["", "Read this before every script."]
    return "\n".join(lines)


def label_quotes(request):
    """A stand-in for the anchoring model: for each node, the quotable line sharing the most
    words with its label (the earliest on a tie); for each edge, its source node's line."""
    lines = request["text"].split("\n")
    words = lambda t: {w for w in re.findall(r"\w{3,}", t.lower()) if w not in rc.STOP}
    nodes = {}
    for n in request["nodes"]:
        score, at = max(((len(words(n["label"] or "") & words(l)), -i) for i, l in enumerate(lines) if rc.quote_ok(l)),
                        default=(0, 0))
        if score:
            nodes[n["id"]] = lines[-at]
    return {"nodes": nodes, "edges": [{**e, "quote": nodes[e["source"]]} for e in request["edges"] if e["source"] in nodes]}


class TestHaikuReplay(Base):
    """The real claude-cli/Haiku extraction of voice.md, replayed: 38 nodes, none with a location."""

    def test_real_haiku_nodes_map_without_restored_duplicates(self):
        fixture = json.loads(HAIKU.read_text(encoding="utf-8"))
        self.ws.edit(VOICE, haiku_edits)
        self.assertEqual(hashlib.sha256((self.ws.dir / VOICE).read_bytes()).hexdigest(), fixture["voice_md_sha256"])
        model = StubModel(anchors=label_quotes, mapping=HAIKU_MAP)
        res = self.ws.update(model, replay=fixture)
        g = self.ws.graph()
        got = {(e["source"], e["relation"], e["target"]): e["_reconcile"] for e in between(g, VOICE, OPS)}
        self.assertEqual({k: (v["status"], v["basis"]) for k, v in got.items()}, {
            ("voice_story_not_list", "semantically_similar_to", "docs_operations_hook_rule"): ("confirmed", "anchor"),
            ("voice_faceless_media", "conceptually_related_to", "docs_operations_media_sources"): ("confirmed", "anchor"),
            ("voice_voice_profile", "conceptually_related_to", "docs_operations_stage3_scripts"): ("confirmed", "anchor"),
            ("voice_factual_constraints", "conceptually_related_to", "docs_operations_fact_sheet"): ("unverified", "evidence-changed"),
            ("voice_factual_constraints", "semantically_similar_to", "docs_operations_trusted_sources"): ("unverified", "evidence-changed")})
        self.assertEqual(got[("voice_voice_profile", "conceptually_related_to", "docs_operations_stage3_scripts")].get("mapped"), None)
        self.assertEqual(restored(g), [])
        self.assertEqual(rc.dangling(g), 0)
        keys = [rc.edge_key(e) for e in rc.links(g) if not rc.is_ast(e)]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(model.count("map"), 3)
        self.res = res


if __name__ == "__main__":
    unittest.main()
