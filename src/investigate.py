"""D124 P1, preparation only (design 2.1-2.6; decisions 5 and 15; his answers 2026-12-22): the
research executor. The second of the four agreed parts.

The later AI step returns only DATA: typed requests. This module refuses everything that is not an
allowed type with plain parameters, runs the rest within the budget, lets an article be read only
when an earlier search of the same story returned its link, and decides by fixed rules what follows
the completeness checks. It calls no model; no stage of the production run imports it; the outside
world is reached only through `handlers`, given by the caller (google_news below is one).
"""
from __future__ import annotations

import json
import re
import urllib.parse

import dossier

# decision 5 (starting budget) and decision 15 (the one extra round). OPERATIONAL limits only (his
# answer 2026-12-22, 4): reaching one never means the research is complete. Whatever could not run is
# kept (Investigation.stopped) and next_step answers DEFERRED while the research is incomplete.
SEARCHES, ARTICLES, ROUNDS = 8, 12, 2
EXTRA_SEARCHES, EXTRA_ARTICLES, EXTRA_PER_STORY, EXTRA_PER_RUN = 4, 6, 1, 2

# request type -> its parameters (all required; nothing else is accepted). days: a whole number, or
# None = the whole history. Neither the age nor the length of a request is limited (his answer 4: a
# limit may not shut out an important request or the historical context).
REQUESTS = {
    "news_search": ("query", "days"),
    "quote_search": ("phrase", "days"),
    "article_read": ("link",),
    "wiki": ("query",),
    "stats": ("team",),
    "archive": ("person",),
}
SEARCH_TYPES = tuple(t for t in REQUESTS if t != "article_read")
ADDRESS = re.compile(r"://|\bwww\.|\b[\w-]+\.(?:com|net|org|io|gov|edu|co|ru|xyz)\b", re.I)


class Failed(Exception):
    """A handler that could not do its work. args[0] is a fixed code, never an address or a text."""


class Found(list):
    """What a search found, with the marks of how it was asked for (dossier.READ_MARKS)."""

    def __init__(self, items=(), marks=()):
        super().__init__(items)
        self.marks = list(marks)


def _marks(x) -> list[str]:
    """The marks a handler left on its answer or on its failure; only the fixed ones, so no text can hide there."""
    return [m for m in getattr(x, "marks", ()) if m in dossier.READ_MARKS]


def plain(text: str) -> str:
    """The words of a request, with everything that could steer a search engine (quote marks, colons, a
    minus before a word) turned into a space. The request still runs: it is cleaned, not refused."""
    text = re.sub(r"[^\w\s'’.,&$%-]|_", " ", text)
    return " ".join(w for w in (re.sub(r"^[-'’.,&%]+|[-'’,&]+$", "", x) for x in text.split()) if w)


def request_problem(r) -> str | None:
    """Why this request may not run; None = allowed. Only its form and safety, never its size or age."""
    if not isinstance(r, dict) or set(r) != {"type", "params", "question"}:
        return "a request is exactly {type, params, question}"
    if not isinstance(r["type"], str) or r["type"] not in REQUESTS:
        return "unknown type"
    if not isinstance(r["question"], str) or not r["question"].strip():
        return "it answers no question"
    want, p = REQUESTS[r["type"]], r["params"]
    if not isinstance(p, dict) or set(p) != set(want):
        return f"{r['type']} takes exactly {', '.join(want)}"
    for k in want:
        v = p[k]
        if k == "days":
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 1):
                return "days: a whole number from 1, or null for the whole history"
        elif not isinstance(v, str):
            return f"{k}: wrong type"
        elif k != "link" and ADDRESS.search(v):
            return f"{k}: a web address is not a search"
        elif k != "link" and not plain(v):
            return f"{k}: no words"
    return None


def _key(r: dict) -> str:
    return json.dumps([r["type"], r["params"]], sort_keys=True, ensure_ascii=False)


BUDGET_USED = ("article budget used", "search budget used")


