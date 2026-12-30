"""D124 P1, preparation only (design 2.7, 3, 3.2; his answers 2026-12-22): the story dossier.

Two of the four agreed parts live here: (1) the dossier's schema with its mechanical checks and
(3) source provenance: copies found by code, independent groups, the corroboration level of a
claim. Nothing here calls a model or the network, no stage of the production run imports it, and v1
is unchanged. What a word MEANS (who relies on whom, is this a motive) is given to this module as
data by the later AI step, and so is WHO a name is (identity.py: ids, never letters); this module only
checks structure, that quoted sentences are really in the sources, what differs (quote_diff.py), and
the fixed rules. Specification: docs/P1_IDENTITY_AND_QUOTES.md.

A dossier is plain JSON. Texts are passed apart: {sid: full article text}; only their hash is kept
in the dossier (decision 20: citations, not full articles).
"""
from __future__ import annotations

import difflib
import hashlib
import re

import quote_diff
from final_read import EVIDENCE_MATCH
from script import QSTOP, _toks, quote_match

TYPES = ("FACT", "REPORTED", "INFERENCE", "POSSIBILITY")
RELATIONS = ("DIRECT", "ATTRIBUTED", "CONTEXT")
SOURCE_KINDS = ("article", "wiki", "stats", "archive", "official")
ORIGINS = ("ORIGINAL", "DERIVED", "SYNDICATED", "UNKNOWN")
LEVELS = ("OFFICIAL", "CORROBORATED", "SINGLE", "DISPUTED", "NONE")
ENTITY_KINDS = ("PERSON", "OUTLET", "ORGANISATION")
ROLES = ("player", "coach", "executive", "media", "family", "other")

# part -> {field: type}; every field is required, None only where the type says so
STR, LIST, DICT, BOOL = (str,), (list,), (dict,), (bool,)
OPT = (str, type(None))
PARTS = {"story": DICT, "entities": LIST, "sources": LIST, "evidence": LIST, "timeline": LIST, "background": LIST,
         "conflicts": LIST, "gaps": LIST, "analysis": DICT, "original_value": STR, "angles": LIST,
         "audience_value": STR, "promise_boundaries": DICT, "ethics": LIST, "signature": DICT}
FIELDS = {
    "story": {"title": STR, "kind": STR, "people": LIST, "formats": LIST},
    "people": {"name": STR, "role": STR, "name_id": OPT},
    # who is who (identity.py): the AI's decision; every "<field>_id" below names one of these, None = not
    # settled. names = every form the dossier uses for it; maybe = the ids it may be the same as.
    "entities": {"id": STR, "kind": STR, "names": LIST, "why": STR, "maybe": LIST},
    "sources": {"sid": STR, "url": STR, "publisher": STR, "tier": (int,), "date": OPT, "kind": STR,
                "text_sha256": STR, "origin": STR, "reporter": OPT, "relies_on": LIST,
                "publisher_id": OPT, "reporter_id": OPT},
    "relies_on": {"sid": OPT, "outlet": OPT, "reporter": OPT, "sentence": STR, "outlet_id": OPT, "reporter_id": OPT},
    "evidence": {"eid": STR, "claim": STR, "type": STR, "relation": OPT, "speaker": OPT, "reporter": OPT,
                 "motive_of": OPT, "official": BOOL, "quotes": LIST, "premises": LIST, "date": OPT,
                 "qualifiers": LIST, "speaker_id": OPT, "reporter_id": OPT, "motive_of_id": OPT},
    "quotes": {"sid": STR, "text": STR},
    "timeline": {"date": STR, "event": STR, "eids": LIST},
    "background": {"text": STR, "eids": LIST},
    # resolved_by: the claim that settled it and why; None while it is open
    "conflicts": {"a": DICT, "b": DICT, "open": BOOL, "resolved_by": (dict, type(None))},
    "resolved_by": {"eid": STR, "why": STR},
    "conflict side": {"claim": STR, "eids": LIST},
    "gaps": {"gid": STR, "question": STR, "why": STR},
    "analysis": {"thesis": STR, "steps": LIST, "alternatives": LIST, "counter": STR, "next": STR},
    "steps": {"text": STR, "eids": LIST},
    "alternatives": {"text": STR, "support": STR, "weakness": STR},
    "angles": {"emotion": STR, "shock": STR, "eids": LIST, "risk": STR},
    "promise_boundaries": {"may_claim": LIST, "must_hedge": LIST, "must_not_claim": LIST},
    "promise": {"text": STR, "eids": LIST, "gids": LIST},
    "signature": {"angle": STR, "structure": STR, "emotion": STR, "thesis": STR},
}


