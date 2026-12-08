"""Carries cross-document relationships through the re-extraction of one of their documents.

A doc is extracted on its own, so graphify cannot rebuild a link or a hyperedge it shared with
another file. Before the extraction `snapshot` takes every such relationship that touches a
changed or deleted doc, with its evidence: the exact text of each endpoint (or member) and of
the edge's own line reference, as file, lines, two lines of context on each side and sha256.
After it, `run` looks for that text in the files as they are now and decides:

  confirmed   every anchor is found word for word (moved, or only whitespace and line breaks
              differ), and each endpoint maps to a node of the new graph
  removed     an endpoint's text is gone from its file or the file is deleted (a hyperedge
              also when fewer than two members are left, or its own doc is deleted); or the
              model rejected it on the changed text
  unverified  the evidence changed, or an endpoint maps to no new node, and nothing verified
              it yet: the relationship is kept, marked, and its docs go to STALE_DOCS.txt; it
              is checked again on every run until it is confirmed or removed
  inferred    held up only by the model: a new relationship it proposed for a changed section
              (kept only with a quote found in that section and a target it was offered), or
              an old one it judged still true on changed text. The model never confirms.

Graphify's claude-cli extraction gives doc nodes and edges no source_location. The model is
asked for a verbatim quote for each such node and edge (`anchor_new`); a quote found exactly
once in the doc becomes its location and its durable anchor, otherwise it stays unanchored
and the doc is listed. An old endpoint then maps to a new node, in this order:

  same-id     the same id in the same file, and the endpoint's stored text is intact
  overlap     a new node whose lines overlap the endpoint's text (Jaccard >= JACCARD)
  model-quote the model names the node and quotes the supporting text: the quote must be in
              the stored evidence and in the endpoint's text as it is now, and the node's own
              anchor must lie in that text. When it names several (a split concept), only the
              one whose evidence meets the edge's own evidence lines is taken; otherwise none
An endpoint no node stands for is put back as a restored node (unverified); once a later run
maps it, the restored node is merged into that node and removed. Such a relationship is asked
about again only when something it rests on changed: its store record keeps the content hash of
every file it involves and a digest of its anchors (`wait`), and while all of them are the same
and none of its docs changed it waits, unverified and listed in STALE_DOCS.txt, without a call.

A kept relationship keeps its type, confidence, provenance (source_file) and everything else,
on the new ids of its endpoints; `_reconcile` records the status, the basis, how a renamed
endpoint was mapped and the ids it had first. Keyword overlap only picks the candidates the
model is shown for discovery; it never decides a relationship.

The anchors are kept in graphify-out/evidence.json and refreshed from the working tree after
every run, so the graph's commit (built_at_commit) is read only for a relationship that has no
anchor yet. Nothing here calls a model by itself: the caller passes a `Model`; without one,
changed evidence stays unverified and changed sections wait for discovery.

`run` changes nothing on disk unless the reconciled graph passes `check` (no dangling
endpoint, no duplicate relationship, every unrelated relationship unchanged); it then writes
evidence.json and graph.json through temporary files.
"""
import difflib
import hashlib
import json
import math
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

STORE = "evidence.json"
SCHEMA = 1
CONTEXT = 2          # lines kept on each side of an anchor
GONE_BELOW = 0.5     # word-sequence similarity under which anchored text counts as gone
JACCARD = 0.5        # line overlap a new node needs to take an endpoint's place
WEAK = 3             # an anchor with fewer words is checked together with its context
CANDIDATES = 8       # nodes of other docs shown to the model per changed node
QUOTE_WORDS = 3      # a quote the model gives as evidence has at least this many words
QUOTE_CHARS = 12     # ... and characters
SYMMETRIC = {"semantically_similar_to", "conceptually_related_to", "shares_data_with"}
RELATIONS = SYMMETRIC | {"references", "implements", "rationale_for"}
FIRM = ("intact", "reflowed")
STOP = set("the and for with that this from into are not was but you your its has have had "
           "will can any all one per out who what when how why than then them they their".split())


class ModelUnavailable(Exception):
    """The model could not answer: none configured, offline, refused or malformed."""


class ReconcileError(Exception):
    """The reconciled graph failed a check, so nothing was written."""


class Model:
    """The questions reconcile may ask. This one has no backend: every one is unavailable.
    Every answer is checked against the text before it is used."""

    def verify(self, request):
        """{"holds": True when the relationship still holds on the new text, False when it no
        longer does, "quote": the passage of a new text that decides it}.

        request: {"kind": "edge"|"hyperedge", "relation", "label", and per endpoint or member
        {"id", "label", "file", "old_text", "new_text"}}."""
        raise ModelUnavailable("no model configured")

    def discover(self, request):
        """New relationships of request["node"] (a changed section) to request["candidates"]:
        [{"target", "relation", "confidence_score", "evidence"}], evidence quoted from the node."""
        raise ModelUnavailable("no model configured")

    def anchor(self, request):
        """A verbatim quote from request["text"] (the doc) for each of request["nodes"]
        ({"id", "label"}) and request["edges"] ({"source", "target", "relation"}):
        {"nodes": {id: quote}, "edges": [{"source", "target", "relation", "quote"}]}.
        request["endpoints"]: {id: {"label", "file", "heading"}} for every edge end, so an end
        that is a heading of the doc or a node of another file is named too."""
        raise ModelUnavailable("no model configured")

    def map(self, request):
        """Which of request["candidates"] ({"id", "label", "text"}: new nodes of the doc) stand
        for request["old"] ({"id", "label", "file", "old_text", "new_text"}), each with the
        exact quote that supports it: [{"node", "quote"}]."""
        raise ModelUnavailable("no model configured")


@dataclass
class Result:
    confirmed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    unverified: list = field(default_factory=list)
    inferred: list = field(default_factory=list)
    rejected: list = field(default_factory=list)   # model answers that failed validation
    mapped: list = field(default_factory=list)     # (old id, new id, how) for renamed endpoints
    merged: list = field(default_factory=list)     # (restored id, node it was merged into)
    unanchored: list = field(default_factory=list) # nodes/edges still without an anchor
    reasons: dict = field(default_factory=dict)    # doc -> why it waits for a later run
    deferred: list = field(default_factory=list)   # unverified, not asked again until a doc they rest on changes
    model_calls: int = 0
    written: bool = False

    @property
    def stale(self):
        return set(self.reasons)

    def wait(self, doc, why):
        self.reasons.setdefault(doc, set()).add(why)

    def lines(self):
        out = [f"Relationships confirmed: {len(self.confirmed)}, removed: {len(self.removed)}, "
               f"unverified: {len(self.unverified)}, inferred: {len(self.inferred)}",
               f"Endpoints mapped to new nodes: {len(self.mapped)}, restored nodes merged: {len(self.merged)}, "
               f"nodes/edges left without evidence: {len(self.unanchored)}",
               f"Model calls: {self.model_calls}"]
        if self.deferred:
            out.append(f"Unverified, waiting for a document change (not asked again): {len(self.deferred)}")
        return out


# ---- text and anchors -------------------------------------------------------------------