class Investigation:
    """One story's research. handlers: {type: function(params) -> list of items, or None / raises on
    failure}; a search item needs "title" and "link"; article_read gives [{"reading": ..., "text": ...}], the
    reader's own record with the text, or the record alone when it FAILED. Texts live in this object only."""

    def __init__(self, handlers: dict, budget: tuple[int, int] = (SEARCHES, ARTICLES),
                 extra_budget: tuple[int, int] = (EXTRA_SEARCHES, EXTRA_ARTICLES)):
        self.handlers = handlers
        self.searches_left, self.articles_left = budget
        self.extra_budget = extra_budget
        self.round, self.extra = 0, 0
        self.links: dict[str, dict] = {}     # link -> the search item that brought it
        self.texts: dict[str, str] = {}      # link -> article text
        self.readings: dict[str, dict] = {}  # link -> how it was read, a link that FAILED as well
        self.items: list[dict] = []
        self.log: list[dict] = []            # every request: ran, refused (why), failed

    def start_round(self, extra: bool = False) -> bool:
        """Rounds 1 and 2, then at most one extra round with its own small budget."""
        if extra:
            if self.round < ROUNDS or self.extra >= EXTRA_PER_STORY:
                return False
            self.extra += 1
            self.searches_left, self.articles_left = self.extra_budget
            return True
        if self.round >= ROUNDS or self.extra:
            return False
        self.round += 1
        return True

    @property
    def stopped(self) -> list[dict]:
        """The requests that only a used-up budget kept from running, and that never ran later."""
        ran = {_key(x["request"]) for x in self.log if x["result"] in ("ran", "failed")}
        out = {}
        for x in self.log:
            if x["why"] in BUDGET_USED and _key(x["request"]) not in ran:
                out.setdefault(_key(x["request"]), x["request"])
        return list(out.values())

    def run(self, requests: list) -> list[dict]:
        """Runs the requests in order; returns this call's log rows. One bad request or one failed
        site never stops the others. A refused request costs nothing, a failed one costs its place."""
        rows = []
        for r in requests if isinstance(requests, list) else [requests]:
            row = {"round": self.round, "extra": bool(self.extra), "request": r, "result": "refused",
                   "why": None, "found": 0, "marks": []}
            rows.append(row)
            row["why"] = "no round is open" if not self.round else request_problem(r)
            if row["why"]:
                continue
            kind, p = r["type"], r["params"]
            if kind == "article_read":
                link = p["link"]
                if link not in self.links:
                    row["why"] = "no earlier search returned this link"
                elif link in self.texts:
                    row["why"] = "already read"
                elif self.articles_left <= 0:
                    row["why"] = BUDGET_USED[0]
            elif self.searches_left <= 0:
                row["why"] = BUDGET_USED[1]
            if not row["why"] and kind not in self.handlers:
                row["why"] = "no handler for this type"
            if row["why"]:
                continue
            if kind == "article_read":
                self.articles_left -= 1
            else:
                self.searches_left -= 1
            try:
                got = self.handlers[kind]({k: plain(v) if isinstance(v, str) and k != "link" else v for k, v in p.items()})
            except Exception as exc:      # one bad site must not stop the story
                row.update(result="failed", why=exc.args[0] if isinstance(exc, Failed) and exc.args else type(exc).__name__,
                           marks=_marks(exc))
                continue
            row["marks"] = _marks(got)
            got = [x for x in got or [] if isinstance(x, dict)]
            if kind == "article_read":
                one = got[0] if len(got) == 1 else {}
                reading, text = one.get("reading"), one.get("text")
                if dossier.reading_problem(reading, text):
                    row.update(result="failed", why="no reading record")
                    continue
                self.readings[p["link"]] = reading
                row["marks"] = list(reading["marks"])
                if reading["status"] == "FAILED":
                    row.update(result="failed", why=reading["reasons"][0])
                    continue
                self.texts[p["link"]] = text
                row.update(result="ran", found=1)
                continue
            for x in ({**x, "marks": list(row["marks"])} for x in got):
                link = x.get("link")
                if isinstance(link, str) and urllib.parse.urlsplit(link).scheme in ("http", "https"):
                    self.links.setdefault(link, x)
                self.items.append({**x, "found_by": kind, "question": r["question"]})
            row.update(result="ran", found=len(got))
        self.log += rows
        return rows