def text_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


# ---------- how a source was read (stage 2; source_reader.py makes the record, never the AI) ----------

# the stricter first. NO_CUT_FOUND: no sign of a cut was found. No status says that the article is whole.
READ = ("FAILED", "PARTIAL", "UNPROVEN", "NO_CUT_FOUND")
READING = {"status": STR, "reasons": LIST, "marks": LIST, "chars": (int,), "text_sha256": OPT, "read_at": STR,
           "revision": (int, type(None))}
READ_CODES = {
    "FAILED": {"LINK_REFUSED", "LINK_NOT_DECODED", "NO_ANSWER", "BAD_STATUS", "TRANSFER_CUT", "BODY_UNFINISHED", "BODY_DAMAGED",
               "ENCODING_NOT_SUPPORTED", "TOO_LARGE", "NO_TEXT", "PARSER_FAILED", "WORKER_FAILED", "API_ERROR", "OTHER_REVISION",
               "ROBOTS", "ROBOTS_NO_ROOM", "ROBOTS_UNKNOWN", "PAGE_TOO_HEAVY", "NO_ROOM"},          # forbidden there; not asked, for there was no room to ask for its bans or to keep them; PAGE_TOO_HEAVY: reading it took more memory or time
# than a page may; NO_ROOM: too many readings at one time, or no memory left; NO_TEXT: the page was read and holds no article; PARSER_FAILED: the library fell over
# this page; WORKER_FAILED: the process that reads pages fell or broke its word, which says nothing of the page; ROBOTS_UNKNOWN only in records older than D127's final wording
    "PARTIAL": {"PUBLISHER_SAYS_LOCKED", "BODY_END_MISSING"},
    "UNPROVEN": {"TRANSFER_END_UNPROVEN", "BODY_SENTENCE_MISSING"},
    "NO_CUT_FOUND": set(),
}
READ_MARKS = {"HTML_END_SEEN", "ROBOTS_NOT_READ"}


def reading_problem(r, text: str | None) -> str | None:
    """None = a whole record that fits this text. Only fixed codes may stand in it, so no text can hide there."""
    if (not isinstance(r, dict) or set(r) != set(READING)
            or any(not isinstance(r[f], t) or isinstance(r[f], bool) for f, t in READING.items())
            or not all(isinstance(x, str) for x in r["reasons"] + r["marks"])):
        return "a record of a wrong form"
    why = set(r["reasons"])
    if r["status"] not in READ or not set(r["marks"]) <= READ_MARKS or not re.fullmatch(r"[\dT:+-]{1,40}", r["read_at"]):
        return "an unknown value"
    # the status is the strictest its reasons name: neither can be changed alone
    if r["status"] != next((s for s in READ if READ_CODES[s] & why), "NO_CUT_FOUND") or not why <= set().union(*READ_CODES.values()):
        return "the status is not the one its reasons give"
    if r["status"] == "FAILED":
        return "a text beside FAILED" if text or r["text_sha256"] or r["chars"] else None
    if not isinstance(text, str) or not text.strip():
        return "no text"
    return None if (r["text_sha256"], r["chars"]) == (text_hash(text), len(text)) else "another text"


def standing(d: dict, readings: dict[str, dict]) -> dict:
    """The dossier without the quotes from a PARTIAL source (his decision 2026-12-22): such a source carries no claim, no
    angle and no side of TWO_VERSIONS, and is no second confirmation. What it disputes stays: it may raise a doubt,
    never settle one, because the claim that would settle it has lost its quote here."""
    out = {s for s, r in readings.items() if r["status"] == "PARTIAL"}
    return {**d, "evidence": [{**e, "quotes": [q for q in e["quotes"] if q["sid"] not in out]} for e in d["evidence"]]}


