"""D124, the research AI, stage 2 (his decisions 2026-12-22): the research's own reader of articles and of
Wikipedia. Specification: docs/P1_RESEARCH_AI.md, part III. It calls no model, no stage of the production
run imports it, and v1's reader (script.read_article, cut at 6000 signs) is unchanged.

What it promises: a text in full or none; every text with a record of how it was read (dossier.READ), made here
and never by the AI; nothing printed, logged or put into an error but a fixed code. The text lives only in
what is returned to the caller: nothing here writes a file.

Two things are checked apart, and one never stands for the other: that the HTTP transfer ended as it was
announced, and that the compressed stream inside it unpacks to its own end. So the raw bytes are taken as they come
(no library unpacks them on the way) and unpacked here.
"""
from __future__ import annotations

import contextlib
import datetime
import html as htmllib
import io
import json
import logging
import re
import urllib.parse
import warnings
import zlib

import dossier
import investigate
from investigate import Failed
from script import _toks

MAX_BYTES = 20_000_000       # the pinned library's own limit; over it a page is refused, never cut
SILENCE, TRIES = 300, 2      # as v1 reads: seconds without a byte, and a second chance for a transfer that broke
REDIRECTS = 2
ENCODINGS = "gzip,deflate"   # all that Python's zlib unpacks; nothing else is asked for or taken
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_PAGE = re.compile(r"https://en\.wikipedia\.org/w/index\.php\?title=[^&#]+&oldid=(\d+)")
WIKI_AGENT = "NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)"
CANDIDATES = 10              # his decision 2026-12-22: at most ten, and the AI picks
VIDEO = re.compile(r"(^|//|\.)(youtube\.com|youtu\.be)(/|$)", re.I)
AGAIN = ("NO_ANSWER", "TRANSFER_CUT", "BODY_UNFINISHED", "BODY_DAMAGED")       # what a second try may mend


@contextlib.contextmanager
def quiet():
    """The libraries write addresses into logs, warnings and the screen; this repository's logs are public."""
    old = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            yield
    finally:
        logging.disable(old)


# ---------- the bytes ----------

def _pool():
    """Only public addresses, on every hop, and only a valid certificate (the pinned library's own safe pool)."""
    import certifi
    from trafilatura.downloads import create_pool
    return create_pool(ssrf_protection=True, ca_certs=certifi.where(), cert_reqs="CERT_REQUIRED")


def _agent() -> str:
    from trafilatura.downloads import USER_AGENT
    return USER_AGENT


def _inflate(data: bytes, wbits: int, members: bool) -> tuple[str | None, bytes]:
    """(None, the whole text's bytes) or (code, nothing). zlib checks the check sum (CRC32 and length of a gzip
    member, Adler-32 of zlib) only when it reaches the stream's end, so `eof` is what proves it was checked."""
    out = bytearray()
    while True:
        z = zlib.decompressobj(wbits)
        try:
            out += z.decompress(data, MAX_BYTES + 1 - len(out))
        except zlib.error:
            return "BODY_DAMAGED", b""
        if len(out) > MAX_BYTES:
            return "TOO_LARGE", b""
        if not z.eof:
            return "BODY_UNFINISHED", b""
        data = z.unused_data
        if not data:
            return None, bytes(out)
        if not members:                       # bytes after the end of a stream that has only one part
            return "BODY_DAMAGED", b""


def unpack(raw: bytes, encoding: str) -> tuple[str | None, bytes]:
    """The body as it was before the server packed it, whole, or (code, nothing)."""
    name = encoding.strip().lower()
    if name in ("", "identity"):
        # packed, but nobody said so: a library further on would unpack it and never say how it ended
        return ("ENCODING_NOT_SUPPORTED", b"") if raw[:3] == b"\x1f\x8b\x08" or raw[:4] == b"\x28\xb5\x2f\xfd" else (None, raw)
    if name in ("gzip", "x-gzip"):
        code, body = _inflate(raw, 31, True)
    elif name == "deflate":
        # two forms go by this name; the two bytes zlib begins with tell them apart (RFC 1950)
        wrapped = len(raw) > 1 and raw[0] & 15 == 8 and (raw[0] << 8 | raw[1]) % 31 == 0
        code, body = _inflate(raw, 15 if wrapped else -15, False)
    else:
        return "ENCODING_NOT_SUPPORTED", b""
    return unpack(body, "") if code is None else (code, b"")


