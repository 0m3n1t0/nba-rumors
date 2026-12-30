"""D18: the reader of the open RSS feeds. PREPARED, called by nothing yet: collect.py works as before.

It finds LEADS, not material: the title, one short line, the link and the time. The feed's full text and its pictures are
dropped here and never leave this file. Which lead is an NBA story, a conflict or worth a video is a question of meaning, so
no word list decides it here ("mixed" only says that the feed holds other sports too).

What it keeps to (D127, the owner's final wording, 2026-12-26): a public feed is read; a robots.txt that cannot be read is no
ban; a path that a readable robots.txt closes is not asked for; no sign-in, no CAPTCHA, no trick after a refusal.

What it asks for, under our own name. Two kinds of request, counted apart: (1) robots.txt, once a host in one run, before that
host's first feed; (2) the feed itself, once, and only when (1) does not close its path. No second try of either. A redirect that
_SameSite allows is one more request of the same kind; one it refuses sends nothing.

A feed that failed is never "no news": every feed has a state, and only OK and NOT_MODIFIED mean that it was read. EMPTY does not:
these feeds always hold something (ESPN's gave 0 items on GitHub's servers in every run and 13 elsewhere, 2026-12-26)."""
from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.error
import urllib.request
import urllib.robotparser
import xml.parsers.expat
from calendar import timegm
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import feedparser

AGENT = "NBARumorsBot/1.0 (+https://github.com/0m3n1t0/nba-rumors)"
TIMEOUT, MAX_BYTES, SUMMARY = 25, 5_000_000, 300
# weak: its facts are never enough by themselves (a wrong number seen, 2026-12-26). asks: the site's terms ask for a permission or limit commercial use;
# it is read by the owner's decision (D127), the risk is written in the private nba/sources/ECOSYSTEM.md, 3.3.
FEEDS = [
    {"name": "TalkBasket", "url": "https://www.talkbasket.net/feed"},
    {"name": "TalkBasket", "url": "https://www.talkbasket.net/gossip/feed"},
    {"name": "Hoops Rumors", "url": "https://www.hoopsrumors.com/feed"},
    {"name": "BasketNews", "url": "https://basketnews.com/news/rss"},
    {"name": "Eurohoops", "url": "https://www.eurohoops.net/en/feed/"},
    {"name": "Fadeaway World", "url": "https://fadeawayworld.net/feed"},
    {"name": "Open Court Basketball", "url": "https://www.opencourt-basketball.com/feed/"},
    {"name": "Larry Brown Sports", "url": "https://larrybrownsports.com/feed", "mixed": True},
    {"name": "Awful Announcing", "url": "https://awfulannouncing.com/feed", "mixed": True},
    {"name": "Basketball Insiders", "url": "https://www.basketballinsiders.com/feed/", "weak": True},
    {"name": "BasketballNews.com", "url": "https://www.basketballnews.com/feed", "asks": True},
    {"name": "HITC", "url": "https://www.hitc.com/nba/feed/", "asks": True},
    {"name": "BlackSportsOnline", "url": "https://blacksportsonline.com/feed", "mixed": True, "asks": True},
    {"name": "CBS Sports", "url": "https://www.cbssports.com/rss/headlines/nba/", "mixed": True, "asks": True},   # his decision, 2026-12-26
    {"name": "Yardbarker", "url": "https://www.yardbarker.com/rss/sport/3", "asks": True},                         # 1 is MLB, 2 is NFL, 3 is NBA
    {"name": "EssentiallySports", "url": "https://www.essentiallysports.com/category/nba/feed/", "asks": True},
    {"name": "Yahoo Sports", "url": "https://sports.yahoo.com/nba/rss/", "asks": True},
    {"name": "ClutchPoints", "url": "https://clutchpoints.com/nba/feed", "asks": True},
]
READ = ("OK", "NOT_MODIFIED")