def _fields(name: str, item, where: str, out: list) -> bool:
    """The item is an object with exactly the schema's fields, each of its type. bool is not an int."""
    if not isinstance(item, dict):
        out.append(("schema", where, "not an object"))
        return False
    want, ok = FIELDS[name], True
    for f in sorted(set(want) - set(item)):
        out.append(("schema", f"{where}.{f}", "missing"))
        ok = False
    for f in sorted(set(item) - set(want)):
        out.append(("schema", f"{where}.{f}", "not in the schema"))
        ok = False
    for f, types in want.items():
        if f in item and (not isinstance(item[f], types) or (isinstance(item[f], bool) and bool not in types)):
            out.append(("schema", f"{where}.{f}", f"wrong type {type(item[f]).__name__}"))
            ok = False
    return ok


def _items(name: str, items: list, where: str, out: list) -> bool:
    return all([_fields(name, x, f"{where}[{i}]", out) for i, x in enumerate(items)])


def schema_problems(d) -> list[tuple[str, str, str]]:
    """Structure only. Empty = every later check can read the dossier safely."""
    out: list = []
    if not isinstance(d, dict):
        return [("schema", "dossier", "not an object")]
    for p in sorted(set(PARTS) - set(d)):
        out.append(("schema", p, "missing part"))
    for p in sorted(set(d) - set(PARTS)):
        out.append(("schema", p, "not in the schema"))
    for p, types in PARTS.items():
        if p in d and not isinstance(d[p], types):
            out.append(("schema", p, f"wrong type {type(d[p]).__name__}"))
    if out:
        return out
    if _fields("story", d["story"], "story", out) and _items("people", d["story"]["people"], "story.people", out):
        out += [("schema", f"story.people[{i}].role", f"unknown role {p['role']}")
                for i, p in enumerate(d["story"]["people"]) if p["role"] not in ROLES]
    if _items("entities", d["entities"], "entities", out):
        out += [("schema", f"entities[{i}].kind", f"unknown value {e['kind']}")
                for i, e in enumerate(d["entities"]) if e["kind"] not in ENTITY_KINDS]
        out += [("schema", f"entities[{i}].{f}", "only texts") for i, e in enumerate(d["entities"])
                for f in ("names", "maybe") if not all(isinstance(x, str) for x in e[f])]
    if _items("sources", d["sources"], "sources", out):
        for i, s in enumerate(d["sources"]):
            _items("relies_on", s["relies_on"], f"sources[{i}].relies_on", out)
            for f, allowed in (("kind", SOURCE_KINDS), ("origin", ORIGINS)):
                if s[f] not in allowed:
                    out.append(("schema", f"sources[{i}].{f}", f"unknown value {s[f]}"))
    if _items("evidence", d["evidence"], "evidence", out):
        for i, e in enumerate(d["evidence"]):
            _items("quotes", e["quotes"], f"evidence[{i}].quotes", out)
            if e["type"] not in TYPES:
                out.append(("schema", f"evidence[{i}].type", f"unknown value {e['type']}"))
            if e["relation"] is not None and e["relation"] not in RELATIONS:
                out.append(("schema", f"evidence[{i}].relation", f"unknown value {e['relation']}"))
    for p in ("timeline", "background", "gaps", "angles"):
        _items(p, d[p], p, out)
    if _items("conflicts", d["conflicts"], "conflicts", out):
        for i, c in enumerate(d["conflicts"]):
            _fields("conflict side", c["a"], f"conflicts[{i}].a", out)
            _fields("conflict side", c["b"], f"conflicts[{i}].b", out)
            if c["resolved_by"] is not None:
                _fields("resolved_by", c["resolved_by"], f"conflicts[{i}].resolved_by", out)
    if _fields("analysis", d["analysis"], "analysis", out):
        _items("steps", d["analysis"]["steps"], "analysis.steps", out)
        _items("alternatives", d["analysis"]["alternatives"], "analysis.alternatives", out)
    if _fields("promise_boundaries", d["promise_boundaries"], "promise_boundaries", out):
        for k in FIELDS["promise_boundaries"]:
            _items("promise", d["promise_boundaries"][k], f"promise_boundaries.{k}", out)
    _fields("signature", d["signature"], "signature", out)
    return out


# ---------- (3) provenance: copies, independent roots, the level of a claim ----------

def shingles(text: str, k: int = 8) -> set:
    w = _toks(text or "")
    return {" ".join(w[i:i + k]) for i in range(len(w) - k + 1)}


def overlap(a: str, b: str) -> float:
    """Jaccard overlap of the two texts' 8-word runs (the P0 draft's measure), 0-1."""
    x, y = shingles(a), shingles(b)
    return len(x & y) / len(x | y) if x and y else 0.0


