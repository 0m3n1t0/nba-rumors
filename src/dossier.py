"""D124 P1, preparation only (design 2.7, 3, 3.2; his answers 2026-12-22): the story dossier.

Two of the four agreed parts live here: (1) the dossier's schema with its mechanical checks and
(3) source provenance: copies found by code, independent groups, the corroboration level of a
claim. Nothing here calls a model or the network, no stage of the production run imports it, and v1
is unchanged. What a word MEANS (who relies on whom, is this a motive) is given to this module as
data by the later AI step; this module only checks structure, that quoted sentences are really in
the sources, and the fixed rules.

A dossier is plain JSON. Texts are passed apart: {sid: full article text}; only their hash is kept
in the dossier (decision 20: citations, not full articles).
"""
from __future__ import annotations

import hashlib

from final_read import EVIDENCE_MATCH
from script import _toks, quote_match

TYPES = ("FACT", "REPORTED", "INFERENCE", "POSSIBILITY")
RELATIONS = ("DIRECT", "ATTRIBUTED", "CONTEXT")
SOURCE_KINDS = ("article", "wiki", "stats", "archive", "official")
ORIGINS = ("ORIGINAL", "DERIVED", "SYNDICATED", "UNKNOWN")
LEVELS = ("OFFICIAL", "CORROBORATED", "SINGLE", "DISPUTED", "NONE")
ROLES = ("player", "coach", "executive", "media", "family", "other")

# part -> {field: type}; every field is required, None only where the type says so
STR, LIST, DICT, BOOL = (str,), (list,), (dict,), (bool,)
OPT = (str, type(None))
PARTS = {"story": DICT, "sources": LIST, "evidence": LIST, "timeline": LIST, "background": LIST,
         "conflicts": LIST, "gaps": LIST, "analysis": DICT, "original_value": STR, "angles": LIST,
         "audience_value": STR, "promise_boundaries": DICT, "ethics": LIST, "signature": DICT}