def split_lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def spans(loc):
    """'L3', 'L3-L9', or several of them joined by commas -> [(a, b), ...]; [] when unreadable."""
    out = []
    for part in (loc or "").split(","):
        m = re.fullmatch(r"L(\d+)(?:\s*-\s*L?(\d+))?", part.strip())
        if not m:
            return []
        a, b = int(m[1]), int(m[2] or m[1])
        out.append((min(a, b), max(a, b)))
    return out


def location(segments):
    return ", ".join(f"L{a}" if a == b else f"L{a}-L{b}" for a, b in segments)


def line_set(segments):
    return {i for a, b in segments for i in range(a, b + 1)}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_anchor(path, lines, segments):
    """The exact text of each segment (a, b) of a file, with its context and hash; None when
    there is no text to anchor."""
    if lines is None:
        return None
    out = []
    for a, b in segments:
        b = min(b, len(lines))
        if a < 1 or a > b:
            continue
        text = "\n".join(lines[a - 1:b])
        if text.strip():
            out.append({"lines": [a, b], "text": text, "sha256": digest(text),
                        "before": lines[max(0, a - 1 - CONTEXT):a - 1], "after": lines[b:b + CONTEXT]})
    return {"file": path, "segments": out} if out else None


def anchor_text(anchor):
    return "\n…\n".join(seg["text"] for seg in anchor["segments"]) if anchor else None


def norm(text):
    """Text as quotes are compared: Unicode NFC, whitespace runs as one space. Nothing else
    (case, punctuation, markup) is touched."""
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def quote_ok(quote):
    q = norm(quote)
    return len(q) >= QUOTE_CHARS and len(re.findall(r"\w+", q)) >= QUOTE_WORDS


def whole_line(quote, lines):
    """A shorter quote (2 words, 6+ characters, like a heading "## My format") that is one
    whole line of the doc, list or heading marks aside, and the only such line. Its anchor
    is weak (fewer than WEAK words), so it is later found again only with its context."""
    q = norm(quote)
    if len(q) < 6 or len(re.findall(r"\w+", q)) < 2:
        return False
    bare = lambda l: norm(re.sub(r"^\s*(?:[#>*+\-]+|\d+[.)])\s*", "", l))
    return sum(1 for l in lines or [] if bare(l) == q) == 1


def find_quote(quote, lines, within=None):
    """Every place a quote is in `lines` (Unicode form and whitespace aside) as (first, last)
    line numbers; only places inside the `within` segments when given."""
    q = norm(quote)
    if not q or lines is None:
        return []
    text, owner = [], []           # the normalised lines joined by one space; char -> line
    for i, line in enumerate(lines, 1):
        t = norm(line)
        if t:
            if text:
                text.append(" ")
                owner.append(i)
            text.append(t)
            owner.extend([i] * len(t))
    joined, found, at = "".join(text), [], 0
    while (at := joined.find(q, at)) >= 0:
        found.append((owner[at], owner[at + len(q) - 1]))
        at += 1
    if within is not None:
        allowed = line_set(within)
        found = [f for f in found if set(range(f[0], f[1] + 1)) <= allowed]
    return found


def locate(anchor, lines):
    """Where an anchor's text is in the file now: (state, [(a, b), ...] of the segments found).

    intact    every segment is there character for character (it may have moved)
    reflowed  the same words in the same order; only whitespace or line breaks differ
    changed   some segment differs, or is gone while others remain
    removed   no segment is in the file any more, or the file is gone
    """
    found = [locate_segment(seg, lines) for seg in anchor["segments"]]
    kept = [where for state, where in found if state != "removed"]
    states = {state for state, _ in found}
    if not kept:
        return "removed", []
    return ("intact" if states == {"intact"} else "reflowed" if states <= set(FIRM) else "changed"), kept


def locate_segment(seg, lines):
    """(state, (a, b) or None) of one segment. Among equal matches the one whose context
    agrees most, then the nearest to where it was, wins; a passage counts as the same text
    while its word-sequence similarity is at least GONE_BELOW. A weak segment (fewer than
    WEAK words, like a front-matter '---') is intact only with its context unchanged too."""
    if lines is None:
        return "removed", None
    want = seg["text"].split("\n")
    n, old = len(want), seg["lines"][0]

    def rank(i, size):
        ctx = sum(x == y for x, y in zip(reversed(seg["before"]), reversed(lines[max(0, i - CONTEXT):i])))
        ctx += sum(x == y for x, y in zip(seg["after"], lines[i + size:i + size + CONTEXT]))
        return -ctx, abs(i + 1 - old)

    hits = [i for i in range(len(lines) - n + 1) if lines[i:i + n] == want]
    if hits and len(re.findall(r"\w+", seg["text"])) < WEAK:
        full = len(seg["before"]) + len(seg["after"])
        sure = [i for i in hits if -rank(i, n)[0] == full]
        if not sure:
            i = min(hits, key=lambda i: rank(i, n))
            return "changed", (i + 1, i + n)
        hits = sure
    if hits:
        i = min(hits, key=lambda i: rank(i, n))
        return "intact", (i + 1, i + n)
    if len(re.findall(r"\w+", seg["text"])) < WEAK:
        return "removed", None

    words = seg["text"].split()
    windows = [(i, s) for s in range(max(1, n - 3), n + 4) for i in range(len(lines) - s + 1)]
    same = [(i, s) for i, s in windows if " ".join(lines[i:i + s]).split() == words]
    if same:
        i, s = min(same, key=lambda w: (w[1], *rank(*w)))
        return "reflowed", (i + 1, i + s)

    matcher = difflib.SequenceMatcher(autojunk=False)
    matcher.set_seq2(words)
    best = None
    for i, s in windows:
        matcher.set_seq1(" ".join(lines[i:i + s]).split())
        if matcher.real_quick_ratio() < GONE_BELOW or matcher.quick_ratio() < GONE_BELOW:
            continue
        r = matcher.ratio()
        if r >= GONE_BELOW and (best is None or (-r, *rank(i, s)) < best[0]):
            best = ((-r, *rank(i, s)), i, s)
    if best:
        return "changed", (best[1] + 1, best[1] + best[2])
    return "removed", None


# ---- readers and the store ----------------------------------------------------------------

def file_reader(root="."):
    """path -> lines of the working tree file, or None when it is missing."""
    root, cache = Path(root), {}

    def read(path):
        if path and path not in cache:
            try:
                cache[path] = split_lines((root / path).read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                cache[path] = None
        return cache.get(path)
    return read


def git_reader(commit, root="."):
    """path -> lines of the file at a commit, or None."""
    cache = {}

    def read(path):
        if not commit or not path:
            return None
        if path not in cache:
            try:
                out = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root,
                                     capture_output=True, check=True).stdout
                cache[path] = split_lines(out.decode("utf-8"))
            except (subprocess.CalledProcessError, UnicodeDecodeError, OSError):
                cache[path] = None
        return cache[path]
    return read