# His answer 2026-12-22 (1): only a STARTING technical threshold, given by the caller when another is
# wanted; not a confirmed final rule (no kept Short holds a real copy to confirm it on).
COPY_CUT = 0.5
CONTEXT = ("SAME", "DIFFERENT", "DOUBTFUL")


def copies(texts: dict[str, str], cut: float = COPY_CUT) -> list[tuple[str, str, float]]:
    """Pairs of sources whose texts overlap by `cut` or more: CANDIDATES for "the same article"
    (design 2.7), never a merge by themselves. settle() needs the context check's answer."""
    if not 0 < cut <= 1:
        raise ValueError("cut must be above 0 and at most 1")
    sids, sh = sorted(texts), {s: shingles(t) for s, t in texts.items()}
    out = []
    for i, a in enumerate(sids):
        for b in sids[i + 1:]:
            if sh[a] and sh[b]:
                j = len(sh[a] & sh[b]) / len(sh[a] | sh[b])
                if j >= cut:
                    out.append((a, b, round(j, 4)))
    return out


def settle(pairs: list[tuple[str, str, float]], context: dict | None = None) -> list[tuple[str, str, str]]:
    """(a, b, verdict) per candidate pair. context = {(a, b): SAME / DIFFERENT / DOUBTFUL}, what the
    context check found. Only SAME merges the two articles; DIFFERENT leaves both whole; DOUBTFUL, or
    no answer yet, merges nothing either (his answer 1), but until it is settled the two are not two
    independent confirmations (his answer 3)."""
    said = {}
    for (a, b), v in (context or {}).items():
        if v not in CONTEXT:
            raise ValueError(f"unknown context verdict {v!r}")
        key = tuple(sorted((a, b)))
        said[key] = v if said.get(key, v) == v else "DOUBTFUL"      # two different answers = no answer
    return [(a, b, said.get(tuple(sorted((a, b))), "DOUBTFUL")) for a, b, _ in pairs]


# (field, its id field, the kinds of entity that may stand there), per record; mentions() walks them all
NAMED = {
    "people": (("name", "name_id", ("PERSON",)),),
    "sources": (("publisher", "publisher_id", ("OUTLET", "ORGANISATION")), ("reporter", "reporter_id", ("PERSON",))),
    "relies_on": (("outlet", "outlet_id", ("OUTLET", "ORGANISATION")), ("reporter", "reporter_id", ("PERSON",))),
    "evidence": (("speaker", "speaker_id", ("PERSON", "ORGANISATION")), ("reporter", "reporter_id", ("PERSON",)),
                 ("motive_of", "motive_of_id", ("PERSON", "ORGANISATION"))),
}
UNSETTLED = "?"         # a name is given, but nobody has settled whose it is


def mentions(d: dict) -> list[tuple[str, dict, str, str, tuple]]:
    """Every place that names somebody: (where, the record, name field, id field, allowed kinds)."""
    rows = [(f"person {i}", p, "people") for i, p in enumerate(d["story"]["people"])]
    for s in d["sources"]:
        rows.append((f"source {s['sid']}", s, "sources"))
        rows += [(f"source {s['sid']} relies_on {i}", r, "relies_on") for i, r in enumerate(s["relies_on"])]
    rows += [(f"evidence {e['eid']}", e, "evidence") for e in d["evidence"]]
    return [(f"{w} {f}", rec, f, idf, kinds) for w, rec, k in rows for f, idf, kinds in NAMED[k] if rec[f]]


def _who(rec: dict, field: str, ents: dict[str, dict]) -> str:
    """The id the AI gave; "" = nobody is named; UNSETTLED = named, but whose name it is stays open (no id, or one
    that does not hold this name). Two names' letters never decide who is who (his answer 2026-12-22, question 2)."""
    if not rec[field]:
        return ""
    e = ents.get(rec[field + "_id"])
    return e["id"] if e and rec[field] in e["names"] else UNSETTLED


def alike(d: dict) -> set[frozenset]:
    """The pairs of ids that are not surely two: the AI says "maybe the same", or both carry one name."""
    out = {frozenset((e["id"], m)) for e in d["entities"] for m in e["maybe"]}
    ents = [(e["id"], e["kind"], {" ".join(n.split()).casefold() for n in e["names"]}) for e in d["entities"]]
    return out | {frozenset((a, b)) for a, ka, na in ents for b, kb, nb in ents if a != b and ka == kb and na & nb}


