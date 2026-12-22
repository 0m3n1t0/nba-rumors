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
    failure}; a search item needs "title" and "link"; article_read gives [{"text": ...}]."""

    def __init__(self, handlers: dict, budget: tuple[int, int] = (SEARCHES, ARTICLES),
                 extra_budget: tuple[int, int] = (EXTRA_SEARCHES, EXTRA_ARTICLES)):
        self.handlers = handlers
        self.searches_left, self.articles_left = budget
        self.extra_budget = extra_budget
        self.round, self.extra = 0, 0
        self.links: dict[str, dict] = {}     # link -> the search item that brought it
        self.texts: dict[str, str] = {}      # link -> article text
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
                   "why": None, "found": 0}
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
                row.update(result="failed", why=type(exc).__name__)
                continue
            got = [x for x in got or [] if isinstance(x, dict)]
            if kind == "article_read":
                text = next((x["text"] for x in got if isinstance(x.get("text"), str) and x["text"].strip()), None)
                if not text:
                    row.update(result="failed", why="no text")
                    continue
                self.texts[p["link"]] = text
                row.update(result="ran", found=1)
                continue
            for x in got:
                link = x.get("link")
                if isinstance(link, str) and urllib.parse.urlsplit(link).scheme in ("http", "https"):
                    self.links.setdefault(link, x)
                self.items.append({**x, "found_by": kind, "question": r["question"]})
            row.update(result="ran", found=len(got))
        self.log += rows
        return rows


def google_news(params: dict, parse=None) -> list[dict]:
    """Handler for news_search and quote_search: the last `days` days of Google News headlines, or all
    it has when days is None."""
    import evergreen
    if parse is None:
        import feedparser
        parse = feedparser.parse
    words = f'"{params["phrase"]}"' if "phrase" in params else params["query"]
    url = evergreen.GOOGLE if params["days"] else evergreen.GOOGLE.replace("+when:{days}d", "")
    url = url.format(q=urllib.parse.quote_plus(words), days=params["days"])
    out, seen = [], set()
    for e in parse(url, agent="NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)").entries:
        title, link = (e.get("title") or "").strip(), e.get("link") or ""
        if not title or not link or link in seen:
            continue
        seen.add(link)
        publisher = (e.get("source") or {}).get("title") or (title.rsplit(" - ", 1)[-1] if " - " in title else "Unknown")
        out.append({"title": title.rsplit(" - ", 1)[0].strip() if " - " in title else title, "link": link,
                    "publisher": publisher, "date": e.get("published")})
    return out


# ---------- completeness (2.6): the AI fills the fields, the code decides ----------

def completeness(c: dict) -> dict[str, bool]:
    """c = {"central": {"status": ANSWERED/PARTIAL/OPEN, "eids": [...], "unanswered": [str]},
            "must_have": [{"item": str, "eids": [...]}],
            "conflicts_on_angle": [{"what": str, "open": bool, "both_sides_confirmed": bool}],
            "angle": {"levels_ok": bool}}   -> A, B, C, D met or not.
    A is met only by ANSWERED with evidence; an ANSWERED without an eid is not believed. D is only its
    mechanical half (the level); whether the evidence MEANS what the claim says is nobody's validated answer
    yet (P1_MEASUREMENT, his decision 2026-12-22), so next_step() never calls the research COMPLETE. The
    auditor's answer has no way in here: an unknown field is refused, not ignored."""
    if set(c) != {"central", "must_have", "conflicts_on_angle", "angle"} or set(c["angle"]) != {"levels_ok"}:
        raise ValueError("completeness takes exactly its own fields")
    st = c["central"]["status"]
    if st not in ("ANSWERED", "PARTIAL", "OPEN"):
        raise ValueError("central status")
    if st == "PARTIAL" and not any(x.strip() for x in c["central"]["unanswered"]):
        raise ValueError("PARTIAL must name what stays unanswered")
    return {"A": st == "ANSWERED" and bool(c["central"]["eids"]),
            "B": all(m["eids"] for m in c["must_have"]),
            "C": not any(x["open"] for x in c["conflicts_on_angle"]),
            "D": c["angle"]["levels_ok"] is True}


SEMANTIC = "NOT_VALIDATED"          # the semantic half of D: no auditor is validated (7/94 INSUFFICIENT)
NOT_VALIDATED = "AUDIT_NOT_VALIDATED"


def unconfirmed(c: dict) -> list[dict]:
    """Everything the research did not confirm, kept apart (his answer 2): it goes to the dossier's
    gaps and must_not_claim, never into the story as a fact."""
    return ([{"check": "A", "what": x} for x in c["central"]["unanswered"] if x.strip()]
            + [{"check": "B", "what": m["item"]} for m in c["must_have"] if not m["eids"]]
            + [{"check": "C", "what": x["what"]} for x in c["conflicts_on_angle"] if x["open"]])


def next_step(c: dict, *, gap_requests: int, story_extra: int, run_extra: int, claude_limit: bool,
              other_confirmed_angle: bool, stopped: list = ()) -> dict:
    """The fixed outcome table of design 2.6 after round 2, or after the extra round, with his answers
    of 2026-12-22. `stopped` = Investigation.stopped. Steps: NEXT, EXTRA_ROUND, NEXT_WITH_LIMITS,
    TWO_VERSIONS, SWITCH_ANGLE, REJECT, DEFERRED (a limit ended the research before it was complete:
    no story is made from it, what is missing is kept). The step is PROVISIONAL and nobody executes it
    ("executable" is False): "research" stays INSUFFICIENT even with all four mechanical checks met, because
    the semantic half of D is NOT_VALIDATED (D124's condition is not weakened, it is not reached)."""
    met = completeness(c)
    missing = [k for k, ok in met.items() if not ok]

    def end(step: str, why: str) -> dict:
        return {"provisional_step": step, "executable": False, "why": why, "missing": missing,
                "semantic": SEMANTIC, "research": "INSUFFICIENT", "reasons": [*missing, NOT_VALIDATED],
                "unconfirmed": unconfirmed(c), "not_run": list(stopped)}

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
    other = "SWITCH_ANGLE" if other_confirmed_angle else "REJECT"
    if c["central"]["status"] == "OPEN" or not c["central"]["eids"]:
        return end(other, "the central question stays open")
    if not met["D"]:
        return end(other, "the angle's own claims have not the level they need")
    if not met["C"]:
        if all(x["both_sides_confirmed"] for x in c["conflicts_on_angle"] if x["open"]):
            return end("TWO_VERSIONS", "both sides independently confirmed")
        return end("REJECT", "an open conflict, not both sides confirmed")
    return end("NEXT_WITH_LIMITS", "the angle stands on what is confirmed; the rest goes to must_not_claim")