class _SameSite(urllib.request.HTTPRedirectHandler):
    """A feed may move inside its own site: https, the same host ("www." apart), port 443, no user name or
    password in the address. Anything else is a source nobody judged: it is refused before a second request is sent."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        to = urlsplit(newurl)
        try:
            port = 443 if to.port is None else to.port
        except ValueError:                             # no number, or no possible port
            port = 0
        if to.scheme != "https" or port != 443 or to.username is not None or to.password is not None or _site(newurl) != _site(req.full_url):
            raise urllib.error.HTTPError(req.full_url, code, "moved to another site", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _site(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def fetch(url: str, known: dict) -> tuple[int, bytes, dict]:
    """One request (for a feed or for a robots.txt), and what _SameSite allows after it.
    (status, body, {"etag", "modified"}); a refusal is a status, a dead line an exception."""
    head = {"User-Agent": AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.5"}
    if known.get("etag"):
        head["If-None-Match"] = known["etag"]
    if known.get("modified"):
        head["If-Modified-Since"] = known["modified"]
    try:
        with urllib.request.build_opener(_SameSite).open(urllib.request.Request(url, headers=head), timeout=TIMEOUT) as r:
            return r.status, r.read(MAX_BYTES + 1), {"etag": r.headers.get("ETag") or "", "modified": r.headers.get("Last-Modified") or ""}
    except urllib.error.HTTPError as e:
        return e.code, b"", {}


def closed_by_robots(url: str, get=fetch, kept: dict | None = None) -> bool:
    """True only when a robots.txt that could be read closes this very path. Anything else (no file, a refusal, a dead
    line, a page of HTML) closes nothing."""
    kept = {} if kept is None else kept
    p = urlsplit(url)
    base = f"{p.scheme}://{p.netloc}/robots.txt"
    if base not in kept:
        try:
            status, body, _ = get(base, {})
            text = body[:MAX_BYTES].decode("utf-8", "replace") if status == 200 else ""
        except Exception:                              # noqa: BLE001  (unread is no ban)
            text = ""
        kept[base] = "" if text.lstrip()[:1] == "<" else text
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(kept[base].splitlines())
    return not rules.can_fetch(AGENT, url)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", text or ""))).strip()


def clean_link(url: str) -> str:
    """The same page without its tracking tail: one story is one lead, however it was reached."""
    p = urlsplit(url.strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        return ""
    query = "&".join(q for q in p.query.split("&") if q and not re.match(r"(utm_\w+|fbclid|gclid|ref|cmpid)=", q, re.I))
    return urlunsplit(("https", p.netloc.lower(), p.path or "/", query, ""))


def _whole_stories(body: bytes) -> bytes:
    """A damaged file without its damage: its head and those stories that begin, end and are well-formed XML by themselves. A half
    story must not be kept: its link would count as known, and the whole one would never replace it."""
    found = list(re.finditer(rb"<(item|entry)[\s>].*?</\1\s*>", body, re.S))
    named = re.match(rb"<\?xml[^>]*encoding=[\"']([\w-]+)", body)
    good = []
    for m in found:
        try:
            xml.parsers.expat.ParserCreate(named[1].decode() if named else "utf-8").Parse(m[0], True)
            good.append(m[0])
        except (xml.parsers.expat.ExpatError, LookupError, ValueError):
            pass
    return (body[:found[0].start()] if found else b"") + b"".join(good)


def leads(body: bytes, feed: dict, now: datetime) -> tuple[str, list[dict]]:
    """(state, the feed's leads, newest first). NOT_A_FEED: a page of HTML and the like. CUT: the file breaks off or is damaged in
    any way feedparser reports: the whole stories in it are kept, but the feed does not count as read. UNUSABLE: it has entries, none with a title and a link."""
    body = body.lstrip()                               # Eurohoops sends an empty line before its XML declaration: no damage
    parsed = feedparser.parse(body)
    if not parsed.version:
        return "NOT_A_FEED", []
    cut = bool(parsed.bozo)
    if cut:                                            # feedparser guesses a half story whole: only what is whole is read again
        parsed = feedparser.parse(_whole_stories(body))
    out = {}
    for e in parsed.entries:
        title, link = _plain(e.get("title", "")), clean_link(e.get("link", "") or "")
        if not title or not link:
            continue
        at = e.get("published_parsed") or e.get("updated_parsed")
        when = datetime.fromtimestamp(timegm(at), tz=timezone.utc) if at else None
        if when and when > now + timedelta(hours=1):   # a date from the future is no date
            when = None
        line = re.sub(r"\s*The post .{0,400} (?:appeared first on|first appeared on) .{0,120}$", "", _plain(e.get("summary", "")))
        if len(line) > SUMMARY:
            line = line[:SUMMARY].rsplit(" ", 1)[0] + "..."
        out.setdefault(link, {"id": hashlib.sha256(link.encode()).hexdigest()[:16], "title": title, "line": line, "link": link,
                              "publisher": feed["name"], "published": when.isoformat() if when else None,
                              **{k: True for k in ("mixed", "weak", "asks") if feed.get(k)}})
    state = "CUT" if cut else "OK" if out else "UNUSABLE" if parsed.entries else "EMPTY"
    return state, sorted(out.values(), key=lambda x: x["published"] or "", reverse=True)


def read(feeds: list[dict], store: dict, now: datetime | None = None, get=fetch) -> dict:
    """Reads every feed once (each host's robots.txt before it, once) and adds what is new to the store, which the caller keeps between runs: a feed holds only its last
    hours. Nothing is taken out of the store here. Returns this run's report; the store holds "leads", "feeds"."""
    now = now or datetime.now(timezone.utc)
    kept, notes, robots, report = store.setdefault("leads", {}), store.setdefault("feeds", {}), {}, []
    for feed in feeds:
        url, note, found, state = feed["url"], notes.setdefault(feed["url"], {}), [], ""
        try:
            if closed_by_robots(url, get, robots):
                state = "ROBOTS"
            else:
                status, body, marks = get(url, note)
                if status == 304:
                    state = "NOT_MODIFIED"
                elif status != 200:
                    state = f"HTTP_{status}"
                elif len(body) > MAX_BYTES:
                    state = "TOO_BIG"
                else:
                    state, found = leads(body, feed, now)
                    if state == "OK":                  # marks of a broken or empty answer would hide the next good one
                        note.update(marks)
        except Exception as exc:                       # noqa: BLE001  (one dead feed never stops the others)
            state, found = f"FAILED_{type(exc).__name__}", []
        new = [x for x in found if x["id"] not in kept]
        for x in new:
            kept[x["id"]] = {**x, "seen": now.isoformat()}
        if state in READ:
            note["read"] = now.isoformat()
        note["state"] = state
        dated = [x["published"] for x in found if x["published"]]
        report.append({"publisher": feed["name"], "url": url, "state": state, "found": len(found), "new": len(new), "undated": len(found) - len(dated),
                       "oldest": min(dated, default=None), "newest": max(dated, default=None), "last read": note.get("read")})
    return {"at": now.isoformat(), "feeds": report, "read": sum(r["state"] in READ for r in report), "of": len(report),
            "new": sum(r["new"] for r in report), "not read": [f"{r['publisher']}: {r['state']}" for r in report if r["state"] not in READ]}


def load(path: Path) -> dict:
    """An unreadable store stops here: starting empty would call every old story new."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(path: Path, store: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(store, indent=1, ensure_ascii=False), encoding="utf-8")
    part.replace(path)