def _same_root(a: tuple, b: tuple, maybe: set = frozenset()) -> bool:
    """Two original reports (outlet id, reporter id) count as different ONLY when it is certain: different
    outlets and not the same reporter, or (an outlet unknown) two different known reporters. "Per Shams" and
    "per ESPN" may be one report, so they are one. An unsettled identity is never certain. The safe side of
    "SINGLE never becomes CORROBORATED"."""
    def one(x, y):
        return x == y or UNSETTLED in (x, y) or frozenset((x, y)) in maybe

    (oa, ra), (ob, rb) = a, b
    if ra and rb and one(ra, rb):
        return True
    if oa and ob:
        return one(oa, ob)
    return not (ra and rb)


def roots(d: dict, copied: list[tuple[str, str, str]] = ()) -> tuple[dict[str, set], list, set]:
    """(sid -> the original reports (outlet id, reporter id) it stands on, pairs of reports that are one
    text, the ids that may be one). ORIGINAL: itself. DERIVED, SYNDICATED: what it relies on, a chain followed
    to its end; a circle gives nothing. UNKNOWN: none, so it can never add corroboration. A pair of
    settle() that is not DIFFERENT links the reports of both, whatever origin was written on them."""
    src, ents = {s["sid"]: s for s in d["sources"]}, {e["id"]: e for e in d["entities"]}

    def walk(sid: str, seen: frozenset) -> set:
        s = src.get(sid)
        if s is None or sid in seen or s["origin"] == "UNKNOWN":
            return set()
        if s["origin"] == "ORIGINAL":
            return {(_who(s, "publisher", ents), _who(s, "reporter", ents))}
        got = set()
        for r in s["relies_on"]:
            if r["sid"] is not None:
                got |= walk(r["sid"], seen | {sid})
            elif r["outlet"] or r["reporter"]:
                got.add((_who(r, "outlet", ents), _who(r, "reporter", ents)))
        return got

    rm = {sid: walk(sid, frozenset()) for sid in src}
    links = [(x, y) for a, b, v in copied if v != "DIFFERENT" for x in sorted(rm.get(a, ())) for y in sorted(rm.get(b, ())) if x != y]
    return rm, links, alike(d)


def independent(rs, links=(), maybe=frozenset()) -> int:
    """The number of original reports that are SURELY different: the largest set in which every two
    differ for certain. A report named only by its reporter or only by its outlet, or joined to
    another by a copied text, never adds one."""
    def one(a, b):
        def same(x, y):
            return _same_root(x, y, maybe)
        return same(a, b) or any((same(a, x) and same(b, y)) or (same(a, y) and same(b, x)) for x, y in links)

    def most(left: list) -> int:
        if not left:
            return 0
        first, rest = left[0], left[1:]
        apart = [r for r in rest if not one(first, r)]
        with_first = 1 + most(apart)
        return with_first if len(apart) == len(rest) else max(with_first, most(rest))

    return most(sorted(set(rs)))


def level(d: dict, eid: str, prov: tuple[dict[str, set], list, set]) -> str:
    """Corroboration of one claim (decision 16). Copies never raise it."""
    if any(c["open"] and eid in c["a"]["eids"] + c["b"]["eids"] for c in d["conflicts"]):
        return "DISPUTED"
    return _alone(d, eid, prov)


def side_level(d: dict, eids, prov: tuple[dict[str, set], list, set]) -> str:
    """The best level one side of a conflict reaches by itself, the conflict not counted. Give it usable
    claims only."""
    return min((_alone(d, x, prov) for x in eids), key=LEVELS.index, default="NONE")


def _alone(d: dict, eid: str, prov: tuple[dict[str, set], list, set]) -> str:
    ev = {e["eid"]: e for e in d["evidence"]}
    e = ev[eid]
    kinds = {s["sid"]: s["kind"] for s in d["sources"]}
    sids = {q["sid"] for q in e["quotes"]}
    if e["official"] and sids and (any(kinds.get(s) in ("official", "stats") for s in sids)
                                   or (e["relation"] == "DIRECT" and e["speaker"])):
        return "OFFICIAL"
    n = independent((r for s in sids for r in prov[0].get(s, ())), prov[1], prov[2])
    return "CORROBORATED" if n >= 2 else "SINGLE" if sids else "NONE"


