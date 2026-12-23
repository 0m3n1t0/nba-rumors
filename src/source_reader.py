"""D124, the research AI, stage 2 (his decisions 2026-12-22): the research's own reader of articles and of
Wikipedia. Specification: docs/P1_RESEARCH_AI.md, part III. It calls no model, no stage of the production
run imports it, and v1's reader (script.read_article, cut at 6000 signs) is unchanged.

What it promises: a text in full or none; every text with a record of how it was read (dossier.READ), made here
and never by the AI; nothing printed, logged or put into an error but a fixed code. The text lives only in
what is returned to the caller: nothing here writes a file.

Two things are checked apart, and one never stands for the other: that the HTTP transfer ended as it was
announced, and that the compressed stream inside it unpacks to its own end. So the raw bytes are taken as they come
(no library unpacks them on the way) and unpacked here.

robots.txt is asked in one place, _send, the only one that speaks to a server: before every request, on every hop of a
redirect, by the rules of the host asked (his decisions 2026-12-23). The one address that is asked for without a rule is a
host's own /robots.txt, and a robots.txt that sends elsewhere is not followed there: there is no way past the door.
"""
from __future__ import annotations

import contextlib
import datetime
import html as htmllib
import io
import ipaddress
import json
import logging
import re
import socket
import time
import types
import urllib.parse
import warnings
import zlib

import urllib3

import dossier
import investigate
import robots
from investigate import Failed
from script import _toks

MAX_BYTES = 20_000_000       # the pinned library's own limit; over it a page is refused, never cut
SILENCE, TRIES = 300, 2      # as v1 reads: seconds without a byte, and a second chance for a transfer that broke
REDIRECTS = 2
HOPS = (301, 302, 303, 307, 308)
ROBOTS_HOPS, ROBOTS_BYTES, ROBOTS_KEPT = 5, 512 * 1024, 86400       # RFC 9309: five redirects, 500 KiB or more, a day at most
ENCODINGS = "gzip,deflate"   # all that Python's zlib unpacks; nothing else is asked for or taken
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_PAGE = re.compile(r"https://en\.wikipedia\.org/w/index\.php\?title=[^&#]+&oldid=(\d+)")
OPEN_IPV6 = ipaddress.ip_network("2000::/3")           # the only part of IPv6 given out to the internet
CLOSED = [ipaddress.ip_network(x) for x in (           # reserved or translated, though is_global lets them pass, all or in part
    "192.0.0.0/24", "192.88.99.0/24", "2001::/23", "3ffe::/16",
    "168.63.129.16/32")]                               # Azure's own platform behind a public number; GitHub's machines stand there
AGENT = "NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)"       # our own name everywhere (his decision 2026-12-23)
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