def load_store(out):
    path = Path(out) / STORE
    if not path.is_file():
        return {"schema": SCHEMA, "relationships": {}, "docs": {}}
    store = json.loads(path.read_text(encoding="utf-8"))
    if store.get("schema") != SCHEMA:
        raise ReconcileError(f"{STORE} has schema {store.get('schema')}, expected {SCHEMA}")
    return store


def fingerprint(lines, discovery):
    return {"sha256": digest("\n".join(lines)), "lines": [digest(l)[:16] for l in lines],
            "discovery": discovery}


def waiting_on(rec, read):
    """What an unverified relationship with a restored endpoint rests on: the content hash of
    every file it involves (None for one that cannot be read) and a digest of its anchors."""
    return {"files": {f: (digest("\n".join(lines)) if (lines := read(f)) is not None else None)
                      for f in sorted(x for x in files_of(rec) if x)},
            "anchors": digest(json.dumps(rec.get("anchors"), sort_keys=True, ensure_ascii=False))}


def still_waiting(old, docs, read, doc_states):
    """True when a relationship waiting for a document change (`wait` in its store record) has
    nothing new: none of its docs changed in this run or still waits for anchors (a new anchor
    can give a mapping), every file it involves has the same content, and its anchors are the
    ones it was left with."""
    wait = (old or {}).get("wait")
    if not wait or read is None or files_of(old) & set(docs):
        return False
    if any((doc_states.get(f) or {}).get("anchoring") == "pending" for f in files_of(old)):
        return False
    return wait == waiting_on(old, read)


# ---- the graph ------------------------------------------------------------------------------

def links(graph):
    return graph["links" if "links" in graph else "edges"]


def set_links(graph, items):
    graph["links" if "links" in graph else "edges"] = items


def hyperedges(graph):
    return graph.get("hyperedges") or (graph.get("graph") or {}).get("hyperedges") or []


def set_hyperedges(graph, items):
    graph["hyperedges"] = items
    if isinstance(graph.get("graph"), dict) and "hyperedges" in graph["graph"]:
        graph["graph"]["hyperedges"] = items


def is_ast(item):
    from graphify.build import _is_ast_tier
    return _is_ast_tier(item)


def edge_key(e):
    s, t, r = e["source"], e["target"], e.get("relation")
    if r in SYMMETRIC and t < s:
        s, t = t, s
    return f"edge:{s}|{r}|{t}"


def provenance(e):
    """What an unrelated edge must keep unchanged through a run."""
    return json.dumps([e.get(k) for k in ("source", "target", "relation", "confidence",
                                          "confidence_score", "source_file", "source_location", "_origin")])


def tracked(graph):
    """Relationships graphify cannot rebuild from one file: semantic edges whose endpoints are
    in different files, and hyperedges whose members are. key -> (kind, item)."""
    nodes = {n["id"]: n for n in graph["nodes"]}
    out = {}
    for e in links(graph):
        a, b = nodes.get(e["source"]), nodes.get(e["target"])
        if a and b and not is_ast(e) and a.get("source_file") != b.get("source_file"):
            out[edge_key(e)] = ("edge", e)
    for h in hyperedges(graph):
        if len({nodes[m].get("source_file") for m in h.get("nodes", []) if m in nodes}) > 1:
            out[f"hyperedge:{h['id']}"] = ("hyperedge", h)
    return out


def ends_of(kind, item, nodes):
    if kind == "edge":
        return {"source": nodes[item["source"]], "target": nodes[item["target"]]}
    return {m: nodes[m] for m in item.get("nodes", []) if m in nodes}


def files_of(rec):
    return {n.get("source_file") for n in rec["nodes"].values()} | {rec["item"].get("source_file")}


def record(kind, item, nodes, read):
    """A relationship with its evidence anchored in the text `read` returns."""
    ends = ends_of(kind, item, nodes)
    anchors = {k: make_anchor(n.get("source_file"), read(n.get("source_file")), spans(n.get("source_location")))
               for k, n in ends.items()}
    if kind == "edge":
        anchors["evidence"] = make_anchor(item.get("source_file"), read(item.get("source_file")),
                                          spans(item.get("source_location")))
    return {"kind": kind, "item": {k: v for k, v in item.items() if k != "_reconcile"},
            "nodes": ends, "anchors": anchors}


def cautious(in_graph, in_store):
    """The `_reconcile` mark to go by: the graph's, unless the store says "inferred" and the
    graph does not (a full /graphify rebuild drops the marks): what only the model stood for
    never passes for an original relationship."""
    if (in_store or {}).get("status") == "inferred" and (in_graph or {}).get("status") != "inferred":
        return in_store
    return in_graph or in_store


def same_spans(rec, ends):
    """The stored anchors were taken on the endpoints' current spans."""
    for k, n in ends.items():
        a = rec["anchors"].get(k)
        stored = [tuple(s["lines"]) for s in a["segments"]] if a else []
        if stored != spans(n.get("source_location")):
            return False
    return True


# ---- before the extraction ------------------------------------------------------------------

def snapshot(graph, docs, store, baseline, current=None):
    """The plan: every tracked relationship touching `docs` (changed or deleted) or still
    unverified, with its anchors (the stored ones when they were taken on the same spans,
    else from `baseline`, the files at the graph's commit), and the relationships that the
    run must leave as they are. An unverified one waiting for a document change, with nothing
    changed under `current` (the working tree), is not asked about: it goes to "deferred" and
    stays as it is."""
    docs = set(docs)
    # Docs a run returns to without re-extracting them (evidence or discovery still pending)
    # may change too: their anchors are filled in. Their relationships are not protected.
    waiting = docs | {d for d, v in store.get("docs", {}).items()
                      if v.get("anchoring") == "pending" or v.get("discovery") == "pending"}
    nodes = {n["id"]: n for n in graph["nodes"]}
    saved = store.get("relationships", {})
    records, protected, deferred = {}, {}, {}
    for key, (kind, item) in tracked(graph).items():
        ends = ends_of(kind, item, nodes)
        old = saved.get(key)
        prior = cautious(item.get("_reconcile"), (old or {}).get("mark"))
        retry = (prior or {}).get("status") == "unverified"
        files = {n.get("source_file") for n in ends.values()} | {item.get("source_file")}
        if not (files & docs or retry):
            continue
        if retry and (prior or {}).get("basis") == "restored-endpoint" and still_waiting(old, docs, current,
                                                                                        store.get("docs", {})):
            deferred[key] = sorted({n.get("source_file") for n in ends.values()
                                    if (n.get("_reconcile") or {}).get("basis") == "restored-endpoint"} - {None})
            continue
        if old and (retry or same_spans(old, ends)):
            rec = {"kind": kind, "item": {k: v for k, v in item.items() if k != "_reconcile"},
                   "nodes": ends, "anchors": old["anchors"]}
        else:
            rec = record(kind, item, nodes, baseline)
        rec["retry"], rec["prior"] = retry, prior
        records[key] = rec
    for e in links(graph):
        a, b = nodes.get(e["source"]), nodes.get(e["target"])
        if (not is_ast(e) and a and b and edge_key(e) not in records
                and not {a.get("source_file"), b.get("source_file")} & waiting):
            protected[edge_key(e) + "#" + provenance(e)] = provenance(e)
    for h in hyperedges(graph):
        files = {nodes[m].get("source_file") for m in h.get("nodes", []) if m in nodes}
        if f"hyperedge:{h['id']}" not in records and not files & waiting:
            protected[f"hyperedge:{h['id']}"] = json.dumps(sorted(h.get("nodes", [])))
    return {"records": records, "protected": protected, "docs": sorted(docs), "deferred": deferred}