def _merged(sids: list, same: list) -> int:
    """The number of articles once the pairs settled as the same article count once."""
    group = {s: {s} for s in sids}
    for a, b in same:
        both = group[a] | group[b]
        for s in both:
            group[s] = both
    return len({min(g) for g in group.values()})


def corroboration_table(d: dict, copied=()) -> list[dict]:
    """Design 3.2: per claim how many articles (a pair settled as SAME is one article), how many
    independent groups, the pairs still in doubt, the level."""
    prov = roots(d, copied)
    out = []
    for e in d["evidence"]:
        sids = sorted({q["sid"] for q in e["quotes"]})
        rs = {r for s in sids for r in prov[0].get(s, ())}
        same = [(a, b) for a, b, v in copied if v == "SAME" and a in sids and b in sids]
        doubt = [(a, b) for a, b, v in copied if v == "DOUBTFUL" and a in sids and b in sids]
        out.append({"eid": e["eid"], "type": e["type"], "articles": _merged(sids, same), "in_doubt": doubt,
                    "groups": independent(rs, prov[1], prov[2]),
                    "originals": sorted(rs), "level": level(d, e["eid"], prov)})
    return out


# ---------- (1) the mechanical checks ----------

def in_text(sentence: str, text: str) -> bool:
    """The sentence's PLACE is in the text (0.85 of its words, final_read's rule). Never a proof that the quote
    is right: a dropped "not" still matches fully; quote_differences() shows what differs."""
    q, words = _toks(sentence), _toks(text)
    if len(q) < 2:
        return False
    if f" {' '.join(q)} " in f" {' '.join(words)} ":
        return True
    return quote_match(sentence, words) >= EVIDENCE_MATCH or _match_from(q, words, STARTS) >= EVIDENCE_MATCH


STARTS = 300        # script.quote_match looks at the first 300 places only: enough for a text cut at 6000 signs


def _match_from(q: list[str], words: list[str], first: int) -> float:
    """script.quote_match's own measure at the places it never reaches in a long text (stage 2, problem 14). The 0.85 rule is
    the same; a test holds the two measures equal from the first place on."""
    rare = {w for w in q if len(w) > 3 and w not in QSTOP} or set(q)
    best = 0.0
    for i in [i for i, w in enumerate(words) if w in rare][first:]:
        m = difflib.SequenceMatcher(None, q, words[max(0, i - len(q) - 4): i + len(q) + 4], autojunk=False)
        best = max(best, sum(b.size for b in m.get_matching_blocks()) / len(q))
        if best >= 0.999:
            break
    return best


def quote_differences(d: dict, texts: dict[str, str]) -> list[dict]:
    """Every difference between a quoted sentence and its source, each with an id of its own
    ("<eid>.<quote>.<n>") for the auditor's answer (his answer 2026-12-22, question 3)."""
    out = []
    for e in d["evidence"]:
        for i, q in enumerate(e["quotes"], 1):
            if in_text(q["text"], texts.get(q["sid"], "")):
                out += [{"id": f"{e['eid']}.{i}.{x['n']}", "eid": e["eid"], "sid": q["sid"], **x}
                        for x in quote_diff.compare(q["text"], texts[q["sid"]])["differences"]]
    return out


def _circular(ev: dict) -> list[str]:
    bad = []
    for start in ev:
        todo, seen = list(ev[start]["premises"]), set()
        while todo:
            x = todo.pop()
            if x == start:
                bad.append(start)
                break
            if x in ev and x not in seen:
                seen.add(x)
                todo += ev[x]["premises"]
    return bad