def google_news(params: dict, parse) -> list[dict]:
    """Handler for news_search and quote_search: the last `days` days of Google News headlines, or all
    it has when days is None. `parse` asks for the address (source_reader.news): there is no way to the network from here."""
    import evergreen
    words = f'"{params["phrase"]}"' if "phrase" in params else params["query"]
    url = evergreen.GOOGLE if params["days"] else evergreen.GOOGLE.replace("+when:{days}d", "")
    url = url.format(q=urllib.parse.quote_plus(words), days=params["days"])
    out, seen = [], set()
    feed = parse(url, agent="NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)")
    if not feed.entries and getattr(feed, "bozo", False):
        raise Failed("NO_ANSWER")               # a dead server is not "nothing was written about it"
    for e in feed.entries:
        title, link = (e.get("title") or "").strip(), e.get("link") or ""
        if not title or not link or link in seen:
            continue
        seen.add(link)
        publisher = (e.get("source") or {}).get("title") or (title.rsplit(" - ", 1)[-1] if " - " in title else "Unknown")
        out.append({"title": title.rsplit(" - ", 1)[0].strip() if " - " in title else title, "link": link,
                    "publisher": publisher, "date": e.get("published")})
    return out


# ---------- completeness (2.6): the AI says what things mean, the code counts what is there ----------

STATUS, CHECKS = ("ANSWERED", "PARTIAL", "OPEN"), ("A", "B", "C", "D")
TOUCHES = (*CHECKS, "NONE")
SEMANTIC = "NOT_VALIDATED"          # the semantic half of D: no auditor is validated (7/94 INSUFFICIENT)
NOT_VALIDATED = "AUDIT_NOT_VALIDATED"
T, L, D_ = str, list, dict
PLAN = {"central_question": T, "questions": L, "must_have": L, "requests": L}
QUESTION, POINT = {"id": T, "question": T, "why": T}, {"id": T, "item": T, "why": T}
REVIEW = {"central": D_, "must_have": L, "conflicts": L, "omitted": L, "angle": D_, "requests": L}
CENTRAL = {"status": T, "eids": L, "unanswered": L}
ANSWERED_POINT = {"id": T, "eids": L, "note": T}
FOUND_CONFLICT = {"what": T, "a": T, "b": T, "why": T}
OMITTED = {"source": T, "sentence": T, "why": T, "touches": T}
ANGLE, UNSUPPORTED = {"index": int, "why": T, "unsupported": L}, {"eid": T, "why": T}


def _shape(x, want: dict, may_be_empty: tuple = ()) -> str | None:
    """Exactly these fields, each of its type, no empty text, only texts in a list of ids."""
    if not isinstance(x, dict):
        return "BAD_ANSWER"
    if set(x) - set(want):
        return "UNKNOWN_FIELD"
    if set(want) - set(x) or any(not isinstance(x[f], k) or isinstance(x[f], bool) for f, k in want.items()):
        return "BAD_ANSWER"
    if any(k is str and not x[f].strip() and f not in may_be_empty for f, k in want.items()):
        return "BAD_ANSWER"
    return "BAD_ANSWER" if any(not isinstance(v, str) for f in ("eids", "unanswered") for v in x.get(f, ())) else None


def _rows(rows: list, want: dict, may_be_empty: tuple = ()) -> str | None:
    bad = next((p for p in (_shape(r, want, may_be_empty) for r in rows) if p), None)
    ids = [r["id"] for r in rows] if not bad and "id" in want else []
    return bad or ("BAD_ANSWER" if len(set(ids)) < len(ids) else None)


def points_problem(points) -> str | None:
    """The must-have context points of a plan, or those added to it later."""
    return _rows(points, POINT) if isinstance(points, list) else "BAD_ANSWER"


