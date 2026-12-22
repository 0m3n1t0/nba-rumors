"""D124 P1, preparation only (design 2.1-2.6; decisions 5 and 15; his answers 2026-12-22): the
research executor. The second of the four agreed parts.

The later AI step returns only DATA: typed requests. This module refuses everything that is not an
allowed type with plain parameters, runs the rest within the budget, lets an article be read only
when an earlier search of the same story returned its link, and decides by fixed rules what follows
the completeness checks. It calls no model; no stage of the production run imports it; the outside
world is reached only through `handlers`, given by the caller (google_news below is one).
"""
from __future__ import annotations

import re
import urllib.parse

# decision 5 (starting budget) and decision 15 (the one extra round)
SEARCHES, ARTICLES, ROUNDS = 8, 12, 2
EXTRA_SEARCHES, EXTRA_ARTICLES, EXTRA_PER_STORY, EXTRA_PER_RUN = 4, 6, 1, 2

# request type -> its parameters (all required; nothing else is accepted)
REQUESTS = {
    "news_search": {"query": str, "days": int},
    "quote_search": {"phrase": str, "days": int},
    "article_read": {"link": str},
    "wiki": {"query": str},
    "stats": {"team": str},
    "archive": {"person": str},
}
SEARCH_TYPES = tuple(t for t in REQUESTS if t != "article_read")
# technical safety, not editorial rules: plain words only, no address, no search operator
MAX_CHARS, MAX_DAYS = 120, 3650
PLAIN = re.compile(r"[^\W_]+(?:[ '’.,&$%-]+[^\W_]+)*[.%]?", re.UNICODE)
ADDRESS = re.compile(r"://|\bwww\.|\b[\w-]+\.(?:com|net|org|io|gov|edu|co|ru|xyz)\b", re.I)


def request_problem(r) -> str | None:
    """Why this request may not run; None = allowed."""
    if not isinstance(r, dict) or set(r) != {"type", "params", "question"}:
        return "a request is exactly {type, params, question}"
    if not isinstance(r["type"], str) or r["type"] not in REQUESTS:
        return "unknown type"
    if not isinstance(r["question"], str) or not r["question"].strip():
        return "it answers no question"
    want, p = REQUESTS[r["type"]], r["params"]
    if not isinstance(p, dict) or set(p) != set(want):
        return f"{r['type']} takes exactly {', '.join(want)}"
    for k, t in want.items():
        v = p[k]
        if not isinstance(v, t) or isinstance(v, bool):
            return f"{k}: wrong type"
        if t is int and not 1 <= v <= MAX_DAYS:
            return f"{k}: outside 1-{MAX_DAYS}"
        if t is str and k != "link":
            if not v.strip() or len(v) > MAX_CHARS:
                return f"{k}: empty or longer than {MAX_CHARS} characters"
            if ADDRESS.search(v) or not PLAIN.fullmatch(v.strip()):
                return f"{k}: only plain words"
    return None


class Investigation:
    """One story's research. handlers: {type: function(params) -> list of items, or None / raises on
    failure}; a search item needs "title" and "link"; article_read gives [{"text": ...}]."""

    def __init__(self, handlers: dict):
        self.handlers = handlers
        self.searches_left, self.articles_left = SEARCHES, ARTICLES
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
            self.searches_left, self.articles_left = EXTRA_SEARCHES, EXTRA_ARTICLES
            return True
        if self.round >= ROUNDS or self.extra:
            return False
        self.round += 1
        return True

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
                    row["why"] = "article budget used"
            elif self.searches_left <= 0:
                row["why"] = "search budget used"
            if not row["why"] and kind not in self.handlers:
                row["why"] = "no handler for this type"
            if row["why"]:
                continue
            if kind == "article_read":
                self.articles_left -= 1
            else:
                self.searches_left -= 1
            try:
                got = self.handlers[kind](dict(p))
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
    """Handler for news_search and quote_search: the last `days` days of Google News headlines."""
    import evergreen
    if parse is None:
        import feedparser
        parse = feedparser.parse
    words = f'"{params["phrase"]}"' if "phrase" in params else params["query"]
    url = evergreen.GOOGLE.format(q=urllib.parse.quote_plus(words), days=params["days"])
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
    """c = {"central": {"status": ANSWERED/PARTIAL/OPEN, "eids": [...]},
            "must_have": [{"item": str, "eids": [...]}],
            "conflicts_on_angle": [{"open": bool, "both_sides_confirmed": bool}],
            "angle": {"levels_ok": bool, "audit_ok": bool}}   -> A, B, C, D met or not.
    A is met only by ANSWERED with evidence; an ANSWERED without an eid is not believed."""
    if c["central"]["status"] not in ("ANSWERED", "PARTIAL", "OPEN"):
        raise ValueError("central status")
    return {"A": c["central"]["status"] == "ANSWERED" and bool(c["central"]["eids"]),
            "B": all(m["eids"] for m in c["must_have"]),
            "C": not any(x["open"] for x in c["conflicts_on_angle"]),
            "D": c["angle"]["levels_ok"] is True and c["angle"]["audit_ok"] is True}


def next_step(c: dict, *, gap_requests: int, story_extra: int, run_extra: int, claude_limit: bool,
              other_confirmed_angle: bool) -> dict:
    """The fixed outcome table of design 2.6 after round 2, or after the extra round. Every reason is
    returned. NEXT, EXTRA_ROUND, NEXT_WITH_LIMITS (the missing parts go to must_not_claim),
    TWO_VERSIONS, SWITCH_ANGLE, REJECT, or OWNER_RULE_MISSING (never decided by the code)."""
    met = completeness(c)
    missing = [k for k, ok in met.items() if not ok]
    if not missing:
        return {"step": "NEXT", "missing": [], "why": "all four checks met"}
    if claude_limit:
        return {"step": "REJECT", "missing": missing, "why": "Claude's limit was reached: never a weak dossier"}
    if story_extra < EXTRA_PER_STORY:
        if run_extra >= EXTRA_PER_RUN:
            return {"step": "REJECT", "missing": missing, "why": "the run's extra rounds are used"}
        if gap_requests > 0:
            return {"step": "EXTRA_ROUND", "missing": missing, "why": "named requests for the gaps"}
    switch = {"step": "SWITCH_ANGLE" if other_confirmed_angle else "REJECT", "missing": missing}
    if c["central"]["status"] == "OPEN":
        return {**switch, "why": "the central question stays open"}
    if not met["A"]:
        return {"step": "OWNER_RULE_MISSING", "missing": missing,
                "why": "the central question is only PARTIAL after the extra round (design 2.6 does not say)"}
    if not met["D"]:
        return {**switch, "why": "the angle's own claims are not supported"}
    if not met["C"]:
        if all(x["both_sides_confirmed"] for x in c["conflicts_on_angle"] if x["open"]):
            return {"step": "TWO_VERSIONS", "missing": missing, "why": "both sides independently confirmed"}
        return {"step": "REJECT", "missing": missing, "why": "an open conflict, not both sides confirmed"}
    return {"step": "NEXT_WITH_LIMITS", "missing": missing, "why": "missing context goes to must_not_claim"}