def check(d, texts: dict[str, str], context: dict | None = None, cut: float = COPY_CUT) -> list[tuple[str, str, str]]:
    """Every mechanical problem as (code, where, detail); [] = the dossier is sound mechanically.
    It never says whether a sentence MEANS what the claim says. The differences between a quote and its source are
    open QUESTIONS, not mechanical problems: quote_differences() lists them all, and nobody's answer can
    take one off that list (P1_MEASUREMENT, 2026-12-22: the auditor has no way in here)."""
    out = schema_problems(d)
    if out:
        return out
    # ids
    for part, key in (("sources", "sid"), ("evidence", "eid"), ("gaps", "gid")):
        ids = [x[key] for x in d[part]]
        out += [("id", part, f"empty or repeated {key} {i!r}") for i in sorted(set(ids)) if not i.strip() or ids.count(i) > 1]
    ents = {e["id"]: e for e in d["entities"]}
    ids = [e["id"] for e in d["entities"]]
    out += [("id", "entities", f"empty or repeated id {i!r}") for i in sorted(set(ids))
            if not i.strip() or i == UNSETTLED or ids.count(i) > 1]
    for e in d["entities"]:
        if not e["names"] or not e["why"].strip():
            out.append(("identity", f"entity {e['id']}", "no names, or no reason"))
        out += [("identity", f"entity {e['id']}", f"maybe the same as an unknown {m}") for m in e["maybe"]
                if m not in ents or m == e["id"]]
    for w, rec, f, idf, kinds in mentions(d):
        e = ents.get(rec[idf])
        if rec[idf] is not None and (e is None or e["kind"] not in kinds or rec[f] not in e["names"]):
            out.append(("identity", w, f"{rec[idf]} is unknown, of a wrong kind, or does not list {rec[f]!r}"))
    sids = {s["sid"] for s in d["sources"]}
    ev = {e["eid"]: e for e in d["evidence"]}
    gids = {g["gid"] for g in d["gaps"]}

    def refs(eids, where, need=1):
        for x in eids:
            if x not in ev:
                out.append(("eid", where, f"unknown {x}"))
        if len(set(x for x in eids if isinstance(x, str))) < need:
            out.append(("eid", where, f"needs {need} evidence id(s)"))

    def own_words(e):
        """The speaker is the person whose motive it is: one settled id, never two names that look alike."""
        return _who(e, "speaker", ents) == _who(e, "motive_of", ents) not in ("", UNSETTLED)

    # sources: really fetched, the text is the one hashed, provenance sentences are real
    for s in d["sources"]:
        w = f"source {s['sid']}"
        if s["sid"] not in texts:
            out.append(("source", w, "no fetched text"))
        elif text_hash(texts[s["sid"]]) != s["text_sha256"]:
            out.append(("source", w, "the text is not the one the hash names"))
        if s["origin"] in ("DERIVED", "SYNDICATED") and not s["relies_on"]:
            out.append(("provenance", w, f"{s['origin']} without what it relies on"))
        if s["origin"] == "ORIGINAL" and s["relies_on"]:
            out.append(("provenance", w, "ORIGINAL cannot rely on another report"))
        for r in s["relies_on"]:
            if r["sid"] is None and not r["outlet"] and not r["reporter"]:
                out.append(("provenance", w, "relies on nobody named"))
            if r["sid"] is not None and (r["sid"] not in sids or r["sid"] == s["sid"]):
                out.append(("provenance", w, f"relies on an unknown source {r['sid']}"))
            if not in_text(r["sentence"], texts.get(s["sid"], "")):
                out.append(("provenance", w, "its sentence is not in this source"))
            elif not quote_diff.exact(r["sentence"], texts[s["sid"]]):
                out.append(("provenance", w, "its sentence is not word for word in this source"))
    # evidence (the candidate copies are always looked for here, never left to the caller to remember)
    prov = roots(d, settle(copies({k: t for k, t in texts.items() if k in sids}, cut), context))
    for e in d["evidence"]:
        w, t = f"evidence {e['eid']}", e["type"]
        if not e["claim"].strip():
            out.append(("evidence", w, "empty claim"))
        for q in e["quotes"]:
            if q["sid"] not in sids:
                out.append(("quote", w, f"unknown source {q['sid']}"))
            elif not in_text(q["text"], texts.get(q["sid"], "")):
                out.append(("quote", w, f"the sentence is not in {q['sid']}"))
        if t in ("FACT", "REPORTED"):
            if not e["quotes"]:
                out.append(("evidence", w, f"{t} needs a sentence from a source"))
            if e["relation"] is None:
                out.append(("evidence", w, f"{t} needs its relation"))
            if e["premises"]:
                out.append(("evidence", w, f"{t} stands on sources, not on premises"))
        if t == "FACT":
            lv = level(d, e["eid"], prov)
            if lv not in ("OFFICIAL", "CORROBORATED"):
                out.append(("level", w, f"FACT needs OFFICIAL or CORROBORATED, this is {lv}"))
            if e["motive_of"] and not (e["relation"] == "DIRECT" and own_words(e)):
                out.append(("motive", w, "a motive is a FACT only in the person's own words"))
        if t == "REPORTED":
            pubs = [s["publisher"] for s in d["sources"] if s["sid"] in {q["sid"] for q in e["quotes"]}]
            if not (e["speaker"] or e["reporter"] or any(p.strip() for p in pubs)):
                out.append(("evidence", w, "REPORTED needs a named source"))
            if e["motive_of"] and not own_words(e):
                out.append(("motive", w, "a motive told by others is INFERENCE or POSSIBILITY"))
        if t in ("INFERENCE", "POSSIBILITY"):
            refs(e["premises"], w, 2 if t == "INFERENCE" else 1)
    out += [("circular", f"evidence {x}", "it is its own premise") for x in _circular(ev)]
    # everything that must point to evidence
    for i, x in enumerate(d["timeline"]):
        refs(x["eids"], f"timeline[{i}]")
    for i, x in enumerate(d["background"]):
        refs(x["eids"], f"background[{i}]")
    for i, c in enumerate(d["conflicts"]):
        refs(c["a"]["eids"], f"conflicts[{i}].a")
        refs(c["b"]["eids"], f"conflicts[{i}].b")
        by, w = c["resolved_by"], f"conflicts[{i}].resolved_by"
        if c["open"] != (by is None):
            out.append(("conflict", w, "an open conflict has nothing here, a settled one names what settled it"))
        if by is not None:
            refs([by["eid"]], w)
            if not by["why"].strip():
                out.append(("conflict", w, "no reason"))
    for i, x in enumerate(d["analysis"]["steps"]):
        refs(x["eids"], f"analysis.steps[{i}]")
    if not d["original_value"].strip():
        out.append(("original_value", "original_value", "empty: no story without original value (decision 6)"))
    if not 2 <= len(d["angles"]) <= 4:
        out.append(("angles", "angles", f"{len(d['angles'])} angles, 2-4 wanted"))
    for i, x in enumerate(d["angles"]):
        refs(x["eids"], f"angles[{i}]")
    for k, items in d["promise_boundaries"].items():
        for i, p in enumerate(items):
            w = f"promise_boundaries.{k}[{i}]"
            out += [("eid", w, f"unknown {x}") for x in p["eids"] if x not in ev]
            out += [("gap", w, f"unknown {x}") for x in p["gids"] if x not in gids]
            if not p["eids"] and not p["gids"]:
                out.append(("promise", w, "tied to no evidence and no gap"))
            if k == "may_claim" and p["gids"]:
                out.append(("promise", w, "an unanswered question can never be promised"))
    return out