FIELDS = {
    "story": {"title": STR, "kind": STR, "people": LIST, "formats": LIST},
    "people": {"name": STR, "role": STR},
    "sources": {"sid": STR, "url": STR, "publisher": STR, "tier": (int,), "date": OPT, "kind": STR,
                "text_sha256": STR, "origin": STR, "reporter": OPT, "relies_on": LIST},
    "relies_on": {"sid": OPT, "outlet": OPT, "reporter": OPT, "sentence": STR},
    "evidence": {"eid": STR, "claim": STR, "type": STR, "relation": OPT, "speaker": OPT, "reporter": OPT,
                 "motive_of": OPT, "official": BOOL, "quotes": LIST, "premises": LIST, "date": OPT,
                 "qualifiers": LIST},
    "quotes": {"sid": STR, "text": STR},
    "timeline": {"date": STR, "event": STR, "eids": LIST},
    "background": {"text": STR, "eids": LIST},
    "conflicts": {"a": DICT, "b": DICT, "open": BOOL},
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


def _name(x) -> str:
    return " ".join(_toks(x or ""))


def _same_root(a: tuple, b: tuple) -> bool:
    """Two original reports count as different ONLY when it is certain: different outlets and not the
    same reporter, or (an outlet unknown) two different known reporters. "Per Shams" and "per ESPN"
    may be one report, so they are one. The safe side of "SINGLE never becomes CORROBORATED"."""
    (oa, ra), (ob, rb) = a, b
    if ra and rb and ra == rb:
        return True
    if oa and ob:
        return oa == ob
    return not (ra and rb)


def roots(d: dict, copied: list[tuple[str, str, str]] = ()) -> tuple[dict[str, set], list]:
    """(sid -> the original reports (outlet, reporter) it stands on, pairs of reports that are one
    text). ORIGINAL: itself. DERIVED, SYNDICATED: what it relies on, a chain followed to its end; a
    circle gives nothing. UNKNOWN: none, so it can never add corroboration. A pair of
    settle() that is not DIFFERENT links the reports of both, whatever origin was written on them."""
    src = {s["sid"]: s for s in d["sources"]}

    def walk(sid: str, seen: frozenset) -> set:
        s = src.get(sid)
        if s is None or sid in seen or s["origin"] == "UNKNOWN":
            return set()
        if s["origin"] == "ORIGINAL":
            return {(_name(s["publisher"]), _name(s["reporter"]))}
        got = set()
        for r in s["relies_on"]:
            if r["sid"] is not None:
                got |= walk(r["sid"], seen | {sid})
            elif r["outlet"] or r["reporter"]:
                got.add((_name(r["outlet"]), _name(r["reporter"])))
        return got

    rm = {sid: walk(sid, frozenset()) for sid in src}
    links = [(x, y) for a, b, v in copied if v != "DIFFERENT" for x in sorted(rm.get(a, ())) for y in sorted(rm.get(b, ())) if x != y]
    return rm, links


def independent(rs, links=()) -> int:
    """The number of original reports that are SURELY different: the largest set in which every two
    differ for certain. A report named only by its reporter or only by its outlet, or joined to
    another by a copied text, never adds one."""
    def one(a, b):
        return _same_root(a, b) or any((_same_root(a, x) and _same_root(b, y)) or (_same_root(a, y) and _same_root(b, x))
                                       for x, y in links)

    def most(left: list) -> int:
        if not left:
            return 0
        first, rest = left[0], left[1:]
        apart = [r for r in rest if not one(first, r)]
        with_first = 1 + most(apart)
        return with_first if len(apart) == len(rest) else max(with_first, most(rest))

    return most(sorted(set(rs)))


def level(d: dict, eid: str, prov: tuple[dict[str, set], list]) -> str:
    """Corroboration of one claim (decision 16). Copies never raise it."""
    ev = {e["eid"]: e for e in d["evidence"]}
    e = ev[eid]
    if any(c["open"] and eid in c["a"]["eids"] + c["b"]["eids"] for c in d["conflicts"]):
        return "DISPUTED"
    kinds = {s["sid"]: s["kind"] for s in d["sources"]}
    sids = {q["sid"] for q in e["quotes"]}
    if e["official"] and (any(kinds.get(s) in ("official", "stats") for s in sids)
                          or (e["relation"] == "DIRECT" and e["speaker"])):
        return "OFFICIAL"
    n = independent((r for s in sids for r in prov[0].get(s, ())), prov[1])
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
                    "groups": independent(rs, prov[1]),
                    "originals": sorted(rs), "level": level(d, e["eid"], prov)})
    return out


# ---------- (1) the mechanical checks ----------

def in_text(sentence: str, text: str) -> bool:
    return len(_toks(sentence)) >= 2 and quote_match(sentence, _toks(text)) >= EVIDENCE_MATCH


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
    It never says whether a sentence MEANS what the claim says: that is the auditor's (3.1)."""
    out = schema_problems(d)
    if out:
        return out
    # ids
    for part, key in (("sources", "sid"), ("evidence", "eid"), ("gaps", "gid")):
        ids = [x[key] for x in d[part]]
        out += [("id", part, f"empty or repeated {key} {i!r}") for i in sorted(set(ids)) if not i.strip() or ids.count(i) > 1]
    sids = {s["sid"] for s in d["sources"]}
    ev = {e["eid"]: e for e in d["evidence"]}
    gids = {g["gid"] for g in d["gaps"]}

    def refs(eids, where, need=1):
        for x in eids:
            if x not in ev:
                out.append(("eid", where, f"unknown {x}"))
        if len(set(x for x in eids if isinstance(x, str))) < need:
            out.append(("eid", where, f"needs {need} evidence id(s)"))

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
            if e["motive_of"] and not (e["relation"] == "DIRECT" and _name(e["speaker"]) == _name(e["motive_of"])):
                out.append(("motive", w, "a motive is a FACT only in the person's own words"))
        if t == "REPORTED":
            pubs = [s["publisher"] for s in d["sources"] if s["sid"] in {q["sid"] for q in e["quotes"]}]
            if not (e["speaker"] or e["reporter"] or any(p.strip() for p in pubs)):
                out.append(("evidence", w, "REPORTED needs a named source"))
            if e["motive_of"] and _name(e["speaker"]) != _name(e["motive_of"]):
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