# ---- after the extraction -------------------------------------------------------------------

def map_endpoint(old, path, where, by_file):
    """The node that now stands for the text at segments `where` of `path`: the old id when it
    still covers it, else the node whose lines overlap it most (Jaccard >= JACCARD); between
    equal overlaps, the only one with the old node's norm_label. None when no node covers it
    or two still cover it equally well."""
    want = line_set(where)
    label = old.get("norm_label") or (old.get("label") or "").lower()
    scored = []
    for n in by_file.get(path, ()):
        have = line_set(spans(n.get("source_location")))
        if have:
            j = len(want & have) / len(want | have)
            if j >= JACCARD:
                same = (n.get("norm_label") or (n.get("label") or "").lower()) == label
                scored.append((n["id"] != old["id"], -j, not same, n["id"]))
    if not scored:
        return None
    scored.sort()
    if len(scored) > 1 and scored[0][:3] == scored[1][:3]:
        return None
    return scored[0][3]


class _Run:
    def __init__(self, graph, extracted, deleted, read, model, commit, result):
        self.graph, self.read, self.model, self.commit, self.res = graph, read, model, commit, result
        self.extracted, self.deleted = set(extracted), set(deleted)
        self.nodes = {n["id"]: n for n in graph["nodes"]}
        self.by_file = {}
        for n in graph["nodes"]:
            self.by_file.setdefault(n.get("source_file"), []).append(n)
        self.keys = {edge_key(e) for e in links(graph)}
        self.store_records = {}      # new key -> record to store when it must keep old anchors
        self.added = []              # keys of the relationships this run wrote
        self.proposals = {}          # (file, old id) -> the model's verified mappings, or None
        self.merges = {}             # restored node id -> the node a mapping now stands for
        self.outcomes = []           # (key, status before, status after) of every settled one
        self.unanswered = 0          # questions the model could not answer (unavailable, failed, refused)

    def resolve(self, node, anchor, prefer=None):
        """(state, new id or None, new segments or None, how it was mapped) for one endpoint
        or member. `prefer`: the edge's own evidence lines, to settle a split concept."""
        path = node.get("source_file")
        if path in self.deleted:
            return "removed", None, None, None
        lines = self.read(path)
        if lines is None:
            return "removed", None, None, None
        if anchor is None:          # nothing to check the text against: only an untouched file
            same = node["id"] in self.nodes and path not in self.extracted and not self.is_restored(node["id"])
            return ("intact" if same else "unanchored"), (node["id"] if same else None), None, "same-id"
        state, where = locate(anchor, lines)
        if state == "removed":
            return state, None, None, None
        new_id, how = self.identify(node, state, where, anchor, prefer)
        return state, new_id, where, how

    def fresh(self, path):
        """The nodes of a file that an extraction, not reconcile, stands for."""
        return [n for n in self.by_file.get(path, []) if not self.is_restored(n["id"])]

    def identify(self, old, state, where, anchor, prefer):
        """Which node stands for an old endpoint whose text is now at `where`: (id, how)."""
        path, fresh = old.get("source_file"), self.fresh(old.get("source_file"))
        if old["id"] in self.nodes and not self.is_restored(old["id"]) and state in FIRM:
            have = line_set(spans(self.nodes[old["id"]].get("source_location")))
            if not have or have & line_set(where):
                return old["id"], "same-id"
        new_id = map_endpoint(old, path, where, {path: fresh})
        if new_id:
            return new_id, "overlap"
        new_id = self.model_identity(old, anchor, where, prefer, fresh)
        return (new_id, "model-quote") if new_id else (None, None)

    def model_identity(self, old, anchor, where, prefer, fresh):
        """The node the model maps an old concept to, once its quote checks out; of a split
        concept, the one part whose evidence meets `prefer`. None when nothing (or more than
        one thing) holds up."""
        key = (old.get("source_file"), old["id"])
        if key not in self.proposals:
            self.proposals[key] = self.ask_map(old, anchor, where, fresh)
        accepted = self.proposals[key] or []
        ids = sorted({nid for nid, _ in accepted})
        if len(ids) > 1 and prefer:
            want = line_set(prefer)
            ids = sorted({nid for nid, at in accepted
                          if (line_set(spans(self.nodes[nid].get("source_location"))) | line_set([at])) & want})
        if len(ids) == 1:
            return ids[0]
        if accepted:
            self.res.rejected.append((("map", old["id"], sorted({nid for nid, _ in accepted})),
                                      "ambiguous: the parts cannot be told apart by this relationship's evidence"))
        return None

    def ask_map(self, old, anchor, where, fresh):
        """The model's proposals for an old concept that hold up: [(new id, quote lines)].
        A proposal holds up when it names an offered node and quotes text that is in the stored
        evidence and in the concept's text as it is now, and that node's own anchor lies in
        that text. None when the model could not answer."""
        path = old.get("source_file")
        lines = self.read(path)
        # Only nodes whose own anchor lies in the concept's text can hold up (the last check
        # below), so only they are offered; none of them, no question.
        cands = [n for n in fresh if not is_ast(n) and spans(n.get("source_location"))
                 and line_set(spans(n.get("source_location"))) & line_set(where or [])]
        if anchor is None or not cands:
            return []
        self.res.model_calls += 1
        try:
            answer = self.model.map({
                "old": {"id": old["id"], "label": old.get("label"), "file": path,
                        "old_text": anchor_text(anchor), "new_text": self.text_at(path, where)},
                "candidates": [{"id": n["id"], "label": n.get("label"), "text": self.node_text(n)} for n in cands]})
        except Exception:      # no model, or it failed: the endpoint stays unmapped
            self.unanswered += 1
            return None
        offered, stored, ok = {n["id"] for n in cands}, norm(anchor_text(anchor)), []
        for p in answer if isinstance(answer, list) else []:
            at, reason = [], None
            if not isinstance(p, dict) or not isinstance(p.get("node"), str) or not isinstance(p.get("quote"), str):
                reason = "incomplete"
            elif p["node"] not in offered:
                reason = "node was not offered"
            elif not quote_ok(p["quote"]):
                reason = "quote too short"
            elif norm(p["quote"]) not in stored:
                reason = "quote not in the stored evidence"
            elif not (at := find_quote(p["quote"], lines, within=where)):
                reason = "quote not in the current text"
            elif not line_set(spans(self.nodes[p["node"]].get("source_location"))) & line_set(where):
                reason = "the node's own evidence is outside this text"
            if reason:
                self.res.rejected.append((("map", old["id"], p), reason))
            elif p["node"] not in {nid for nid, _ in ok}:
                ok.append((p["node"], at[0]))
        return ok

    def anchor_new(self, doc):
        """Gives the doc's nodes and edges that have no location one from a model quote that is
        found exactly once in the doc; that text becomes their anchor. "done", or "pending"
        while some are left without one."""
        lines = self.read(doc)
        if lines is None:
            return "done"
        nodes = [n for n in self.by_file.get(doc, []) if not is_ast(n) and not self.is_restored(n["id"])
                 and not spans(n.get("source_location"))]
        edges = [e for e in links(self.graph) if e.get("source_file") == doc and not is_ast(e)
                 and not spans(e.get("source_location"))]
        if not nodes and not edges:
            return "done"
        # Every edge end named (label, file, a heading or not): an end outside `nodes` (a heading
        # of the doc, a node of another file) would otherwise reach the model as a bare id.
        ends = {}
        for e in edges:
            for i in (e["source"], e["target"]):
                n = self.nodes.get(i, {})
                ends[i] = {"label": n.get("label"), "file": n.get("source_file"),
                           "heading": bool(n) and is_ast(n) and n.get("source_file") == doc}
        self.res.model_calls += 1
        try:
            answer = self.model.anchor({
                "file": doc, "text": "\n".join(lines),
                "nodes": [{"id": n["id"], "label": n.get("label")} for n in nodes],
                "edges": [{"source": e["source"], "target": e["target"], "relation": e.get("relation")} for e in edges],
                "endpoints": ends})
        except Exception:
            answer = None
        answer = answer if isinstance(answer, dict) else {}
        quotes = answer.get("nodes") if isinstance(answer.get("nodes"), dict) else {}
        equotes = {(q.get("source"), q.get("relation"), q.get("target")): q.get("quote")
                   for q in answer.get("edges") or [] if isinstance(q, dict)}
        left = 0
        for item, what, q in ([(n, n["id"], quotes.get(n["id"])) for n in nodes]
                              + [(e, edge_key(e), equotes.get((e["source"], e.get("relation"), e["target"]))) for e in edges]):
            usable = isinstance(q, str) and (quote_ok(q) or whole_line(q, lines))
            at = find_quote(q, lines) if usable else []
            if len(at) == 1:
                item["source_location"] = location(at)
                item.setdefault("_origin", "semantic")
                item["_evidence"] = "model-quote"
                continue
            left += 1
            self.res.unanchored.append(what)
            if q is not None:
                self.res.rejected.append((("anchor", what, q), "quote too short" if not usable
                                          else "quote not in the doc" if not at else f"quote found {len(at)} times"))
        if left:
            self.res.wait(doc, "evidence not anchored")
        return "pending" if left else "done"

    def restore(self, node, where):
        """Puts back an endpoint whose text is still there but that no new node stands for (or
        keeps the one put back before)."""
        if node["id"] in self.nodes and self.is_restored(node["id"]):
            if where:
                self.nodes[node["id"]]["source_location"] = location(where)
            return node["id"]
        n = {k: v for k, v in node.items() if k != "_reconcile"}
        if where:
            n["source_location"] = location(where)
        if n["id"] in self.nodes:
            n["id"] = f"{node['id']}__restored"
        if n["id"] not in self.nodes:
            n["_reconcile"] = {"status": "unverified", "basis": "restored-endpoint"}
            self.graph["nodes"].append(n)
            self.nodes[n["id"]] = n
            self.by_file.setdefault(n.get("source_file"), []).append(n)
        return n["id"]

    def is_restored(self, node_id):
        """A node reconcile put back stays unverified until an extraction stands for it again."""
        return (self.nodes[node_id].get("_reconcile") or {}).get("basis") == "restored-endpoint"

    def place(self, old, new_id, way):
        """Records how an endpoint was mapped, and a restored node a mapping now stands for."""
        if new_id == old["id"]:
            return
        if (old.get("_reconcile") or {}).get("basis") == "restored-endpoint" and not self.is_restored(new_id):
            self.merges[old["id"]] = new_id
        if way and (old["id"], new_id, way) not in self.res.mapped:
            self.res.mapped.append((old["id"], new_id, way))

    def merge_restored(self):
        """Merges each restored node that a mapping now stands for into that node: its links and
        hyperedge memberships move over (never twice, never onto itself) and it goes."""
        for old, new in sorted(self.merges.items()):
            if old not in self.nodes or new not in self.nodes or not self.is_restored(old) or self.is_restored(new):
                continue
            others = [e for e in links(self.graph) if old not in (e["source"], e["target"])]
            seen, moved = {edge_key(e) for e in others}, []
            for e in links(self.graph):
                if old in (e["source"], e["target"]):
                    e = {**e, "source": new if e["source"] == old else e["source"],
                         "target": new if e["target"] == old else e["target"]}
                    if e["source"] != e["target"] and edge_key(e) not in seen:
                        seen.add(edge_key(e))
                        moved.append(e)
            set_links(self.graph, others + moved)
            hs = []
            for h in hyperedges(self.graph):
                if old in h.get("nodes", []):
                    h = {**h, "nodes": list(dict.fromkeys(new if m == old else m for m in h["nodes"]))}
                    if len(h["nodes"]) < 2:
                        self.res.removed.append((f"hyperedge:{h['id']}", "one member left after a merge"))
                        continue
                hs.append(h)
            set_hyperedges(self.graph, hs)
            node = self.nodes.pop(old)
            self.graph["nodes"] = [n for n in self.graph["nodes"] if n["id"] != old]
            self.by_file[node.get("source_file")].remove(node)
            self.res.merged.append((old, new))
        self.keys = {edge_key(e) for e in links(self.graph)}

    def ask(self, request):
        """The model's verdict, True or False, only with a quote of at least QUOTE_WORDS words
        that is found in a NEW text it was shown; None when it cannot answer or its quote does
        not hold up."""
        self.res.model_calls += 1
        try:
            answer = self.model.verify(request)
        except Exception:      # any failure of the model leaves the relationship unverified
            self.unanswered += 1
            return None
        sides = request["members"] if request.get("kind") == "hyperedge" else \
            [request.get("source") or {}, request.get("target") or {}, request.get("evidence") or {}]
        texts = [norm(s.get("new_text")) for s in sides if s.get("new_text")]
        holds, quote = (answer.get("holds"), answer.get("quote")) if isinstance(answer, dict) else (None, None)
        reason = ("no verdict" if not isinstance(holds, bool)
                  else "no supporting quote" if not (isinstance(quote, str) and quote_ok(quote))
                  else "quote not in the new text" if not any(norm(quote) in t for t in texts) else None)
        if reason:
            self.res.rejected.append((("verify", request.get("relation"), answer), reason))
            return None
        return holds

    def text_at(self, path, where):
        lines = self.read(path)
        if not where or not lines:
            return None
        return "\n…\n".join("\n".join(lines[a - 1:min(b, len(lines))]) for a, b in where)

    def side(self, node, anchor, where, new_id):
        return {"id": new_id or node["id"], "label": node.get("label"), "file": node.get("source_file"),
                "old_text": anchor_text(anchor), "new_text": self.text_at(node.get("source_file"), where)}

    def mark(self, status, basis, renamed, mapped=None):
        mark = {"status": status, "basis": basis}
        if renamed:
            mark["was"] = renamed
        if mapped:
            mark["mapped"] = mapped
        if self.commit:
            mark["commit"] = self.commit
        return mark

    @staticmethod
    def held(prior, states):
        """The status of a relationship whose evidence held: confirmed, unless only the model
        ever stood for it (inferred), which unchanged text does not turn into confirmed."""
        status = "inferred" if (prior or {}).get("status") == "inferred" else "confirmed"
        return status, "anchor" if all(s == "intact" for s in states) else "anchor-whitespace"

    def settle_edge(self, key, rec):
        item, anchors = rec["item"], rec["anchors"]
        before = self.unanswered
        ev = anchors.get("evidence")
        ev_state, ev_where = locate(ev, self.read(ev["file"])) if ev else ("intact", None)
        ends = {}
        for r in ("source", "target"):
            node = rec["nodes"][r]
            prefer = ev_where if ev and ev["file"] == node.get("source_file") else None
            ends[r] = self.resolve(node, anchors.get(r), prefer)
        gone = [r for r, end in ends.items() if end[0] == "removed"]
        if gone:
            self.res.removed.append((key, f"text of the {' and '.join(gone)} is gone"))
            return
        states = [ends["source"][0], ends["target"][0], ev_state]
        if all(s in FIRM for s in states):
            status, basis = self.held(rec.get("prior"), states)
        else:
            verdict = self.ask({"kind": "edge", "relation": item.get("relation"),
                                **{r: self.side(rec["nodes"][r], anchors.get(r), ends[r][2], ends[r][1]) for r in ends},
                                "evidence": {"file": ev and ev["file"], "old_text": anchor_text(ev),
                                             "new_text": self.text_at(ev["file"], ev_where) if ev else None}})
            if verdict is False:
                self.res.removed.append((key, "the model rejected it on the changed text"))
                return
            status, basis = ("inferred", "model-verified") if verdict else ("unverified", "evidence-changed")
        new, how = {}, {}
        for r, (state, new_id, where, way) in ends.items():
            old = rec["nodes"][r]
            if new_id is None:
                new_id = self.restore(old, where)
            else:
                self.place(old, new_id, way)
            if self.is_restored(new_id):
                status, basis = "unverified", "restored-endpoint"
            elif new_id != old["id"] or way == "model-quote":
                how[r] = way
            new[r] = new_id
        e = dict(item)
        e["source"], e["target"] = new["source"], new["target"]
        if ev_where:
            e["source_location"] = location(ev_where)
        # `was`: the ids it was first extracted under; `mapped`: how each renamed end was mapped
        prior = (rec.get("prior") or {}).get("was") or {}
        first = {r: prior.get(r, rec["nodes"][r]["id"]) for r in new}
        earlier = (rec.get("prior") or {}).get("mapped") or {}
        how.update({r: earlier[r] for r in new if r not in how and r in earlier and first[r] != new[r]})
        e["_reconcile"] = self.mark(status, basis, {r: first[r] for r in new if first[r] != new[r]}, how)
        k = edge_key(e)
        was = (rec.get("prior") or {}).get("status")
        if k in self.keys:      # the extraction rebuilt it already
            if was == "inferred":   # only the model ever stood for it: it stays so marked
                fresh = next(x for x in links(self.graph) if edge_key(x) == k)
                fresh["_reconcile"] = self.mark("inferred", "re-extracted", {})
                self.outcomes.append((key, was, "inferred"))
            else:
                self.res.confirmed.append((k, "re-extracted"))
            return
        self.outcomes.append((key, was, status))
        links(self.graph).append(e)
        self.keys.add(k)
        self.added.append(k)
        if status == "unverified":
            self.keep_old_anchors(k, "edge", e, {"source": anchors.get("source"), "target": anchors.get("target"),
                                                  "evidence": anchors.get("evidence")},
                                  basis, self.answered(rec["nodes"].values(), before))
            culprits = {rec["nodes"][r].get("source_file") for r, end in ends.items()
                        if end[0] not in FIRM or self.is_restored(new[r])}
            self.stale(rec, culprits | ({ev["file"]} if ev and ev_state not in FIRM else set()))
            self.res.unverified.append((k, basis))
        else:
            self.res.confirmed.append((k, basis))

    def settle_hyperedge(self, key, rec):
        item, anchors = rec["item"], rec["anchors"]
        before = self.unanswered
        owner = item.get("source_file")
        if owner in self.deleted or self.read(owner) is None:
            self.res.removed.append((key, "its own doc is deleted"))
            return
        members, states, restored = [], [], False
        for m in item.get("nodes", []):
            if m not in rec["nodes"]:
                continue
            state, new_id, where, way = self.resolve(rec["nodes"][m], anchors.get(m))
            if state == "removed":
                continue
            if new_id is None:
                new_id = self.restore(rec["nodes"][m], where)
            else:
                self.place(rec["nodes"][m], new_id, way)
            restored = restored or self.is_restored(new_id)
            if new_id not in members:
                members.append(new_id)
                states.append((m, state, where))
        if len(members) < 2:
            self.res.removed.append((key, f"{len(members)} member(s) left"))
            return
        lost = len(members) < len(rec["nodes"])
        if not lost and not restored and all(s in FIRM for _, s, _ in states):
            status, basis = self.held(rec.get("prior"), [s for _, s, _ in states])
        else:
            verdict = self.ask({"kind": "hyperedge", "relation": item.get("relation"), "label": item.get("label"),
                                "members": [self.side(rec["nodes"][m], anchors.get(m), w, nid)
                                            for (m, _, w), nid in zip(states, members)],
                                "lost": [rec["nodes"][m].get("label") for m in rec["nodes"]
                                         if m not in {m for m, _, _ in states}]})
            if verdict is False:
                self.res.removed.append((key, "the model rejected it on the changed members"))
                return
            if verdict and not restored:
                status, basis = "inferred", "model-verified"
            else:
                status, basis = "unverified", "members-changed" if not restored else "restored-endpoint"
        h = dict(item)
        h["nodes"] = members
        prior = {mid: orig for orig, mid in ((rec.get("prior") or {}).get("was") or {}).items()}
        first = [(prior.get(m, m), nid) for (m, _, _), nid in zip(states, members)]
        h["_reconcile"] = self.mark(status, basis, {orig: nid for orig, nid in first if orig != nid})
        if lost:
            h["_reconcile"]["lost"] = [m for m in rec["nodes"] if m not in {m for m, _, _ in states}]
        hs = [x for x in hyperedges(self.graph) if x["id"] != h["id"]
              and sorted(x.get("nodes", [])) != sorted(members)]
        set_hyperedges(self.graph, hs + [h])
        k = f"hyperedge:{h['id']}"
        self.added.append(k)
        self.outcomes.append((key, (rec.get("prior") or {}).get("status"), status))
        if status == "unverified":
            self.keep_old_anchors(k, "hyperedge", h, {nid: anchors.get(m) for (m, _, _), nid in zip(states, members)},
                                  basis, self.answered(rec["nodes"].values(), before))
            self.stale(rec, {rec["nodes"][m].get("source_file") for (m, s, _), nid in zip(states, members)
                             if s not in FIRM or self.is_restored(nid)})
            self.res.unverified.append((k, basis))
        else:
            self.res.confirmed.append((k, basis))

    def keep_old_anchors(self, key, kind, item, anchors, basis=None, answered=False):
        """An unverified relationship is checked again later against its old evidence; one with
        a restored endpoint whose questions were all answered, only once something it rests on
        changed (`wait`, see still_waiting). A question the model could not answer is asked again."""
        rec = {"kind": kind, "item": {k: v for k, v in item.items() if k != "_reconcile"},
               "nodes": ends_of(kind, item, self.nodes), "anchors": anchors}
        if basis == "restored-endpoint" and answered:
            rec["wait"] = waiting_on(rec, self.read)
        self.store_records[key] = rec

    def answered(self, ends, before):
        """No question about a relationship went unanswered: none since `before` (the count when
        it was settled), and none for its ends earlier in this run (a cached failed mapping)."""
        return self.unanswered == before and not any(
            (n.get("source_file"), n["id"]) in self.proposals and self.proposals[(n.get("source_file"), n["id"])] is None
            for n in ends)

    def stale(self, rec, culprits=()):
        """Lists the docs to look at again: those whose evidence did not hold (`culprits`),
        else the re-extracted ones, else the relationship's own doc."""
        files = {f for f in files_of(rec) if f and self.read(f) is not None}
        mine = files & (self.extracted | self.deleted)
        for doc in (set(culprits) & files) or mine or ({rec["item"].get("source_file")} & files) or files:
            self.res.wait(doc, "unverified relationships")

    # -- discovery

    def node_text(self, n):
        return self.text_at(n.get("source_file"), spans(n.get("source_location"))) or ""

    def candidates(self, node, text, linked):
        """Semantic nodes of other files sharing at least two words with the node, rarest
        shared words first (idf). Retrieval only: the model decides."""
        def words(t):
            return {w for w in re.findall(r"\w{3,}", t.lower()) if w not in STOP}
        mine = words(f"{node.get('label', '')} {text}")
        pool = []
        for n in self.graph["nodes"]:
            if (is_ast(n) or n.get("source_file") == node.get("source_file") or n["id"] in linked
                    or n.get("source_file") in self.deleted):
                continue
            ctext = self.node_text(n)
            pool.append((n["id"], ctext, words(f"{n.get('label', '')} {ctext}")))
        df = {}
        for _, _, ws in pool:
            for w in ws:
                df[w] = df.get(w, 0) + 1
        scored = []
        for i, ctext, ws in pool:
            shared = mine & ws
            if len(shared) >= 2:
                scored.append((-sum(math.log((1 + len(pool)) / df[w]) for w in shared), i, ctext[:1500]))
        scored.sort()
        return [{"id": i, "label": self.nodes[i].get("label"), "file": self.nodes[i].get("source_file"), "text": t}
                for _, i, t in scored[:CANDIDATES]]

    def discover(self, doc, changed_lines):
        """Asks the model about the nodes of `doc` that lie in changed lines. True when done."""
        linked = {}
        for e in links(self.graph):
            linked.setdefault(e["source"], set()).add(e["target"])
            linked.setdefault(e["target"], set()).add(e["source"])
        for n in sorted(self.by_file.get(doc, []), key=lambda n: n["id"]):
            s = spans(n.get("source_location"))
            if is_ast(n) or not changed_lines & line_set(s):
                continue
            text = self.node_text(n)
            cands = self.candidates(n, text, linked.get(n["id"], set()))
            if not cands:
                continue
            self.res.model_calls += 1
            try:
                proposals = self.model.discover({"node": {"id": n["id"], "label": n.get("label"), "file": doc, "text": text},
                                                 "candidates": cands, "relations": sorted(RELATIONS)})
            except Exception:
                return False
            for p in proposals if isinstance(proposals, list) else []:
                self.accept(n, s, text, p, {c["id"] for c in cands})
        return True

    def accept(self, node, s, text, p, offered):
        """Adds a proposed relationship only when it holds up: an offered target, a known
        relation, a score in [0, 1] and a quote found in the node's own text."""
        quote = " ".join(str(p.get("evidence") or "").split()) if isinstance(p, dict) else ""
        try:
            score = float(p.get("confidence_score"))
        except (TypeError, ValueError, AttributeError):
            score = -1
        reason = ("target was not offered" if not isinstance(p, dict) or p.get("target") not in offered
                  else "unknown relation" if p.get("relation") not in RELATIONS
                  else "bad confidence_score" if not 0 <= score <= 1
                  else "quote too short" if len(quote) < 12
                  else "quote not in the text" if quote not in " ".join(text.split())
                  else None)
        if reason is None:
            e = {"source": node["id"], "target": p["target"], "relation": p["relation"], "_origin": "semantic",
                 "confidence": "INFERRED", "confidence_score": round(score, 2), "source_file": node["source_file"],
                 "source_location": location([self.quote_lines(node, s, quote)]), "weight": 1.0}
            if edge_key(e) in self.keys:
                reason = "already in the graph"
        if reason:
            self.res.rejected.append((p, reason))
            return
        e["_reconcile"] = self.mark("inferred", "model-discovery", {})
        e["_reconcile"]["evidence"] = quote
        links(self.graph).append(e)
        self.keys.add(edge_key(e))
        self.added.append(edge_key(e))
        self.res.inferred.append((edge_key(e), quote))

    def quote_lines(self, node, segments, quote):
        """The fewest lines of the node's segments that hold the quote."""
        lines = self.read(node["source_file"])
        for lo, hi in segments:
            for size in range(1, hi - lo + 2):
                for a in range(lo, hi - size + 2):
                    if quote in " ".join(" ".join(lines[a - 1:a - 1 + size]).split()):
                        return a, a + size - 1
        return segments[0]