def _public(ip: str) -> bool:
    """An address of the open internet (D131). is_global alone also lets pass a multicast one, the ranges below, and the IPv6
    forms that carry or stand for another address (::127.0.0.1, 64:ff9b::7f00:1, ::ffff:8.8.8.8, fec0::1, ff0e::1)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.version == 6 and (a not in OPEN_IPV6 or a.scope_id):
        return False
    return a.is_global and not a.is_multicast and not any(a in x for x in CLOSED)


def _where(host: str, port: int) -> list[str]:
    """The addresses of a host, asked for once. No answer, or one in it that is not public: none of them is used."""
    rows = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = list(dict.fromkeys(str(x[4][0]) for x in rows))
    if not ips or not all(_public(ip) for ip in ips) or any(x[4][3:] not in ((), (0,)) for x in rows):
        raise OSError("not a public address")
    return ips


class _Looked:
    """A connection to the very address that was looked at, before a byte is sent and before anyone is called. The name
    stays for the certificate and the Host line."""
    looked = None

    def _new_conn(self):
        self.looked = None
        for ip in _where(self._dns_host, self.port):
            with contextlib.suppress(OSError):         # nobody took the call: the next address of the same look
                sock = urllib3.util.connection.create_connection((ip, self.port), self.timeout, source_address=self.source_address, socket_options=self.socket_options)
                self.looked = ipaddress.ip_address(ip)
                return sock
        raise urllib3.exceptions.NewConnectionError(self, "no connection")

    def connect(self):
        super().connect()
        if ipaddress.ip_address(self.sock.getpeername()[0]) != self.looked:
            self.close()                               # the library went a way of its own: nothing is sent
            raise urllib3.exceptions.NewConnectionError(self, "not the address that was looked at")


class _Http(_Looked, urllib3.connection.HTTPConnection):
    pass


class _Https(_Looked, urllib3.connection.HTTPSConnection):
    pass


class _HttpPool(urllib3.HTTPConnectionPool):
    ConnectionCls = _Http


class _HttpsPool(urllib3.HTTPSConnectionPool):
    ConnectionCls = _Https


def _pool():
    """Only public addresses, on every hop, only a valid certificate, and no proxy."""
    import certifi
    pool = urllib3.PoolManager(ca_certs=certifi.where(), cert_reqs="CERT_REQUIRED")
    pool.pool_classes_by_scheme = {"http": _HttpPool, "https": _HttpsPool}
    return pool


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


def _answer(code: str | None = None, status: int = 0, headers=None, body: bytes = b"", ended: bool = False):
    return types.SimpleNamespace(code=code, status=status, headers=headers or {}, body=body, ended=ended)


def _next(url: str, a) -> str:
    """Where a redirect sends, or "", which the door refuses: a broken address would name itself in an error."""
    try:
        return urllib.parse.urljoin(url, a.headers["Location"])
    except ValueError:
        return ""


_known: dict[str, tuple[float, dict | None]] = {}       # origin -> (when it was read, its rules or None = unclear); memory only


def _rules(origin: str) -> dict | None:
    """The rules of a host, or None: it is not clear what they are, and then nothing is asked there. Clear is a whole
    file that can be read, and 404 or 410: there is no file, so nothing is forbidden. RFC 9309 would take any other
    4xx for "no file" as well; he does not (2026-12-23): 401, 403, 429 and whatever else is no permission."""
    at, rules = _known.get(origin, (None, None))
    if at is not None and time.monotonic() - at < ROBOTS_KEPT:
        return rules
    for _ in range(TRIES):
        url = origin + "/robots.txt"
        for _ in range(ROBOTS_HOPS + 1):           # another host's /robots.txt, reached this way, speaks for this one
            a = _send(url, {"User-Agent": AGENT}, asks_rules=True)
            if a.status not in HOPS or not a.headers.get("Location"):
                break
            url = _next(url, a)
        if a.code not in AGAIN:
            break
    rules = {} if a.status in (404, 410) else None
    if a.code is None and a.ended and len(a.body) <= ROBOTS_BYTES:
        rules = robots.read(a.body)
    _known[origin] = (time.monotonic(), rules)
    return rules


def _send(url: str, headers: dict, method: str = "GET", content: bytes | None = None, asks_rules: bool = False):
    """One request and no redirect. The answer's `ended` says that the transfer's end is proven: only by a Content-Length
    that was received to the last byte, or by the closing part of a chunked transfer (his rule 2026-12-22)."""
    url = robots.address(url)
    if url is None:
        return _answer("LINK_REFUSED")
    if not asks_rules:
        rules = _rules(robots.origin(url))
        if rules is None:
            return _answer("ROBOTS_UNKNOWN")
        if not robots.allows(rules, url):
            return _answer("ROBOTS")
    elif url != robots.origin(url) + "/robots.txt":       # a file that moved to a page: the page may be forbidden there, so
        return _answer("ROBOTS_UNKNOWN")                  # it is not asked for and the rules stay unclear (2026-12-23)
    raw, answer, code = bytearray(), None, None
    try:
        answer = _pool().request(method, url, headers={"User-Agent": AGENT, **headers, "Accept-Encoding": ENCODINGS}, body=content,
                                 preload_content=False, decode_content=False, timeout=SILENCE, redirect=False, retries=False)
        if answer.status != 200:
            return _answer("BAD_STATUS", answer.status, answer.headers)
        for part in answer.stream(2 ** 16, decode_content=False):
            raw += part
            if len(raw) > MAX_BYTES:
                return _answer("TOO_LARGE", 200)
    except Exception:                          # whatever it says, it names the address: only the code goes on
        code = "NO_ANSWER" if answer is None else "TRANSFER_CUT"
    finally:
        if answer is not None:
            answer.close()
    if code:
        return _answer(code)
    how, length = answer.headers.get("Transfer-Encoding", "").strip().lower(), answer.headers.get("Content-Length", "").strip()
    if how not in ("", "chunked"):             # packed on the way as well: not something this reader unpacks
        return _answer("ENCODING_NOT_SUPPORTED", 200)
    if not how and length.isdecimal() and len(raw) != int(length):
        return _answer("TRANSFER_CUT", 200)
    # a chunked answer without its closing part has already failed above, inside the library
    ended = how == "chunked" or length.isdecimal()
    code, body = unpack(bytes(raw), answer.headers.get("Content-Encoding", ""))
    return _answer(code, 200, answer.headers, body, ended and code is None)


def _transfer(url: str, headers: dict, redirects: int) -> tuple[str | None, bytes, bool]:
    """(code or None, the body, was the transfer's end proven). Every hop is a request of its own, asked of robots.txt."""
    a = _send(url, headers)
    while a.status in HOPS and a.headers.get("Location") and redirects:
        there, redirects = _next(url, a), redirects - 1
        if robots.origin(robots.address(there) or "") != robots.origin(robots.address(url)):
            headers = {}                       # a key is for the host it was given for
        url = there
        a = _send(url, headers)
    return a.code, a.body, a.ended


def fetch(url: str, headers: dict | None = None, redirects: int = REDIRECTS) -> tuple[bytes, bool]:
    """(the whole body, was the transfer's end proven), or Failed with a fixed code and nothing of the body."""
    code = None
    for _ in range(TRIES):
        with quiet():
            code, body, ended = _transfer(url, headers or {}, redirects)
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


class _Door:
    """What the link decoder gets in place of its own web client: the same questions, asked through _send."""

    def get(self, url, follow_redirects=False):
        return self._ask(url, {})

    def post(self, url, headers, content):
        return self._ask(url, headers, "POST", content if isinstance(content, bytes) else content.encode())

    @staticmethod
    def _ask(url, headers, method="GET", content=None):
        a = _send(url, headers, method, content)
        if a.code in ("ROBOTS", "ROBOTS_UNKNOWN"):
            raise Failed(a.code)

        def raise_for_status():
            if a.code:
                raise ValueError
        return types.SimpleNamespace(is_redirect=a.status in HOPS, is_success=a.code is None, headers=a.headers,
                                     text=a.body.decode("utf-8", "replace"), raise_for_status=raise_for_status)

    def close(self):
        pass


def _address(link: str) -> str:
    """The publisher's own address, or Failed. What is no web address at all is refused at the door (_send)."""
    if urllib.parse.urlsplit(robots.address(link) or "").hostname == "news.google.com":
        got, code = None, "LINK_NOT_DECODED"
        with quiet():
            try:
                from googlenewsdecoder import GoogleDecoder
                with GoogleDecoder() as decoder:
                    decoder.close()
                    decoder.client = _Door()
                    r = decoder.decode_google_news_url(link)
                got = r.get("decoded_url") if r.get("success") else None
            except Failed as exc:
                code = exc.args[0]
            except Exception:
                got = None
        if not isinstance(got, str) or urllib.parse.urlsplit(robots.address(got) or "").hostname in (None, "news.google.com"):
            raise Failed(code)
        return _address(got)
    if VIDEO.search(link):
        raise Failed("LINK_REFUSED")
    return link


def _wiki(params: dict) -> tuple[dict, bool]:
    """One question to Wikipedia's API: (its answer, was the transfer's end proven). The key goes to Wikipedia only:
    wiki_http gives it for no other address, and a redirect is not followed. A limit is a failure, not a wait."""
    import wiki_http
    url = WIKI_API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    body, ended = fetch(url, wiki_http.headers(url, AGENT), redirects=0)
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