def foundation(d: dict, eids) -> set[str]:
    """These claims and every premise they stand on, to the end; an id the dossier does not hold is kept."""
    ev, todo, out = {e["eid"]: e for e in d["evidence"]}, list(eids), set()
    while todo:
        x = todo.pop()
        if x not in out:
            out.add(x)
            todo += ev[x]["premises"] if x in ev else []
    return out


def usable(d: dict, problems: list[tuple[str, str, str]]) -> set[str]:
    """The claims something may stand on (his rule 1, 2026-12-22); problems = check()'s own list. A claim falls
    with a mechanical problem of its own, of a source it quotes or of a report that source repeats, and with any
    of its premises. An open difference in a quote is a question, not a problem: it takes nothing down."""
    def hit(kind: str, x: str) -> bool:
        return any(w == f"{kind} {x}" or w.startswith(f"{kind} {x} ") for _, w, _ in problems)

    eids, sids = [e["eid"] for e in d["evidence"]], [s["sid"] for s in d["sources"]]
    src = {s["sid"]: s for s in d["sources"]}
    bad = {s for s in src if hit("source", s) or sids.count(s) > 1}
    while True:
        more = {s for s in src if s not in bad and any(r["sid"] in bad for r in src[s]["relies_on"])}
        if not more:
            break
        bad |= more
    own = {e["eid"] for e in d["evidence"] if not hit("evidence", e["eid"]) and eids.count(e["eid"]) == 1
           and not any(q["sid"] in bad for q in e["quotes"])}
    return {x for x in own if foundation(d, [x]) <= own}