def plan_problem(plan) -> str | None:
    """The form of the research plan (R1); None = whole. An empty must_have is a whole form, and check B
    is then unmet. Whether the questions are the right ones, the code cannot know."""
    return (_shape(plan, PLAN) or _rows(plan["questions"], QUESTION) or points_problem(plan["must_have"])
            or (None if plan["questions"] else "BAD_ANSWER"))


def review_problem(r, plan: dict, d: dict) -> str | None:
    """The form of the completeness review (R6) against the sealed plan and the dossier; None = whole. A sealed
    point it leaves out is no fault of form: completeness() keeps it unmet."""
    bad = (_shape(r, REVIEW) or _shape(r["central"], CENTRAL) or _rows(r["must_have"], ANSWERED_POINT, ("note",))
           or _rows(r["conflicts"], FOUND_CONFLICT) or _rows(r["omitted"], OMITTED) or _shape(r["angle"], ANGLE)
           or _rows(r["angle"]["unsupported"], UNSUPPORTED))
    if bad:
        return bad
    c = r["central"]
    fine = (c["status"] in STATUS and (c["status"] != "PARTIAL" or any(x.strip() for x in c["unanswered"]))
            and {m["id"] for m in r["must_have"]} <= {m["id"] for m in plan["must_have"]}
            and all(o["touches"] in TOUCHES for o in r["omitted"]) and 0 <= r["angle"]["index"] < len(d["angles"]))
    return None if fine else "BAD_ANSWER"


def completeness(d: dict, problems: list, prov: tuple, plan: dict, review: dict) -> dict:
    """Checks A-D of one dossier: problems = dossier.check(), prov = dossier.roots(). Every claim named is looked up
    in the dossier and counts only when it is usable. The review can keep a check open, never close one: its
    good word has no field that is read. D is only the mechanical half; what the evidence MEANS is nobody's
    validated answer yet (P1_MEASUREMENT), and the auditor has no way in here."""
    known, good = {e["eid"] for e in d["evidence"]}, dossier.usable(d, problems)
    why: dict[str, list] = {k: [] for k in CHECKS}

    def note(check: str, code: str) -> None:
        if code not in why[check]:
            why[check].append(code)

    def stands(check: str, eids, empty: str) -> None:
        if not eids:
            note(check, empty)
        for x in eids:
            if x not in good:
                note(check, "BROKEN_CLAIM" if x in known else "UNKNOWN_CLAIM")

    central, open_points = review["central"], []
    if central["status"] != "ANSWERED" or any(x.strip() for x in central["unanswered"]):
        note("A", "NOT_ANSWERED")
    stands("A", central["eids"], "NO_CLAIM")
    if not plan["must_have"]:
        note("B", "MUST_HAVE_EMPTY")
    said = {m["id"]: m["eids"] for m in review["must_have"]}
    for m in plan["must_have"]:
        eids = said.get(m["id"], [])
        stands("B", eids, "MUST_HAVE_UNMET")
        if not eids or not set(eids) <= good:
            open_points.append(m["item"])

    def touching(base: set) -> list[dict]:
        """The unsettled conflicts on these claims. A side without a real claim cannot show it is elsewhere."""
        out = []
        for c in d["conflicts"]:
            by = c["resolved_by"]
            settled = not c["open"] and by is not None and by["why"].strip() and by["eid"] in good
            sides = (c["a"]["eids"], c["b"]["eids"])
            if not settled and any(set(s) & base or not set(s) & known for s in sides):
                out.append(c)
        return out

    angle = review["angle"]
    base = dossier.foundation(d, d["angles"][angle["index"]]["eids"])
    conflicts = touching(base)
    for c in conflicts:
        note("C", "CONFLICT_OPEN" if c["open"] else "CONFLICT_UNEXPLAINED")
    if review["conflicts"]:
        note("C", "CONFLICT_NOT_IN_DOSSIER")
    stands("D", base, "NO_CLAIM")
    refused = {u["eid"] for u in angle["unsupported"]}
    if refused:
        note("D", "UNSUPPORTED")
    for o in review["omitted"]:
        if o["touches"] != "NONE":
            note(o["touches"], "OMITTED_FACT")

    def confirmed(eids) -> bool:
        return dossier.side_level(d, [x for x in eids if x in good], prov) in ("OFFICIAL", "CORROBORATED")

    def other(i: int) -> bool:
        """Another angle that is confirmed by itself: found here, never told by the caller."""
        b = dossier.foundation(d, d["angles"][i]["eids"])
        return i != angle["index"] and bool(b) and b <= good and not b & refused and not touching(b)

    return {"met": {k: not v for k, v in why.items()}, "unmet": {k: v for k, v in why.items() if v},
            "answered_on": [] if central["status"] == "OPEN" else [x for x in central["eids"] if x in good],
            "two_versions": bool(conflicts) and set(why["C"]) <= {"CONFLICT_OPEN", "CONFLICT_UNEXPLAINED"}
            and all(confirmed(c["a"]["eids"]) and confirmed(c["b"]["eids"]) for c in conflicts),
            "other_angle": any(other(i) for i in range(len(d["angles"]))),
            # everything the research did not confirm, kept apart (his answer 2): it goes to the dossier's gaps
            # and must_not_claim, never into the story as a fact
            "unconfirmed": ([{"check": "A", "what": x} for x in central["unanswered"] if x.strip()]
                            + [{"check": "B", "what": x} for x in open_points]
                            + [{"check": "C", "what": f"{c['a']['claim']} / {c['b']['claim']}"} for c in conflicts]
                            + [{"check": "C", "what": c["what"]} for c in review["conflicts"]]
                            + [{"check": "D", "what": u["why"]} for u in angle["unsupported"]]
                            + [{"check": o["touches"], "what": o["why"]} for o in review["omitted"]])}