def _transfer(url: str, headers: dict, redirects: int) -> tuple[str | None, bytes, bool]:
    """(code or None, the body, was the transfer's end proven). Proven only by a Content-Length that was received
    to the last byte, or by the closing part of a chunked transfer (his rule 2026-12-22)."""
    import urllib3
    raw, answer, code = bytearray(), None, None
    try:
        answer = _pool().request("GET", url, headers={**headers, "Accept-Encoding": ENCODINGS}, preload_content=False,
                                 decode_content=False, timeout=SILENCE, redirect=bool(redirects),
                                 retries=urllib3.util.Retry(total=redirects, redirect=redirects, connect=0, read=0, status=0,
                                                            respect_retry_after_header=False))
        if answer.status != 200:
            return "BAD_STATUS", b"", False
        for part in answer.stream(2 ** 16, decode_content=False):
            raw += part
            if len(raw) > MAX_BYTES:
                return "TOO_LARGE", b"", False
    except Exception:                          # whatever it says, it names the address: only the code goes on
        code = "NO_ANSWER" if answer is None else "TRANSFER_CUT"
    finally:
        if answer is not None:
            answer.close()
    if code:
        return code, b"", False
    how, length = answer.headers.get("Transfer-Encoding", "").strip().lower(), answer.headers.get("Content-Length", "").strip()
    if how not in ("", "chunked"):             # packed on the way as well: not something this reader unpacks
        return "ENCODING_NOT_SUPPORTED", b"", False
    if not how and length.isdecimal() and len(raw) != int(length):
        return "TRANSFER_CUT", b"", False
    # a chunked answer without its closing part has already failed above, inside the library
    ended = how == "chunked" or length.isdecimal()
    code, body = unpack(bytes(raw), answer.headers.get("Content-Encoding", ""))
    return code, body, ended and code is None


def fetch(url: str, headers: dict | None = None, redirects: int = REDIRECTS) -> tuple[bytes, bool]:
    """(the whole body, was the transfer's end proven), or Failed with a fixed code and nothing of the body."""
    code = None
    for _ in range(TRIES):
        with quiet():
            code, body, ended = _transfer(url, headers or {"User-Agent": _agent()}, redirects)
        if code is None:
            return body, ended
        if code not in AGAIN:
            break
    raise Failed(code)


def _decoded(body: bytes) -> str:
    """Bytes to text. The library's own function would first try to unpack what is not text."""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        pass
    from trafilatura.utils import detect_encoding
    for name in detect_encoding(body):
        try:
            return body.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


# ---------- what the publisher says of the page ----------

LD = re.compile(r"<script\b[^>]*application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)
LOCKED = re.compile(r"[\"']isAccessibleForFree[\"']\s*:\s*[\"']?\s*(?:https?://schema\.org/)?false\b", re.I)
ITEMPROP = re.compile(r"<[^>]*\bitemprop\s*=\s*[\"']?isAccessibleForFree\b[^>]*>", re.I)
SENTENCE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+")


def _bodies(x) -> list[str]:
    """Every articleBody of a JSON-LD block, however deep it lies."""
    if isinstance(x, list):
        return [b for v in x for b in _bodies(v)]
    if isinstance(x, dict):
        own = [v for k, v in x.items() if k == "articleBody" and isinstance(v, str)]
        return own + [b for k, v in x.items() if k != "articleBody" for b in _bodies(v)]
    return []


def _words(text: str) -> str:
    return " " + " ".join(_toks(text)) + " "


def signs(page: str, text: str) -> list[str]:
    """What on the page says that the text is not whole. A sign only lowers a status: finding every sentence of
    articleBody proves nothing, the field may be shortened itself (his rule 2026-12-22)."""
    blocks = LD.findall(page)
    out = []
    if any(LOCKED.search(b) for b in blocks) or any(re.search(r"\bfalse\b", t, re.I) for t in ITEMPROP.findall(page)):
        out.append("PUBLISHER_SAYS_LOCKED")
    have = _words(text)
    for b in blocks:
        try:
            told = _bodies(json.loads(b, strict=False))
        except (ValueError, RecursionError):
            continue                            # a broken block says nothing; the mark above is read without it
        for body in told:
            plain = re.sub(r"<[^>]+>", " ", htmllib.unescape(body))
            rows = [w for w in (_words(s) for s in SENTENCE.split(plain)) if w.strip()]
            missing = [w not in have for w in rows]
            if missing and missing[-1]:
                out.append("BODY_END_MISSING")
            elif any(missing):
                out.append("BODY_SENTENCE_MISSING")
    return list(dict.fromkeys(out))


# ---------- one article ----------

def _now() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=4))).isoformat(timespec="seconds")


def _reading(status: str, reasons=(), marks=(), text: str | None = None, revision: int | None = None) -> dict:
    return {"status": status, "reasons": list(reasons), "marks": list(marks), "chars": len(text or ""),
            "text_sha256": dossier.text_hash(text) if text else None, "read_at": _now(), "revision": revision}