def changed_lines(old, new):
    """Line numbers of `new` that are not in `old` (both line-hash lists; old None: all)."""
    if old is None:
        return set(range(1, len(new) + 1))
    out = set()
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ("replace", "insert"):
            out |= set(range(j1 + 1, j2 + 1))
    return out


def dangling(graph):
    have = {n["id"] for n in graph["nodes"]}
    return (sum(1 for e in links(graph) if e["source"] not in have or e["target"] not in have)
            + sum(1 for h in hyperedges(graph) for m in h.get("nodes", []) if m not in have))


def check(graph, plan, added, before=0, merged=(), outcomes=()):
    """Raises ReconcileError unless the graph is whole: every endpoint and member exists (no
    more dangling ones than `before` the run), no relationship is there twice, no merged node
    is left, nothing only the model stood for (inferred) came out confirmed, and every
    relationship the run had no business with is as it was."""
    ids = [n["id"] for n in graph["nodes"]]
    have = set(ids)
    problems = [f"{k} went from inferred to confirmed" for k, was, now in outcomes
                if was == "inferred" and now == "confirmed"]
    if len(have) != len(ids):
        problems.append("duplicate node ids")
    if dangling(graph) > before:
        problems.append(f"{dangling(graph) - before} new dangling endpoint(s)")
    problems += [f"merged node {old} still there" for old, _ in merged if old in have]
    seen = {}
    for e in links(graph):
        if e["source"] not in have or e["target"] not in have:
            if edge_key(e) in added:
                problems.append(f"dangling {edge_key(e)}")
        if not is_ast(e):
            seen[edge_key(e)] = seen.get(edge_key(e), 0) + 1
    problems += [f"duplicate {k}" for k in added if seen.get(k, 0) > 1]
    for h in hyperedges(graph):
        missing = [m for m in h.get("nodes", []) if m not in have]
        if f"hyperedge:{h['id']}" in added and (missing or len(h.get("nodes", [])) < 2):
            problems.append(f"broken hyperedge {h['id']}")
    now = {edge_key(e) + "#" + provenance(e) for e in links(graph)}
    hyper = {f"hyperedge:{h['id']}": json.dumps(sorted(h.get("nodes", []))) for h in hyperedges(graph)}
    for k, v in plan["protected"].items():
        if k.startswith("hyperedge:"):
            members = json.loads(v)
            if hyper.get(k) != v and all(m in have for m in members):
                problems.append(f"unrelated {k} changed")
        elif k not in now:
            ends = json.loads(v)[:2]
            if all(x in have for x in ends):
                problems.append(f"unrelated {k.split('#')[0]} changed or lost")
    if problems:
        raise ReconcileError("; ".join(problems[:10]) + (f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""))