def next_step(c: dict, *, gap_requests: int, story_extra: int, run_extra: int, claude_limit: bool, stopped: list = ()) -> dict:
    """c = completeness(). The fixed outcome table of design 2.6 after round 2, or after the extra round, with
    his answers of 2026-12-22. `stopped` = Investigation.stopped. Steps: NEXT, EXTRA_ROUND, NEXT_WITH_LIMITS,
    TWO_VERSIONS, SWITCH_ANGLE, REJECT, DEFERRED (a limit ended the research before it was complete:
    no story is made from it, what is missing is kept). The step is PROVISIONAL and nobody executes it
    ("executable" is False): "research" stays INSUFFICIENT even with all four mechanical checks met, because
    the semantic half of D is NOT_VALIDATED (D124's condition is not weakened, it is not reached)."""
    met = c["met"]
    missing = [k for k, ok in met.items() if not ok]

    def end(step: str, why: str) -> dict:
        return {"provisional_step": step, "executable": False, "why": why, "missing": missing, "unmet": c["unmet"],
                "semantic": SEMANTIC, "research": "INSUFFICIENT", "reasons": [*missing, NOT_VALIDATED],
                "unconfirmed": c["unconfirmed"], "not_run": list(stopped)}

    if not missing:
        return end("NEXT", "all four mechanical checks met")
    if claude_limit:
        return end("DEFERRED", "Claude's limit was reached before the research was complete")
    if story_extra < EXTRA_PER_STORY and (gap_requests > 0 or stopped):
        if run_extra >= EXTRA_PER_RUN:
            return end("DEFERRED", "the run's extra rounds are used and the gaps are still open")
        return end("EXTRA_ROUND", "named requests for the gaps")
    if stopped:
        return end("DEFERRED", "the budget ended with requests that never ran")
    other = "SWITCH_ANGLE" if c["other_angle"] else "REJECT"
    if not c["answered_on"]:
        return end(other, "the central question stays open")
    if not met["D"]:
        return end(other, "the angle's own claims do not carry it")
    if not met["C"]:
        if c["two_versions"]:
            return end("TWO_VERSIONS", "both sides independently confirmed")
        return end("REJECT", "an open conflict, not both sides confirmed")
    return end("NEXT_WITH_LIMITS", "the angle stands on what is confirmed; the rest goes to must_not_claim")