def _address(link: str) -> str:
    """The publisher's own address, or Failed: nothing but a public page of text is read."""
    parts = urllib.parse.urlsplit(link)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Failed("LINK_REFUSED")
    if parts.hostname == "news.google.com":
        got = None
        with quiet():
            try:
                from googlenewsdecoder import gnewsdecoder
                r = gnewsdecoder(link, timeout=15)
                got = r.get("decoded_url") if r.get("success") else None
            except Exception:
                got = None
        if not isinstance(got, str) or urllib.parse.urlsplit(got).hostname in (None, "news.google.com"):
            raise Failed("LINK_NOT_DECODED")
        return _address(got)
    if VIDEO.search(link):
        raise Failed("LINK_REFUSED")
    return link


def _wiki(params: dict) -> tuple[dict, bool]:
    """One question to Wikipedia's API: (its answer, was the transfer's end proven). The key goes to Wikipedia only:
    wiki_http gives it for no other address, and a redirect is not followed. A limit is a failure, not a wait."""
    import wiki_http
    url = WIKI_API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    body, ended = fetch(url, wiki_http.headers(url, WIKI_AGENT), redirects=0)
    try:
        got = json.loads(body)
    except ValueError:
        got = None
    if not isinstance(got, dict) or "error" in got:
        raise Failed("API_ERROR")
    return got, ended


def _wiki_page(revision: int) -> tuple[str, bool]:
    got, ended = _wiki({"action": "parse", "oldid": revision, "prop": "text|revid", "disableeditsection": 1})
    page = got.get("parse")
    if not isinstance(page, dict) or not isinstance(page.get("text"), str):
        raise Failed("API_ERROR")
    if page.get("revid") != revision:
        raise Failed("OTHER_REVISION")
    return f"<html><body><article>{page['text']}</article></body></html>", ended


def _read(link: str) -> tuple[dict, str]:
    address, revision = _address(link), None
    wiki = WIKI_PAGE.fullmatch(address)
    if wiki:
        revision = int(wiki.group(1))
        page, ended = _wiki_page(revision)
    else:
        body, ended = fetch(address)
        page = _decoded(body)
    text = None
    with quiet():
        try:
            import trafilatura
            text = trafilatura.extract(page, include_comments=False)       # a reader's comment is no article
        except Exception:
            text = None
    if not text or not text.strip():
        raise Failed("NO_TEXT")
    reasons = ([] if ended else ["TRANSFER_END_UNPROVEN"]) + signs(page, text)
    status = ("PARTIAL" if {"PUBLISHER_SAYS_LOCKED", "BODY_END_MISSING"} & set(reasons)
              else "UNPROVEN" if reasons else "NO_CUT_FOUND")
    seen = ["HTML_END_SEEN"] if not wiki and page.rstrip().lower().endswith("</html>") else []
    return _reading(status, reasons, seen, text, revision), text


def article(params: dict) -> list[dict]:
    """Handler for article_read: [{"reading", "text"}], or [{"reading"}] alone when it FAILED."""
    try:
        reading, text = _read(params["link"])
    except Failed as exc:
        return [{"reading": _reading("FAILED", exc.args)}]
    return [{"reading": reading, "text": text}]


# ---------- searches ----------

def wiki_search(params: dict) -> list[dict]:
    """Handler for wiki: the AI's own words, nothing added; at most ten pages, each with the revision it had now. Nobody
    picks here, not even a single hit: reading one is the AI's next request (his decision 2026-12-22)."""
    words = " ".join(w.lower() if w in ("AND", "OR", "NOT") else w for w in investigate.plain(params["query"]).split())
    got, _ = _wiki({"action": "query", "list": "search", "srsearch": words, "srlimit": CANDIDATES, "srprop": "snippet|timestamp",
                    "generator": "search", "gsrsearch": words, "gsrlimit": CANDIDATES, "prop": "info"})
    found = got.get("query", {})
    out = []
    try:
        last = {p["pageid"]: p["lastrevid"] for p in found.get("pages", [])}
        for x in found.get("search", [])[:CANDIDATES]:
            link = f"https://en.wikipedia.org/w/index.php?title={urllib.parse.quote(x['title'].replace(' ', '_'), safe='')}&oldid={int(last[x['pageid']])}"
            out.append({"title": x["title"], "link": link, "publisher": "Wikipedia", "date": x.get("timestamp"),
                        "summary": htmllib.unescape(re.sub(r"<[^>]+>", "", x.get("snippet") or ""))})
    except (KeyError, TypeError, ValueError, AttributeError):
        out = None
    if out is None:
        raise Failed("API_ERROR")
    return out


def news(params: dict) -> list[dict]:
    """Handler for news_search and quote_search: investigate.google_news over this module's own transfer."""
    def parse(url, agent):
        import feedparser
        body, _ = fetch(url, {"User-Agent": agent})
        with quiet():
            return feedparser.parse(io.BytesIO(body))
    return investigate.google_news(params, parse)


def handlers() -> dict:
    """What stage 2 can do. stats and archive are stage 2B: such a request is refused and stays visible in the log."""
    return {"article_read": article, "wiki": wiki_search, "news_search": news, "quote_search": news}