def write_atomic(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def run(out, plan, store, *, extracted, deleted, unsynced=(), model=None, read=None, baseline=None, commit=""):
    """Reconciles graphify-out/graph.json after the extraction of `extracted` and the deletion
    of `deleted`, then writes evidence.json and graph.json. `unsynced` are docs whose graph
    part is older than the working tree (extraction failed): their new anchors come from
    `baseline`, not from the working tree. Raises before writing anything when a check fails.
    Returns a Result."""
    out, model = Path(out), model or Model()
    read = read or file_reader()
    baseline = baseline or (lambda path: None)
    res = Result()
    path = out / "graph.json"
    text = path.read_text(encoding="utf-8")
    graph = json.loads(text)
    work = _Run(graph, extracted, deleted, read, model, commit, res)
    touched = work.extracted | work.deleted
    active = {k: r for k, r in plan["records"].items() if files_of(r) & touched or r.get("retry")}
    # Waiting for a document change: not asked about, left as they are, and still reported.
    for key, waiting_docs in sorted(plan.get("deferred", {}).items()):
        res.deferred.append(key)
        for d in waiting_docs:
            res.wait(d, "unverified relationships, waiting for a document change")
    before = dangling(graph)
    docs = store.setdefault("docs", {})
    for d in sorted(work.deleted):
        docs.pop(d, None)

    # Evidence for what the extraction left without a location (claude-cli gives none).
    anchoring = {d: work.anchor_new(d) for d in sorted(
        (work.extracted | {d for d, v in docs.items() if v.get("anchoring") == "pending"}) - work.deleted)}

    # Copies of active relationships still in the graph (not re-extracted) are settled again.
    fresh = lambda e: any(work.nodes.get(x, {}).get("source_file") in work.extracted for x in (e["source"], e["target"]))
    set_links(graph, [e for e in links(graph) if edge_key(e) not in active or fresh(e)])
    set_hyperedges(graph, [h for h in hyperedges(graph)
                           if f"hyperedge:{h['id']}" not in active or h.get("source_file") in work.extracted])
    work.keys = {edge_key(e) for e in links(graph)}

    for key, rec in sorted(active.items()):
        (work.settle_edge if rec["kind"] == "edge" else work.settle_hyperedge)(key, rec)
    work.merge_restored()

    waiting = {d for d, v in docs.items() if v.get("discovery") == "pending" and d not in touched}
    for d in sorted((work.extracted | waiting) - work.deleted):
        new = read(d)
        if new is None:
            continue
        old = docs.get(d)
        old_hashes = old["lines"] if old else ([digest(l)[:16] for l in baseline(d)] if baseline(d) else None)
        done = work.discover(d, changed_lines(old_hashes, [digest(l)[:16] for l in new]))
        if done:
            docs[d] = fingerprint(new, "done")
        else:
            docs[d] = {**(old or {"sha256": None, "lines": old_hashes}), "discovery": "pending"}
            res.wait(d, "discovery pending")
    for d, state in anchoring.items():
        docs.setdefault(d, {"sha256": None, "lines": None, "discovery": "done"})["anchoring"] = state

    check(graph, plan, set(work.added), before, res.merged, work.outcomes)

    # Anchors for every semantic node and edge of the docs anchored this run.
    evidence = store.setdefault("evidence", {})
    redo = set(anchoring) | work.deleted
    for k in [k for k, a in evidence.items() if not a or a["file"] in redo
              or (k.startswith("node:") and k[5:] not in work.nodes)]:
        del evidence[k]
    for d in sorted(set(anchoring)):
        lines = read(d)
        for n in work.by_file.get(d, []):
            if not is_ast(n) and (a := make_anchor(d, lines, spans(n.get("source_location")))):
                evidence[f"node:{n['id']}"] = a
        for e in links(graph):
            if e.get("source_file") == d and not is_ast(e) and (a := make_anchor(d, lines, spans(e.get("source_location")))):
                evidence[edge_key(e)] = a

    # Anchors for every tracked relationship: the old evidence for the unverified ones, the
    # stored one while its files are untouched, else the working tree's.
    nodes = {n["id"]: n for n in graph["nodes"]}
    old = store.get("relationships", {})
    rels = {}
    for key, (kind, item) in sorted(tracked(graph).items()):
        if key in work.store_records:
            rels[key] = work.store_records[key]
        elif key in old and key not in work.added and not files_of(old[key]) & touched:
            rels[key] = old[key]
        elif (item.get("_reconcile") or {}).get("status") == "unverified" and key in old:
            rels[key] = old[key]
        elif {n.get("source_file") for n in ends_of(kind, item, nodes).values()} & set(unsynced):
            rels[key] = record(kind, item, nodes, baseline)
        else:
            rels[key] = record(kind, item, nodes, read)
        # the status is kept in the store too; a mark the graph lost (a full rebuild) comes back
        mark = cautious(item.get("_reconcile"), (old.get(key) or {}).get("mark"))
        if mark and item.get("_reconcile") != mark:
            item["_reconcile"] = mark
        rels[key] = {**rels[key], "mark": mark}
    store["relationships"] = rels
    store["schema"] = SCHEMA

    new_store = json.dumps(store, ensure_ascii=False, indent=1, sort_keys=True)
    new_graph = json.dumps(graph, ensure_ascii=False)
    store_path = out / STORE
    if not store_path.is_file() or store_path.read_text(encoding="utf-8") != new_store:
        write_atomic(store_path, new_store)
    if new_graph != text:
        write_atomic(path, new_graph)
        res.written = True
    return res
