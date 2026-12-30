"""D124, the research AI, stage 2 (his decisions 2026-12-22): W1-W21 and W29-W38 of docs/P1_RESEARCH_AI.md, part III
(W22-W28, W30-W32 are in test_measure.py and test_completeness.py). Invented pages from a server on this machine: they
prove the rules, never that a real site is read."""
import contextlib
import gzip
import http.server
import io
import json
import socket
import os
import logging
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
import unittest
import urllib.parse
import warnings
import zlib
from pathlib import Path
from unittest import mock

import clean_env  # noqa: F401  (before any module of src/)
import test_v2_p1 as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
with contextlib.redirect_stdout(io.StringIO()):
    import dossier as D  # noqa: E402
    import investigate as I  # noqa: E402
    import script as S  # noqa: E402
    import source_reader as R  # noqa: E402
    import wiki_http  # noqa: E402

import urllib3  # noqa: E402

SAFE_POOL, PUBLIC, REAL_LOOK = R._pool, R._public, socket.getaddrinfo
CANARY = "zxqcanary"
LAST = "The correction came at the very end: Marsh never said the word."


def lines(n):
    return [f"In game {i} Jaylen Stone scored {i % 40 + 3} points and then spoke about coach Bill Marsh for {i % 7 + 2} minutes." for i in range(n)]


def page(paragraphs, head="", tail="", end="</body></html>"):
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return f"<html><head><title>A story</title>{head}</head><body><article><h1>A story</h1>{body}</article>{tail}{end}".encode()


def ld(x, raw=False):
    return f'<script type="application/ld+json">{x if raw else json.dumps(x)}</script>'


def packed(data, wbits):
    z = zlib.compressobj(wbits=wbits)
    return z.compress(data) + z.flush()


def chunk(*parts, end=b"0\r\n\r\n"):
    return b"".join(b"%x\r\n" % len(p) + p + b"\r\n" for p in parts) + end


class Decoder:
    """In place of the link decoder: it answers what it was told to."""

    def __init__(self, r):
        self.r = r

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def close(self):
        pass

    def decode_google_news_url(self, link):
        return self.r


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        srv = self.server
        srv.every.append((self.command, self.headers["Host"].split(":")[0], self.path))
        if self.path != "/robots.txt":
            srv.seen.append((self.path, dict(self.headers)))
        answer = srv.pages.get((self.headers["Host"].split(":")[0], self.path)) or srv.pages.get(self.path.split("?")[0])
        if callable(answer):
            answer = answer(self)
        status, headers, body = answer or (404, {}, b"gone")
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(body)
        self.close_connection = True

    def do_POST(self):
        self.server.sent = self.rfile.read(int(self.headers["Content-Length"]))
        self.do_GET()


class Local(unittest.TestCase):
    """A server on this machine; the safe pool, which refuses such an address, is tested by itself (W8, W9). `seen` holds the
    pages it was asked for, `every` all requests, robots.txt too; without a page of that name it answers 404."""

    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.pages, self.srv.seen, self.srv.every = {}, [], []
        R._known.clear()
        self.addCleanup(R._known.clear)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"
        for p in (mock.patch.object(R, "_pool", urllib3.PoolManager), mock.patch.object(R, "SILENCE", 5)):
            p.start()
            self.addCleanup(p.stop)

    def put(self, path, body, headers=None, status=200, length=True):
        h = dict(headers or {})
        if length and "Transfer-Encoding" not in h:
            h.setdefault("Content-Length", str(len(body)))
        self.srv.pages[path] = (status, h, body)
        return self.base + path

    def read(self, *a, **kw):
        got = R.article({"link": self.put("/a", *a, **kw)})
        self.assertEqual(len(got), 1)
        self.assertIsNone(D.reading_problem(got[0]["reading"], got[0].get("text")))
        return got[0]["reading"], got[0].get("text")

    def is_failed(self, code, *a, **kw):
        reading, text = self.read(*a, **kw)
        self.assertEqual((reading["status"], reading["reasons"], text, reading["chars"], reading["text_sha256"]), ("FAILED", [code], None, 0, None))

    def is_whole(self, *a, text=LAST, **kw):
        reading, got = self.read(*a, **kw)
        self.assertEqual((reading["status"], reading["reasons"]), ("NO_CUT_FOUND", []))
        self.assertIn(text, got)


class Article(Local):
    def test_w1_a_long_article_comes_whole(self):
        for n in (80, 700):
            body = lines(n) + [LAST]
            reading, text = self.read(page(body))
            self.assertGreater(len(text), 6000 if n == 80 else 60000)
            self.assertTrue(text.rstrip().endswith(LAST))
            self.assertTrue(all(x in text for x in body))
            self.assertEqual((reading["status"], reading["chars"], reading["text_sha256"]), ("NO_CUT_FOUND", len(text), D.text_hash(text)))
            self.assertTrue(reading["read_at"].endswith("+04:00"))

    def test_w2_nothing_is_printed_or_logged(self):
        """The word stands in the address, the title and the text; a handler of the whole program's log is listening."""
        words = page([f"{CANARY} said it."] + lines(5))
        self.put(f"/{CANARY}/whole", words)
        self.put(f"/{CANARY}/cut", words[:200], {"Content-Length": "5000"})
        self.put(f"/{CANARY}/missing", words, status=404)
        self.put(f"/{CANARY}/pack", gzip.compress(words)[:60], {"Content-Encoding": "gzip"})
        self.put(f"/{CANARY}/junk", b"\xff\xfe" + CANARY.encode(), {"Content-Encoding": "deflate"})
        out, log = io.StringIO(), io.StringIO()
        handler = logging.StreamHandler(log)
        logging.getLogger().addHandler(handler)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        old = logging.getLogger().level
        logging.getLogger().setLevel(logging.DEBUG)
        self.addCleanup(logging.getLogger().setLevel, old)
        links = [f"{self.base}/{CANARY}/{x}" for x in ("whole", "cut", "missing", "pack", "junk")]
        links += [f"http://127.0.0.1:9/{CANARY}", f"ftp://x.example/{CANARY}", f"https://news.google.com/rss/articles/{CANARY}"]
        real = socket.getaddrinfo

        def look(host, *a, **kw):                                                   # nobody outside is asked (D134): such a name has no address
            if host == "news.google.com":
                raise socket.gaierror(-2, f"no {CANARY}")
            return real(host, *a, **kw)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), warnings.catch_warnings(record=True) as warned, \
                mock.patch.object(socket, "getaddrinfo", look), \
                mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(GoogleDecoder=self.loud)}):
            warnings.simplefilter("always")
            got = [R.article({"link": x})[0] for x in links]
            for x in links[1:]:
                try:
                    R.fetch(x) if x.startswith("http") else R._address(x)
                except R.Failed as exc:
                    traceback.print_exc()
                    self.assertIsNone(exc.__context__)              # no error that names the address hangs on it
            print(repr(R.Failed("NO_ANSWER")))
        self.assertEqual([g["reading"]["status"] for g in got], ["NO_CUT_FOUND"] + ["FAILED"] * 7)
        self.assertIn(CANARY, got[0]["text"])
        said = out.getvalue() + log.getvalue() + "".join(str(w.message) for w in warned) + repr([g["reading"] for g in got])
        self.assertNotIn(CANARY, said)
        self.assertNotIn("127.0.0.1", said)
        logging.getLogger("x").warning("the log works again")
        self.assertIn("the log works again", log.getvalue())

    @staticmethod
    def loud():
        print(CANARY)
        logging.getLogger("decoder").error(CANARY)
        raise OSError(CANARY)

    def test_w3_a_broken_transfer_gives_nothing(self):
        whole = page(lines(60) + [LAST])
        self.is_failed("TRANSFER_CUT", whole[:3000], {"Content-Length": str(len(whole))})
        self.assertEqual(len(self.srv.seen), 2)
        link, answers = self.put("/a", whole), [(200, {"Content-Length": str(len(whole))}, x) for x in (whole[:3000], whole)]
        self.srv.pages["/a"] = lambda _: answers.pop(0)
        self.assertEqual(R.article({"link": link})[0]["reading"]["status"], "NO_CUT_FOUND")      # the second chance
        self.is_failed("TRANSFER_CUT", chunk(whole[:3000], end=b""), {"Transfer-Encoding": "chunked"})

    def test_w4_an_unannounced_end_is_never_proven(self):
        whole = page(lines(60) + [LAST])
        for body, marks in ((whole[:3000], []), (whole, ["HTML_END_SEEN"]), (whole[:3000] + b"</p></article></body></html>\n", ["HTML_END_SEEN"])):
            reading, text = self.read(body, length=False)
            self.assertEqual((reading["status"], reading["reasons"], reading["marks"]), ("UNPROVEN", ["TRANSFER_END_UNPROVEN"], marks))
            self.assertTrue(text)

    def test_w29_only_length_or_a_closed_chunked_transfer_proves_the_end(self):
        whole = page(lines(60) + [LAST])
        self.is_whole(whole)
        self.is_whole(page(lines(60) + [LAST], end=""))                             # no closing tag, and no matter
        self.is_whole(chunk(whole[:999], whole[999:]), {"Transfer-Encoding": "chunked"})
        # every word and </html> arrived, only the closing part did not
        self.is_failed("TRANSFER_CUT", chunk(whole, end=b""), {"Transfer-Encoding": "chunked"})
        for body in (gzip.compress(whole), whole):
            self.is_failed("ENCODING_NOT_SUPPORTED", chunk(body), {"Transfer-Encoding": "gzip, chunked"})

    def test_w5_a_page_its_publisher_calls_locked(self):
        body = lines(8) + [LAST]
        full = {"@type": "NewsArticle", "articleBody": " ".join(body)}
        marks = (ld({**full, "isAccessibleForFree": False}), ld({**full, "hasPart": {"@type": "WebPageElement", "isAccessibleForFree": False}}),
                 ld({"@graph": [{**full, "isAccessibleForFree": "False"}]}), ld([{**full, "isAccessibleForFree": "http://schema.org/False"}]),
                 ld('{"isAccessibleForFree" : false, broken', raw=True), '<meta itemprop="isAccessibleForFree" content="false">')
        for head in marks:
            reading, text = self.read(page(body, head))
            self.assertEqual((reading["status"], reading["reasons"]), ("PARTIAL", ["PUBLISHER_SAYS_LOCKED"]), head)
            self.assertIn(LAST, text)                                              # all of it seen, and still no exception
        for head in (ld({**full, "isAccessibleForFree": True}), ld({**full, "isAccessibleForFree": "true"}), '<meta itemprop="isAccessibleForFree" content="true">'):
            self.is_whole(page(body, head))
        reading, _ = self.read(page(body, marks[0]), length=False)                 # the stricter status, both reasons
        self.assertEqual((reading["status"], reading["reasons"]), ("PARTIAL", ["TRANSFER_END_UNPROVEN", "PUBLISHER_SAYS_LOCKED"]))

    def test_w6_the_body_the_page_declares(self):
        body = lines(8) + [LAST]
        told = ld({"@type": "NewsArticle", "articleBody": " ".join(body)})
        self.is_whole(page(body, told))
        for shown, status, why in ((body[:-1], "PARTIAL", "BODY_END_MISSING"), (body[:4], "PARTIAL", "BODY_END_MISSING"),
                                   (body[:3] + body[4:], "UNPROVEN", "BODY_SENTENCE_MISSING")):
            reading, _ = self.read(page(shown, told))
            self.assertEqual((reading["status"], reading["reasons"]), (status, [why]))
        self.is_whole(page(body, ld('{"articleBody": "never closed', raw=True)))   # a broken field says nothing
        self.is_whole(page(body, ld({"articleBody": "<p>" + "</p> <p>".join(body).replace("Marsh", "&#77;arsh") + "</p>"})))

    def test_w7_a_readers_comment_is_no_article(self):
        for tail in ("<div class='comments' id='comments'><h3>Comments</h3><div class='comment'><p>Some reader wrote that Stone is finished in Boston.</p></div></div>",
                     "<section id='comments'><ul class='comment-list'><li class='comment'><p>Some reader wrote that Stone is finished in Boston.</p></li></ul></section>"):
            _, text = self.read(page(lines(8) + [LAST], tail=tail))
            self.assertIn(LAST, text)
            self.assertNotIn("Some reader", text)

    def test_w8_a_bad_certificate_is_a_no(self):
        """The real safe pool against a server with a certificate nobody signed: refused, and never asked again unprotected."""
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with tempfile.TemporaryDirectory() as tmp:                                 # made here and thrown away: no key is kept
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                            "-keyout", f"{tmp}/k", "-out", f"{tmp}/c"], check=True, capture_output=True)
            ctx.load_cert_chain(f"{tmp}/c", f"{tmp}/k")
        self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True)
        self.srv.handle_error = lambda *a: None
        self.put("/a", page([LAST]))
        link = f"https://localhost:{self.srv.server_port}/a"

        with mock.patch.object(R, "_pool", SAFE_POOL), mock.patch.object(R, "_public", lambda ip: True):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["ROBOTS_UNKNOWN"])      # not even its robots.txt
        self.assertEqual(self.srv.every, [])
        R._known.clear()
        with mock.patch.object(R, "_pool", lambda: urllib3.PoolManager(cert_reqs="CERT_NONE")), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.assertEqual(R.article({"link": link})[0]["reading"]["status"], "NO_CUT_FOUND")         # the server itself works

    def test_w9_addresses_that_are_not_read(self):
        with mock.patch.object(R, "_pool", SAFE_POOL):                              # the real one: no address inside a network
            link = self.put("/a", page([LAST]))
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["ROBOTS_UNKNOWN"])
            self.assertEqual(self.srv.every, [])
        R._known.clear()
        hop = self.srv.pages["/hop"] = (302, {"Location": "/a", "Content-Length": "0"}, b"")
        self.assertTrue(hop)
        self.assertEqual(R.article({"link": self.base + "/hop"})[0]["reading"]["status"], "NO_CUT_FOUND")
        self.srv.seen.clear()
        for link in ("https://www.youtube.com/watch?v=1", "https://youtu.be/1", "file:///etc/passwd", "ftp://x.example/a", "https:///a", "http://[broken", ""):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["LINK_REFUSED"], link)
        for answer in ({"success": False}, {"success": True, "decoded_url": "https://news.google.com/x"}, {"success": True}):
            with mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(GoogleDecoder=lambda r=answer: Decoder(r))}):
                self.assertEqual(R.article({"link": "https://news.google.com/rss/1"})[0]["reading"]["reasons"], ["LINK_NOT_DECODED"])
        with mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(GoogleDecoder=lambda: Decoder({"success": True, "decoded_url": self.base + "/a"}))}):
            self.assertEqual(R.article({"link": "https://news.google.com/rss/1"})[0]["reading"]["status"], "NO_CUT_FOUND")
        self.assertEqual(len(self.srv.seen), 1)
        x = I.Investigation(R.handlers())                                           # a link the AI made up
        x.start_round()
        self.assertEqual(x.run([T.req("article_read", link=self.base + "/a")])[0]["why"], "no earlier search returned this link")
        self.assertEqual(len(self.srv.seen), 1)

    def test_w10_one_dead_site_stops_nothing(self):
        good, dead = self.put("/a", page([LAST])), "http://127.0.0.1:9/x"
        x = I.Investigation({**R.handlers(), "news_search": lambda p: [{"title": "t", "link": k} for k in (dead, good)]})
        x.start_round()
        rows = x.run([T.req("news_search", query="a", days=3), T.req("article_read", link=dead), T.req("article_read", link=good),
                      T.req("stats", team="76ers"), T.req("archive", person="Jaylen Stone")])
        self.assertEqual([(r["result"], r["why"]) for r in rows], [("ran", None), ("failed", "ROBOTS_UNKNOWN"), ("ran", None)] + [("refused", "no handler for this type")] * 2)
        self.assertEqual({k: r["status"] for k, r in x.readings.items()}, {dead: "FAILED", good: "NO_CUT_FOUND"})
        self.assertEqual((set(x.texts), x.articles_left), ({good}, I.ARTICLES - 2))
        self.assertNotIn(LAST, json.dumps(rows))                                   # W27: the log holds no text

    def test_w11_a_page_over_the_limit_is_refused_not_cut(self):
        whole = page(lines(60) + [LAST])
        with mock.patch.object(R, "MAX_BYTES", len(whole) - 1):
            self.is_failed("TOO_LARGE", whole)
            self.is_failed("TOO_LARGE", gzip.compress(whole), {"Content-Encoding": "gzip"})       # small on the way, too large unpacked
            self.is_failed("TOO_LARGE", packed(whole, -15), {"Content-Encoding": "deflate"})
        with mock.patch.object(R, "MAX_BYTES", len(whole)):
            self.is_whole(whole)
            self.is_whole(gzip.compress(whole), {"Content-Encoding": "gzip"})

    def test_w12_an_error_page_is_no_article(self):
        for status in (404, 403, 429, 503, 206):
            self.is_failed("BAD_STATUS", page(lines(8) + [LAST]), {"Retry-After": "60"}, status=status)
        self.assertEqual(len(self.srv.seen), 5)                                    # a clear answer is not asked twice
        self.is_failed("NO_TEXT", b"<html><body></body></html>")

    def test_w13_a_dead_search_is_not_an_empty_one(self):
        google = self.base + "/rss?q={q}+when:{days}d"
        import evergreen
        rss = b'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>%s</channel></rss>'
        item = b"<item><title>Stone talks - Boston Paper</title><link>https://n.example/1</link></item>"
        ask = [T.req("news_search", query="stone", days=3)]
        with mock.patch.object(evergreen, "GOOGLE", google):
            for body, want in ((rss % item, ("ran", None, 1)), (rss % b"", ("ran", None, 0)), (None, ("failed", "BAD_STATUS", 0)), (b"not xml <<", ("failed", "NO_ANSWER", 0))):
                self.srv.pages["/rss"] = body and (200, {"Content-Length": str(len(body))}, body)
                x = I.Investigation(R.handlers())
                x.start_round()
                row = x.run(ask)[0]
                self.assertEqual((row["result"], row["why"], row["found"]), want)
        import feedparser
        with mock.patch.object(evergreen, "GOOGLE", "http://127.0.0.1:9/?q={q}&d={days}"), self.assertRaises(I.Failed):
            I.google_news({"query": "stone", "days": 3}, feedparser.parse)         # the handler without this reader


class Packed(Local):
    """W34-W37: the announced length always fits to the byte, so the transfer is whole; only the packed stream may not be."""

    def cases(self, name, good, bad):
        for body in good:
            self.is_whole(body, {"Content-Encoding": name})
        for code, body in bad:
            self.is_failed(code, body, {"Content-Encoding": name})
            self.is_failed(code, chunk(body), {"Content-Encoding": name, "Transfer-Encoding": "chunked"})

    def test_w34_gzip(self):
        whole = page(lines(60) + [LAST])
        g, a, b = gzip.compress(whole), gzip.compress(whole[:2000]), gzip.compress(whole[2000:])
        crc, size = bytearray(g), bytearray(g)
        crc[-8] ^= 1
        size[-1] ^= 1
        for name in ("gzip", "x-gzip", "GZIP"):
            self.cases(name, (g, a + b), (
                ("BODY_UNFINISHED", g[:len(g) // 2]), ("BODY_UNFINISHED", g[:-8]), ("BODY_UNFINISHED", g[:-3]), ("BODY_DAMAGED", bytes(crc)),
                ("BODY_DAMAGED", bytes(size)), ("BODY_UNFINISHED", a + b[:-20]), ("BODY_UNFINISHED", a + b[:-8]), ("BODY_DAMAGED", g + b"xx"),
                ("BODY_DAMAGED", g + bytes(8)), ("BODY_UNFINISHED", b"")))

    def test_w35_deflate_in_both_forms(self):
        whole = page(lines(60) + [LAST])
        z, raw = packed(whole, 15), packed(whole, -15)
        adler = bytearray(z)
        adler[-1] ^= 1
        self.cases("deflate", (z, raw), (
            ("BODY_UNFINISHED", z[:len(z) // 2]), ("BODY_UNFINISHED", z[:-4]), ("BODY_UNFINISHED", z[:-1]), ("BODY_DAMAGED", bytes(adler)),
            ("BODY_DAMAGED", z + b"x"), ("BODY_UNFINISHED", raw[:len(raw) // 2]), ("BODY_UNFINISHED", raw[:-1]), ("BODY_DAMAGED", raw + b"x"),
            ("BODY_UNFINISHED", b"")))

    def test_w36_what_nobody_here_unpacks(self):
        whole = page(lines(60) + [LAST])
        self.is_whole(whole, {"Content-Encoding": "identity"})
        asked = self.srv.seen[-1][1]
        self.assertEqual(asked["Accept-Encoding"], "gzip,deflate")
        with mock.patch.object(urllib3.PoolManager, "request", autospec=True, side_effect=urllib3.PoolManager.request) as sent:
            self.is_whole(gzip.compress(whole), {"Content-Encoding": "gzip"})
        self.assertEqual((sent.call_args.kwargs["decode_content"], sent.call_args.kwargs["preload_content"]), (False, False))     # raw bytes only
        for name, body in (("br", b"\x1b\x00" + whole), ("zstd", b"\x28\xb5\x2f\xfd" + whole), ("snappy", whole),
                           ("gzip, gzip", gzip.compress(gzip.compress(whole))), ("gzip, br", gzip.compress(whole)),
                           ("gzip", gzip.compress(gzip.compress(whole))),                # one layer named, two there
                           ("", gzip.compress(whole)), ("", gzip.compress(whole)[:-9]), ("", b"\x28\xb5\x2f\xfd" + whole)):      # packed, not said
            self.is_failed("ENCODING_NOT_SUPPORTED", body, {"Content-Encoding": name} if name else {})
        for name in ("gzip", "deflate"):
            self.is_failed("BODY_DAMAGED", whole, {"Content-Encoding": name})      # said to be packed, plain text inside

    def test_w37_half_a_text_goes_nowhere(self):
        """The word unpacks well before the break: it still reaches neither the research nor a record, the log or an error."""
        body = page([f"{CANARY} said that he wants to leave Boston this summer."] + lines(300))
        g = gzip.compress(body, 1)
        half = g[:len(g) // 2]
        self.assertIn(CANARY.encode(), zlib.decompressobj(31).decompress(half))
        link = self.put("/a", half, {"Content-Encoding": "gzip"})
        x = I.Investigation({**R.handlers(), "news_search": lambda p: [{"title": "t", "link": link}]})
        x.start_round()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rows = x.run([T.req("news_search", query="a", days=3), T.req("article_read", link=link)])
            try:
                R.fetch(link)
            except R.Failed as exc:
                traceback.print_exc()
                self.assertEqual((exc.args, exc.__context__), (("BODY_UNFINISHED",), None))
        self.assertEqual((rows[1]["result"], rows[1]["why"], x.texts, x.readings[link]["status"]), ("failed", "BODY_UNFINISHED", {}, "FAILED"))
        self.assertNotIn(CANARY, json.dumps([x.log, x.readings, x.items]) + out.getvalue())
        d = T.good()
        d["evidence"][0]["quotes"] = [{"sid": "s1", "text": f"{CANARY} said that he wants to leave Boston this summer"}]
        self.assertIn("quote", {c for c, _, _ in D.check(d, {**T.TEXTS, **x.texts})})


class Wikipedia(Local):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(R, "WIKI_API", self.base + "/w/api.php")
        p.start()
        self.addCleanup(p.stop)

    def api(self, x, headers=None, **kw):
        body = json.dumps(x).encode() if not isinstance(x, bytes) else x
        self.put("/w/api.php", body, headers, **kw)

    def hits(self, n):
        rows = [{"ns": 0, "title": f"Page {i} & more", "pageid": i, "snippet": f'a <span class="searchmatch">Stone</span> &amp; {i}', "timestamp": "2026-12-01T00:00:00Z"}
                for i in range(1, n + 1)]
        self.api({"batchcomplete": True, "query": {"search": rows, "pages": [{"pageid": r["pageid"], "title": r["title"], "lastrevid": 1000 + r["pageid"]} for r in rows[::-1]]}})

    def asked(self, n=-1):
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.srv.seen[n][0]).query).items()}

    def run_(self, query, kind="wiki", **kw):
        x = I.Investigation(R.handlers())
        x.start_round()
        return x, x.run([T.req(kind, **(kw or {"query": query}))])[0]

    def test_w18_the_ais_own_words(self):
        self.hits(1)
        for said, sent in (("Jaylen Stone rookie season", "Jaylen Stone rookie season"), ('"Stone" intitle:Marsh -bench', "Stone intitle Marsh bench"),
                           ("Stone NOT Marsh OR bench", "Stone not Marsh or bench")):
            self.run_(said)
            self.assertEqual((self.asked()["srsearch"], self.asked()["gsrsearch"]), (sent, sent))

    def test_w19_every_candidate_with_its_revision_and_no_choice(self):
        self.hits(3)
        x, row = self.run_("Stone")
        self.assertEqual((row["result"], row["found"], len(x.links)), ("ran", 3, 3))
        self.assertEqual([(i["title"], i["summary"]) for i in x.items], [(f"Page {n} & more", f"a Stone & {n}") for n in (1, 2, 3)])
        self.assertEqual(x.items[0]["link"], "https://en.wikipedia.org/w/index.php?title=Page_1_%26_more&oldid=1001")
        self.assertTrue(all(R.WIKI_PAGE.fullmatch(i["link"]) for i in x.items))

    def test_w33_ten_at_most_and_a_single_one_is_not_opened(self):
        for n, want in ((25, 10), (1, 1)):
            self.hits(n)
            self.srv.seen.clear()
            x, row = self.run_("Stone")
            self.assertEqual((row["found"], x.texts, x.readings, x.articles_left), (want, {}, {}, I.ARTICLES))
            self.assertEqual(len(self.srv.seen), 1)
            self.assertEqual((self.asked()["srlimit"], self.asked()["gsrlimit"]), ("10", "10"))

    def body(self, revid=1001, last=LAST):
        text = "<h2>Early life</h2>" + "".join(f"<p>{x}</p>" for x in lines(120)) + f"<h2>Dispute</h2><p>{last}</p>"
        return {"parse": {"title": "Page 1", "pageid": 1, "revid": revid, "text": text}}

    def test_w20_exactly_the_revision_the_search_gave(self):
        self.hits(2)
        x, _ = self.run_("Stone")
        link = x.items[0]["link"]
        self.api(self.body())
        row = x.run([T.req("article_read", link=link)])[0]
        self.assertEqual((row["result"], self.asked()["action"], self.asked()["oldid"]), ("ran", "parse", "1001"))
        self.assertIn(LAST, x.texts[link])
        self.assertGreater(len(x.texts[link]), 6000)
        self.assertEqual((x.readings[link]["status"], x.readings[link]["revision"], x.articles_left), ("NO_CUT_FOUND", 1001, I.ARTICLES - 1))
        self.api(self.body(revid=2002))
        other = x.items[1]["link"]
        self.assertEqual(x.run([T.req("article_read", link=other)])[0]["why"], "OTHER_REVISION")
        self.assertNotIn(other, x.texts)

    def test_w21_a_limit_an_error_and_nothing_found(self):
        out = io.StringIO()
        with mock.patch.object(wiki_http, "TOKEN", [CANARY]), mock.patch.object(wiki_http, "is_wiki", lambda u: True), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rows = []
            for x, kw in (({"x": 1}, {"status": 429, "headers": {"Retry-After": "30"}}), ({"error": {"code": "ratelimited"}}, {}), (b"{half", {}),
                          ({"query": {"search": [{"title": "a", "pageid": 1}], "pages": []}}, {}), ({"batchcomplete": True}, {}),
                          ({"batchcomplete": True, "query": {"search": []}}, {})):
                self.api(x, **kw)
                rows.append(self.run_("Stone")[1])
        self.assertEqual([(r["result"], r["why"]) for r in rows], [("failed", "BAD_STATUS")] + [("failed", "API_ERROR")] * 3 + [("ran", None)] * 2)
        self.assertEqual({r["found"] for r in rows}, {0})
        self.assertEqual(self.srv.seen[0][1]["Authorization"], f"Bearer {CANARY}")          # it was really in use
        self.assertNotIn(CANARY, out.getvalue() + json.dumps(rows))

    def test_w38_the_same_transfer_rules_and_the_key_stays_home(self):
        whole = json.dumps(self.body()).encode()
        g = gzip.compress(whole)
        link = "https://en.wikipedia.org/w/index.php?title=Page_1&oldid=1001"
        for body, kw, want in ((g, {}, "NO_CUT_FOUND"), (g[:len(g) // 2], {}, "FAILED"), (g, {"length": False}, "UNPROVEN")):
            self.api(body, {"Content-Encoding": "gzip"}, **kw)
            self.assertEqual(R.article({"link": link})[0]["reading"]["status"], want)
        self.srv.seen.clear()
        self.put("/elsewhere", whole)
        self.srv.pages["/w/api.php"] = (302, {"Location": self.base.replace("127.0.0.1", "localhost") + "/elsewhere", "Content-Length": "0"}, b"")
        with mock.patch.object(wiki_http, "TOKEN", [CANARY]), mock.patch.object(wiki_http, "is_wiki", lambda u: True):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["BAD_STATUS"])
        self.assertEqual([p.split("?")[0] for p, _ in self.srv.seen], ["/w/api.php"])          # nobody else was asked at all
        with mock.patch.object(wiki_http, "TOKEN", [CANARY]):                      # and an article's own site never gets it
            R.article({"link": self.put("/a", page([LAST]))})
        self.assertNotIn("Authorization", self.srv.seen[-1][1])


def rules(*rows, who="*"):
    return "\n".join([f"User-agent: {who}", *rows]).encode()


class Addresses(Local):
    """D131: the address that is looked at is the address that is called, and only one of the open internet. `called` holds
    every connection a listener here took, also one that sent nothing."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(R, "_pool", SAFE_POOL)
        p.start()
        self.addCleanup(p.stop)
        self.called, self.port, self.asked = [], self.srv.server_port, []
        for ip in ("127.0.0.1", "127.0.0.71", "127.0.0.72"):
            self.listen(ip)

    def listen(self, ip, family=socket.AF_INET):
        outer = self

        class Srv(http.server.ThreadingHTTPServer):
            address_family = family

            def get_request(self):
                got = super().get_request()
                outer.called.append(ip)
                return got

            def handle_error(self, *a):
                pass
        if ip == "127.0.0.1":
            self.srv.get_request = lambda real=self.srv.get_request: (real(), self.called.append(ip))[0]
            return self.srv
        srv = Srv((ip, self.port), Handler)
        srv.pages, srv.seen, srv.every = self.srv.pages, self.srv.seen, self.srv.every
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def only(self, *open_):
        p = mock.patch.object(R, "_public", lambda ip: ip in open_)
        p.start()
        self.addCleanup(p.stop)

    def names(self, *answers):
        """The name servers of this test: each question gets the next answer, the last one stays. A number needs no server."""
        left, real = list(answers), REAL_LOOK
        self.asked.clear()

        def ask(host, port, *a, **kw):
            if host.startswith("127.") or ":" in host:
                return real(host, port, *a, **kw)
            self.asked.append(host)
            now = left.pop(0) if len(left) > 1 else left[0]
            if isinstance(now, Exception):
                raise now
            return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port) + ((0, zone) if ":" in ip else ()))
                    for ip, zone in ((x, 0) if isinstance(x, str) else x for x in now)]
        p = mock.patch.object(socket, "getaddrinfo", ask)
        p.start()
        self.addCleanup(p.stop)

    def go(self, host="site.example", path="/a"):
        R._known.clear()
        self.called.clear()
        self.srv.every.clear()
        got = R.article({"link": f"http://{host}:{self.port}{path}"})[0]["reading"]
        time.sleep(0.05 if got["status"] == "FAILED" else 0)                       # a call that sent nothing is counted a moment later
        return (got["reasons"] or ["OK"])[0] if got["status"] == "FAILED" else "OK"

    def test_what_is_public(self):
        for ip in ("8.8.8.8", "1.1.1.1", "151.101.1.140", "185.15.59.224", "192.0.1.1", "192.88.98.1", "223.255.255.254", "168.63.129.15", "168.63.129.17", "168.63.128.16", "2606:4700::1111", "2a02:ec80:300:ed1a::1", "2001:4860:4860::8888",
        "2001:200::1", "2a04:4e42::396", "2003::1", "2400:cb00::1"):
            self.assertTrue(PUBLIC(ip), ip)
        for ip in ("0.0.0.0", "0.1.2.3", "10.0.0.8", "100.64.0.1", "100.127.255.254", "127.0.0.1", "127.9.9.9", "169.254.169.254", "172.16.0.1", "172.31.255.254", "192.0.0.1",
        "192.0.0.9", "192.0.0.10", "192.0.0.170", "192.0.2.1", "192.88.99.1", "192.168.1.1", "198.18.0.1", "198.19.255.254", "198.51.100.1", "203.0.113.1", "224.0.0.1",
        "239.255.255.250", "240.0.0.1", "255.255.255.255", "168.63.129.16",
        "::", "::1", "::127.0.0.1", "::8.8.8.8", "::ffff:127.0.0.1", "::ffff:10.0.0.8", "::ffff:8.8.8.8", "::ffff:168.63.129.16", "64:ff9b::a83f:8110", "::ffff:0:7f00:1", "64:ff9b::7f00:1", "64:ff9b::808:808", "64:ff9b:1::1", "100::1",
        "2001::1", "2001:0:7f00:1::1", "2001:1::1", "2001:2::1", "2001:3::1", "2001:4:112::1", "2001:10::1", "2001:20::1", "2001:30::1", "2001:1ff::1", "2001:db8::1", "2002::1",
        "2002:7f00:1::1", "2002:808:808::1", "3ffe::1", "3fff::1", "4000::1", "5f00::1", "fc00::1", "fd00:ec2::254", "fe80::1", "fec0::1", "ff02::1", "ff0e::1",
        "fe80::1%eth0", "2606:4700::1111%eth0", "", "localhost", "1", "0x7f.1", "010.0.0.1", "8.8.8.8 ", "8.8.8", "[::1]"):
            self.assertFalse(PUBLIC(ip), ip)

    def test_a_public_address_is_read(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.71", "127.0.0.72")
        self.names(["127.0.0.71", "127.0.0.72"])
        self.assertEqual((self.go(), self.called), ("OK", ["127.0.0.71"] * 2))                              # robots.txt and the page
        self.assertEqual({h for _, h, _ in self.srv.every}, {"site.example"})                               # by its name

    def test_an_inner_address_is_not_even_called(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.71", "127.0.0.72")
        for answer in (["127.0.0.1"], ["127.0.0.71", "127.0.0.1"], ["127.0.0.1", "127.0.0.71"], ["127.0.0.71", "::1"], ["::ffff:127.0.0.71"], ["127.0.0.71", "64:ff9b::7f00:1"], [("127.0.0.71", 0), ("::1", 2)]):
            self.names(answer)
            self.assertEqual((self.go(), self.called), ("ROBOTS_UNKNOWN", []), answer)
        with mock.patch.object(R, "_public", PUBLIC):
            for host in ("127.0.0.1", "[::1]", "[::ffff:127.0.0.1]"):                                       # a number in the link itself
                self.assertEqual((self.go(host), self.called), ("ROBOTS_UNKNOWN", []), host)
            with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                for host in ("2130706433", "0x7f.1", "0177.0.0.1", "127.1", "0"):                           # however it is written
                    self.assertEqual((self.go(host), self.called), ("ROBOTS_UNKNOWN", []), host)

    def test_the_platform_under_the_machine(self):
        """168.63.129.16, Azure's own (his decision 2026-12-23): no call goes out, whoever names it."""
        calls, here = [], socket.create_connection
        self.put("/a", page([LAST]))
        self.srv.pages["/hop"] = (302, {"Location": "http://platform.example/a", "Content-Length": "0"}, b"")
        self.srv.pages["old.example", "/robots.txt"] = (302, {"Location": "http://platform.example/robots.txt", "Content-Length": "0"}, b"")

        def call(at, *a, **kw):                                                                             # 8.8.8.9 stands for a site of the open internet
            calls.append(at[0])
            return here(("127.0.0.71", self.port), 5)
        bad, good = ["168.63.129.16"], ["8.8.8.9"]
        with mock.patch.object(urllib3.util.connection, "create_connection", call), mock.patch.object(socket.socket, "getpeername", lambda s: ("8.8.8.9", 80)):
            for answer in (bad, good + bad, bad + good, bad + ["2606:4700::1111"]):
                for path in ("/a", "/robots.txt"):
                    self.names(answer)
                    self.assertEqual((self.go(path=path), calls, self.called), ("ROBOTS_UNKNOWN", [], []), answer)
            for host in ("168.63.129.16", "[::ffff:168.63.129.16]", "[::ffff:a83f:8110]"):
                with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                    self.assertEqual((self.go(host), calls), ("ROBOTS_UNKNOWN", []), host)
            with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                for host in ("2822734096", "0xa83f8110", "168.63.33040", "0250.077.0201.020"):              # the same number, written otherwise
                    self.assertEqual((self.go(host), calls), ("ROBOTS_UNKNOWN", []), host)
            for path, host, answers, why in (("/hop", "site.example", (good, good, bad), "ROBOTS_UNKNOWN"),  # a page that sends there
                                             ("/a", "old.example", (good, bad), "ROBOTS_UNKNOWN"),          # a robots.txt that sends there
                                             ("/a", "site.example", (good, bad), "NO_ANSWER")):             # a name that changes its answer
                calls.clear()
                self.names(*answers)
                self.assertEqual((self.go(host, path), set(calls)), (why, {"8.8.8.9"}), (host, path))
            calls.clear()
            self.names(good)
            self.assertEqual((self.go(), calls), ("OK", ["8.8.8.9"] * 2))                                   # the test itself lets a public one through

    def test_a_zone_is_not_public(self):
        """Also when the name servers' answer has it apart from the address."""
        with mock.patch.object(R, "_public", PUBLIC), mock.patch.object(urllib3.util.connection, "create_connection", side_effect=AssertionError("called")):
            self.names([("2606:4700::1111", 2)])
            with self.assertRaises(OSError):
                R._where("site.example", 80)
            self.names([("2606:4700::1111", 0), "8.8.8.8", "8.8.8.8"])
            self.assertEqual(R._where("site.example", 80), ["2606:4700::1111", "8.8.8.8"])

    def test_a_name_nobody_can_tell(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.1", "127.0.0.71")
        for trouble in (socket.gaierror(-2, "no name"), socket.gaierror(-3, "later"), TimeoutError(), OSError(), UnicodeError("label"), []):
            self.names(trouble)
            self.assertEqual((self.go(), self.called), ("ROBOTS_UNKNOWN", []), repr(trouble))

    def test_a_name_that_changes_its_answer(self):
        """DNS rebinding: public at the look, inside a moment later. Each connection has one look, and it is the one that counts."""
        self.put("/a", page([LAST]))
        self.only("127.0.0.71", "127.0.0.72")
        self.names(["127.0.0.71"], ["127.0.0.72"], ["127.0.0.1"])
        self.assertEqual((self.go(), self.called, len(self.asked)), ("OK", ["127.0.0.71", "127.0.0.72"], 2))
        self.names(["127.0.0.71"], ["127.0.0.1"])                                                           # after robots.txt it is inside
        self.assertEqual((self.go(), self.called), ("NO_ANSWER", ["127.0.0.71"]))
        self.srv.pages["/hop"] = (302, {"Location": f"http://inner.example:{self.port}/a", "Content-Length": "0"}, b"")
        self.names(["127.0.0.71"], ["127.0.0.71"], ["127.0.0.1"])                                           # and a redirect that leads inside
        self.assertEqual((self.go(path="/hop"), self.called), ("ROBOTS_UNKNOWN", ["127.0.0.71"] * 2))

    def test_no_other_address_than_the_looked_at(self):
        """The library calls somebody else, or goes its own way after an update: nothing is sent, so nothing is read."""
        self.put("/a", page([LAST]))
        self.only("127.0.0.71")
        self.names(["127.0.0.71"])
        real, base = urllib3.util.connection.create_connection, urllib3.connection.HTTPConnection
        with mock.patch.object(urllib3.util.connection, "create_connection", lambda at, *a, **kw: real(("127.0.0.72", at[1]), *a, **kw)):
            self.assertEqual((self.go(), self.srv.every), ("ROBOTS_UNKNOWN", []))
        for _ in range(200):                                                                                # it was called, and heard nothing
            time.sleep(0 if self.called else 0.05)
        self.assertEqual((set(self.called), self.srv.every), ({"127.0.0.72"}, []))

        def own_way(self_):
            return real(("127.0.0.71", self_.port), 5)
        with mock.patch.object(R._Looked, "_new_conn", own_way):
            self.assertEqual((self.go(), self.srv.every), ("ROBOTS_UNKNOWN", []))
        self.assertTrue(issubclass(R._Http, base) and issubclass(R._Https, urllib3.connection.HTTPSConnection))
        self.assertEqual(self.go(), "OK")

    def test_the_next_address_of_the_same_look(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.71", "127.0.0.73", "2606:4700::1111")
        self.names(["127.0.0.73", "127.0.0.71"])                                                            # nobody listens on the first
        self.assertEqual((self.go(), self.called), ("OK", ["127.0.0.71"] * 2))
        self.names(["127.0.0.73"])
        self.assertEqual((self.go(), self.called), ("ROBOTS_UNKNOWN", []))
        tried, real = [], urllib3.util.connection.create_connection

        def call(at, *a, **kw):
            tried.append(at[0])
            if ":" in at[0]:
                raise OSError("no way there")
            return real(at, *a, **kw)
        with mock.patch.object(urllib3.util.connection, "create_connection", call):                         # both families, in the order of the answer
            self.names(["2606:4700::1111", "127.0.0.71"], ["127.0.0.71"])
            self.assertEqual((self.go(), tried), ("OK", ["2606:4700::1111", "127.0.0.71", "127.0.0.71"]))

    def test_ipv6_on_the_wire(self):
        try:
            srv = self.listen("::1", socket.AF_INET6)
        except OSError:
            self.skipTest("no IPv6 on this machine")
        self.assertTrue(srv)
        self.put("/a", page([LAST]))
        self.only("::1")
        self.names(["::1"])
        self.assertEqual((self.go(), self.called), ("OK", ["::1"] * 2))
        with mock.patch.object(R, "_public", PUBLIC):
            self.assertEqual((self.go(), self.called), ("ROBOTS_UNKNOWN", []))

    def test_the_certificate_is_of_the_name(self):
        """https to the looked at address: the name goes to the server and must be the one in the certificate."""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=site.example", "-addext", "subjectAltName=DNS:site.example",
                            "-keyout", f"{tmp}/k", "-out", f"{tmp}/c"], check=True, capture_output=True)
            ctx, told = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), []
            ctx.load_cert_chain(f"{tmp}/c", f"{tmp}/k")
            ctx.sni_callback = lambda s, name, c: told.append(name)
            srv = http.server.ThreadingHTTPServer(("127.0.0.74", 0), Handler)
            srv.pages, srv.seen, srv.every, srv.handle_error = {"/a": (200, {"Content-Length": "2"}, b"ok")}, [], [], lambda *a: None
            srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            self.only("127.0.0.74")
            self.names(["127.0.0.74"])
            import certifi
            with mock.patch.object(certifi, "where", lambda: f"{tmp}/c"):
                self.assertEqual(R.fetch(f"https://site.example:{srv.server_port}/a"), (b"ok", True))
                with self.assertRaises(R.Failed) as e:
                    R.fetch(f"https://other.example:{srv.server_port}/a")
                self.assertEqual((e.exception.args, set(told)), (("ROBOTS_UNKNOWN",), {"site.example", "other.example"}))
                told.clear()
                self.only("127.0.0.71")                                                                     # and https has the same look
                R._known.clear()
                with self.assertRaises(R.Failed):
                    R.fetch(f"https://site.example:{srv.server_port}/a")
                time.sleep(0.05)
                self.assertEqual(told, [])

    def test_a_proxy_of_the_machine_is_not_asked(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.71")
        self.names(["127.0.0.71"])
        with mock.patch.dict(os.environ, {k: f"http://127.0.0.72:{self.port}" for k in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "ALL_PROXY")}):
            self.assertEqual((self.go(), self.called), ("OK", ["127.0.0.71"] * 2))


class RobotsFile(Local):
    """R21-R40 (his decisions 2026-12-23). What counts is `every`: the list of what the server was really asked."""

    def setUp(self):
        super().setUp()
        self.other = self.base.replace("127.0.0.1", "localhost")                    # the same server under another name: another host
        for path in ("/a", "/b", "/c/d", "/w/api.php"):
            self.put(path, page([LAST]))

    def file(self, body, host="127.0.0.1", status=200, headers=None):
        self.srv.pages[host, "/robots.txt"] = (status, {"Content-Length": str(len(body)), **(headers or {})}, body)

    def hop(self, path, to, status=302):
        self.srv.pages[path] = (status, {"Location": to, "Content-Length": "0"}, b"")

    def ask(self, link, want, every):
        R._known.clear()
        self.srv.every.clear()
        got = R.article({"link": link if "://" in link else self.base + link})[0]
        self.assertEqual(got["reading"]["reasons"] or got["reading"]["status"], [want] if want.startswith("ROBOTS") or want in D.READ_CODES["FAILED"] else want, link)
        self.assertEqual("text" in got, want == "NO_CUT_FOUND")
        self.assertIsNone(D.reading_problem(got["reading"], got.get("text")))
        self.assertEqual([(h if h != "127.0.0.1" else "") + p for _, h, p in self.srv.every], every, link)

    def test_r21_r24_a_forbidden_page_is_not_asked_for(self):
        self.file(rules("Disallow: /b"))
        self.ask("/b", "ROBOTS", ["/robots.txt"])
        self.ask("/b?x=1#y", "ROBOTS", ["/robots.txt"])
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        self.assertEqual(self.srv.seen[-1][1]["User-Agent"], "NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)")
        self.file(rules("Disallow: /", who="nbarumorspipeline") + b"\n\n" + rules("Allow: /"))
        self.ask("/a", "ROBOTS", ["/robots.txt"])
        for who in ("trafilatura", "GPTBot", "NBARumors", "NBARumorsPipeline-News"):       # a ban for somebody else
            self.file(rules("Disallow: /", who=who))
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])

    def test_r22_r23_searches_too_and_a_ban_is_not_nothing_found(self):
        import evergreen
        self.file(rules("Disallow: /w/", "Disallow: /rss"))
        with mock.patch.object(R, "WIKI_API", self.base + "/w/api.php"), mock.patch.object(evergreen, "GOOGLE", self.base + "/rss?q={q}+when:{days}d"):
            x = I.Investigation(R.handlers())
            x.start_round()
            rows = x.run([T.req("wiki", query="Stone"), T.req("news_search", query="stone", days=3), T.req("quote_search", phrase="never said the word", days=7)])
            self.assertEqual([(r["result"], r["why"]) for r in rows], [("failed", "ROBOTS")] * 3)
            got = R.article({"link": "https://en.wikipedia.org/w/index.php?title=Page_1&oldid=1001"})[0]
        self.assertEqual(got["reading"]["reasons"], ["ROBOTS"])
        self.assertEqual([p for _, _, p in self.srv.every], ["/robots.txt"])

    def test_r25_one_host_is_asked_once(self):
        self.file(rules("Disallow: /b"))
        for path, want in (("/a", 1), ("/b", 0), ("/c/d", 1), ("/a", 1)):
            self.assertEqual("text" in R.article({"link": self.base + path})[0], bool(want))
        self.assertEqual([p for _, _, p in self.srv.every], ["/robots.txt", "/a", "/c/d", "/a"])
        with mock.patch.object(R, "ROBOTS_KEPT", -1):                               # a day later it is read again
            R.article({"link": self.base + "/a"})
        self.assertEqual([p for _, _, p in self.srv.every][-2:], ["/robots.txt", "/a"])
        self.file(b"", status=503)
        R._known.clear()
        self.srv.every.clear()
        for _ in range(3):                                                          # an unclear one is remembered as well
            self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], ["ROBOTS_UNKNOWN"])
        self.assertEqual(len(self.srv.every), 1)

    def test_r26_r29_every_hop_by_the_rules_of_its_own_host(self):
        self.file(rules("Disallow: /b"))
        for status in R.HOPS:
            self.hop("/go", "/b", status)
            self.ask("/go", "ROBOTS", ["/robots.txt", "/go"])
        self.hop("/go", "/c/d")
        self.ask("/go", "NO_CUT_FOUND", ["/robots.txt", "/go", "/c/d"])
        self.hop("/go", self.other + "/a")
        self.file(rules("Disallow: /a"), "localhost")
        self.ask("/go", "ROBOTS", ["/robots.txt", "/go", "localhost/robots.txt"])
        self.hop("/go", self.other + "/b")                                          # forbidden here, not there
        self.ask("/go", "NO_CUT_FOUND", ["/robots.txt", "/go", "localhost/robots.txt", "localhost/b"])
        self.hop("/go", "/go2")
        self.hop("/go2", "/b")
        self.ask("/go", "ROBOTS", ["/robots.txt", "/go", "/go2"])
        self.file(b"", "localhost", 500)
        self.hop("/go", self.other + "/c/d")
        self.ask("/go", "ROBOTS_UNKNOWN", ["/robots.txt", "/go", "localhost/robots.txt"])

    def test_r30_scheme_and_port_make_another_host(self):
        for a, b, same in (("http://x.example/a", "http://x.example:80/b", True), ("https://x.example/a", "https://X.example:443", True), ("http://x.example/a", "https://x.example/a", False),
                           ("http://x.example/a", "http://x.example:8080/a", False), ("https://x.example/", "https://www.x.example/", False)):
            self.assertEqual(R.robots.origin(R.robots.address(a)) == R.robots.origin(R.robots.address(b)), same, (a, b))
        second = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        second.pages, second.seen, second.every = {"/robots.txt": (200, {"Content-Length": "26"}, rules("Disallow: /b").ljust(26))}, [], []
        threading.Thread(target=second.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(second.server_close)
        self.addCleanup(second.shutdown)
        self.hop("/go", f"http://127.0.0.1:{second.server_port}/b")
        self.ask("/go", "ROBOTS", ["/robots.txt", "/go"])
        self.assertEqual([p for _, _, p in second.every], ["/robots.txt"])

    def test_r31_another_spelling_opens_nothing(self):
        self.file(rules("Disallow: /b"))
        for to in ("/x/../b", "/%62", "/./b", "/x/%2e%2E/b", "b", "//127.0.0.1:%d/b" % self.srv.server_port, "/b#a", "  /b"):
            self.hop("/go", to)
            self.ask("/go", "ROBOTS", ["/robots.txt", "/go"])
        for path in ("/x/../b", "/%62", "/x/%2E%2e/b"):
            self.ask(path, "ROBOTS", ["/robots.txt"])

    def test_r32_where_a_redirect_ends(self):
        self.hop("/1", "/a")
        self.hop("/2", "/1")
        self.hop("/3", "/2")
        self.ask("/2", "NO_CUT_FOUND", ["/robots.txt", "/2", "/1", "/a"])
        self.ask("/3", "BAD_STATUS", ["/robots.txt", "/3", "/2", "/1"])
        self.srv.pages["/go"] = (302, {"Content-Length": "0"}, b"")
        self.ask("/go", "BAD_STATUS", ["/robots.txt", "/go"])
        for to in ("file:///etc/passwd", "ftp://127.0.0.1/a", "https://", "http://[" + CANARY, "http://x.example:port/"):
            self.hop("/go", to)
            self.ask("/go", "LINK_REFUSED", ["/robots.txt", "/go"])

    def test_r33_r35_what_is_not_clear_is_no_permission(self):
        good = rules("Disallow: /b")
        g = gzip.compress(good)
        for status in (401, 403, 429, 400, 418, 451, 500, 503, 204, 206, 304):
            self.file(b"", status=status)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        for body, head in ((good[:9], {"Content-Length": "500"}), (g[:-9], {"Content-Encoding": "gzip", "Content-Length": str(len(g) - 9)})):
            self.file(body, headers=head)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"] * 2)                   # a broken transfer has its second chance
        for body, head in ((b"<!DOCTYPE html><html><body>Welcome</body></html>", {}), (b"\n <html></html>", {}), (rules("Disallow: /\xe9".encode("latin-1").decode("latin-1")).decode().encode("latin-1"), {}),
                           (good + b"\n#" + b"x" * R.ROBOTS_BYTES, {}), (g, {"Content-Encoding": "br"})):
            self.file(body, headers=head)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        self.file(b"", status=302, headers={"Location": "http://[broken"})
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        self.srv.pages["127.0.0.1", "/robots.txt"] = (200, {}, good)                # it came, but nothing says that it is all
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        self.file(b"", status=302, headers={"Location": "/robots.txt"})
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"] * 6)
        with mock.patch.object(R, "SILENCE", 0.3):
            self.srv.pages["127.0.0.1", "/robots.txt"] = lambda _: __import__("time").sleep(0.8)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"] * 2)

    def test_r34_the_second_chance_is_enough(self):
        good = rules("Disallow: /b")
        answers = [(200, {"Content-Length": "500"}, good), (200, {"Content-Length": str(len(good))}, good)] * 2
        self.srv.pages["127.0.0.1", "/robots.txt"] = lambda _: answers.pop(0)
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt"] * 2 + ["/a"])
        self.ask("/b", "ROBOTS", ["/robots.txt"] * 2)

    def test_r36_no_file_forbids_nothing(self):
        for status in (404, 410):
            self.file(b"<html>no such page</html>", status=status)
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        for body in (b"", b"\n", b"# nothing here\n", b"Sitemap: https://x.example/s.xml\n", b"User-agent: *\nDisallow:\n"):
            self.file(body)
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        g = gzip.compress(rules("Disallow: /b"))
        self.file(g, headers={"Content-Encoding": "gzip"})
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        self.ask("/b", "ROBOTS", ["/robots.txt"])
        self.file(chunk(rules("Disallow: /b")), headers={"Transfer-Encoding": "chunked"})
        self.srv.pages["127.0.0.1", "/robots.txt"][1].pop("Content-Length")
        self.ask("/b", "ROBOTS", ["/robots.txt"])

    def moved(self, to, host="127.0.0.1", status=302):
        self.file(b"", host, status, {"Location": to})

    def test_r37_a_file_that_moved_speaks_for_the_host_it_was_asked_of(self):
        for status in R.HOPS:
            self.moved(self.other + "/robots.txt", status=status)
            self.file(rules("Disallow: /b"), "localhost")
            self.ask("/b", "ROBOTS", ["/robots.txt", "localhost/robots.txt"])
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "localhost/robots.txt", "/a"])
        for to in ("/x/../robots.txt", "/robots%2Etxt", "/%72obots.txt", "/robots.txt#x"):      # the same address, spelled otherwise
            self.moved(self.other + to)
            self.ask("/b", "ROBOTS", ["/robots.txt", "localhost/robots.txt"])
        self.file(b"", "localhost", 404)
        self.ask("/b", "NO_CUT_FOUND", ["/robots.txt", "localhost/robots.txt", "/b"])
        for status in (401, 403, 429, 500):
            self.file(b"", "localhost", status)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt", "localhost/robots.txt"])

    def test_r41_a_file_that_moved_opens_no_page(self):
        """His final check of 2026-12-23 found it: a host's robots.txt that sent to a page forbidden on another host had
        that page asked for. The first case is that one."""
        self.put("/secret", page([LAST]))
        self.file(rules("Disallow: /secret"), "localhost")
        self.moved(self.other + "/secret")
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        self.put("/rules/here", rules("Disallow: /b"))
        for theirs in (rules("Disallow: /"), rules("Disallow:"), b""):                # nor when that host would allow it
            self.file(theirs, "localhost")
            for to in ("/rules/here", "/secret", "/a", "/", "/robots.txt?x=1", "/robots.txt/", "/robots.txt/../secret", "//robots.txt", "/ROBOTS.TXT", "/robots.txt%2F", "/x/robots.txt", "/robots.txt%00"):
                for status in R.HOPS if to == "/secret" else (301,):
                    self.moved(self.other + to, status=status)
                    self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        for to in ("/rules/here", "rules/here", "/secret", "//localhost:%d/secret" % self.srv.server_port, "http://u:p@localhost:%d/secret" % self.srv.server_port,
                   "file:///etc/passwd", "ftp://localhost/robots.txt", "http://[broken"):
            self.moved(to)
            self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt"])
        self.moved(self.other + "/robots.txt")                                       # the second step is looked at as the first
        self.moved("/secret", "localhost")
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt", "localhost/robots.txt"])
        self.moved(self.base + "/robots.txt", "localhost")                           # each sends to the other
        self.ask("/a", "ROBOTS_UNKNOWN", ["/robots.txt", "localhost/robots.txt"] * 3)

    def test_r41_nor_on_the_way_of_a_page_a_search_or_a_link(self):
        self.put("/secret", page([LAST]))
        self.file(rules("Disallow: /secret"))
        self.moved(self.base + "/secret", "localhost")
        self.hop("/go", self.other + "/a")
        self.ask("/go", "ROBOTS_UNKNOWN", ["/robots.txt", "/go", "localhost/robots.txt"])
        for ask in (lambda: R.fetch(self.other + "/a"), lambda: R._Door().get(self.other + "/a"), lambda: R._Door().post(self.other + "/a", {}, b"x")):
            R._known.clear()
            self.srv.every.clear()
            with self.assertRaises(R.Failed) as e:
                ask()
            self.assertEqual((e.exception.args, [p for _, _, p in self.srv.every]), (("ROBOTS_UNKNOWN",), ["/robots.txt"]))
        with mock.patch.object(R, "WIKI_API", self.other + "/w/api.php"):
            for query in ("Stone", "Marsh"):
                with self.assertRaises(R.Failed) as e:
                    R.wiki_search({"query": query})
                self.assertEqual(e.exception.args, ("ROBOTS_UNKNOWN",))
        self.srv.every.clear()                                                       # the door itself: no page as "rules"
        for path in ("/a", "/secret", "/robots.txt?x", "/x/robots.txt"):
            self.assertEqual(R._send(self.base + path, {}, asks_rules=True).code, "ROBOTS_UNKNOWN")
        self.assertEqual(self.srv.every, [])

    def test_r39_the_link_decoder_has_only_this_door(self):
        """The real library, its two addresses on this server; its own web client is never used."""
        import googlenewsdecoder
        import googlenewsdecoder._parse as P
        import googlenewsdecoder.decoder as G
        import httpx
        got = [["wrb.fr", "Fbv4je", json.dumps(["garturlres", self.base + "/a", 1]), None, None, None, "0"]]
        self.put("/rss/articles/ID1", b'<html><c-wiz><div jscontroller="x" data-n-a-sg="s" data-n-a-ts="1"></div></c-wiz></html>')
        self.put("/_/x", b")]}'\n\n" + json.dumps(got).encode())
        link, true = "https://news.google.com/rss/articles/ID1?oc=5", R._send
        here = lambda url, *a, **k: true(url.replace("https://news.google.com", self.base).split("?")[0], *a, **k)
        self.assertTrue(googlenewsdecoder and P.article_id(link))
        with mock.patch.object(G, "BATCHEXECUTE_URL", self.base + "/_/x"), mock.patch.object(R, "_send", here), \
                mock.patch.object(httpx.Client, "send", side_effect=AssertionError("its own client")):
            for ban, want, asked in ((None, None, ["/rss/articles/ID1", "/_/x"]), ("/rss/articles/", "ROBOTS", []), ("/_/", "ROBOTS", ["/rss/articles/ID1"]), ("/", "ROBOTS", [])):
                R._known.clear()
                self.srv.every.clear()
                self.file(rules(f"Disallow: {ban}" if ban else "Disallow:"))
                if want:
                    with self.assertRaises(R.Failed) as e:
                        R._address(link)
                    self.assertEqual((e.exception.args, e.exception.__context__), ((want,), None))
                else:
                    self.assertEqual(R._address(link), self.base + "/a")
                    self.assertEqual(self.srv.every[-1][0], "POST")
                    self.assertIn(b"ID1", urllib.parse.unquote_to_bytes(self.srv.sent))
                self.assertEqual([p for _, _, p in self.srv.every], ["/robots.txt", *asked])
            self.file(b"", status=500)
            R._known.clear()
            with self.assertRaises(R.Failed) as e:
                R._address(link)
            self.assertEqual(e.exception.args, ("ROBOTS_UNKNOWN",))

    def test_r40_two_hundred_ways_into_a_closed_host(self):
        import evergreen
        import random
        rnd = random.Random(11)
        self.file(rules("Disallow: /"))
        self.hop("/hop", "/a")
        with mock.patch.object(R, "WIKI_API", self.base + "/w/api.php"), mock.patch.object(evergreen, "GOOGLE", self.base + "/rss?q={q}&d={days}"):
            for i in range(200):
                part = "".join(rnd.choice(("a", "%61", "/", "//", ".", "..", "%2F", "%2e", "?", "&x=", "*", "$", "\\", " ", "é", ";", "%", ":")) for _ in range(rnd.randint(1, 8)))
                with contextlib.suppress(R.Failed):
                    (lambda: R.article({"link": f"{self.base}/{part}"}), lambda: R.fetch(self.base + "/" + part), lambda: R.wiki_search({"query": part}),
                     lambda: R.news({"query": part, "days": i}), lambda: R.fetch(self.base + "/hop", redirects=2))[i % 5]()
        self.assertEqual({p for _, _, p in self.srv.every}, {"/robots.txt"})

    def test_a_key_does_not_follow_a_redirect_to_another_host(self):
        self.hop("/go", "/a")
        R.fetch(self.base + "/go", {"Authorization": CANARY})
        self.assertEqual(self.srv.seen[-1][1]["Authorization"], CANARY)
        self.hop("/go", self.other + "/a")
        R.fetch(self.base + "/go", {"Authorization": CANARY})
        self.assertNotIn("Authorization", self.srv.seen[-1][1])
        self.assertNotIn(CANARY, json.dumps([h for p, h in self.srv.seen if p == "/robots.txt"]))

    def test_there_is_one_door(self):
        """Only _send speaks to a server, and it has one way past the rules: to read the rules."""
        import ast
        src = (ROOT / "src/source_reader.py").read_text(encoding="utf-8")
        self.assertEqual((src.count("_pool()."), src.count(".request("), src.count("asks_rules=True")), (1, 1, 1))
        holds = {f.name for f in ast.walk(ast.parse(src)) if isinstance(f, ast.FunctionDef) for x in ast.walk(f) if isinstance(x, ast.Name) and x.id == "_pool"}
        self.assertEqual(holds, {"_send"})
        for f in ("source_reader", "investigate", "robots"):
            text = (ROOT / "src" / f"{f}.py").read_text(encoding="utf-8")
            for word in ("urlopen", "import requests", "import httpx", "gnewsdecoder(", "feedparser.parse(url", "exempt"):
                self.assertNotIn(word, text, f)


class Integrity(unittest.TestCase):
    def test_w15_every_sentence_of_a_long_text_is_found(self):
        import random
        rnd = random.Random(7)
        names = "Stone Marsh Boston Miami coach bench quarter reporter argued passes season trade minutes locker answer question money contract".split()
        rows = [" ".join(rnd.choice(names) for _ in range(rnd.randint(9, 16))).capitalize() + "." for _ in range(620)]
        text = " ".join(rows)
        self.assertGreater(len(text), 55000)
        lost = [r for r in rows if S.quote_match(r, S._toks(text)) < D.EVIDENCE_MATCH]
        self.assertTrue(lost)                                                      # v1's measure alone does lose some
        self.assertEqual([r for r in rows if not D.in_text(r, text)], [])
        # one word of a late sentence changed: its place is still found, the difference still shown
        words = rows[-3].split()
        words[4] = "seventeen"
        d = {"evidence": [{"eid": "e1", "quotes": [{"sid": "s1", "text": " ".join(words)}]}]}
        self.assertTrue(D.in_text(" ".join(words), text))
        self.assertIn("seventeen", " ".join(x["quote"] for x in D.quote_differences(d, {"s1": text})))
        late = text + " He did not say that he wants to leave the city this summer."
        d["evidence"][0]["quotes"][0]["text"] = "He did say that he wants to leave the city this summer."
        self.assertEqual([x["source"] for x in D.quote_differences(d, {"s1": late})], ["not"])
        half = "He did not say that he signed for Miami last summer."       # half of it stands at the very end
        self.assertTrue(0.4 < D._match_from(S._toks(half), S._toks(late), D.STARTS) < D.EVIDENCE_MATCH)
        self.assertFalse(D.in_text(half, late))
        for false in ("Nobody in the arena ever mentioned a single dollar figure publicly.", "Marsh resigned on Monday evening."):
            self.assertFalse(D.in_text(false, text))

    def test_w15_the_rule_itself_is_the_same(self):
        """_match_from is quote_match's own measure: equal from the first place on, whatever the words."""
        import random
        rnd = random.Random(3)
        names = "a the stone marsh bench coach he said not boston five minutes".split()
        for _ in range(300):
            words, q = ([rnd.choice(names) for _ in range(rnd.randint(1, n))] for n in (60, 9))
            self.assertEqual(D._match_from(q, words, 0), S.quote_match(" ".join(q), words))

    def test_w16_a_sentence_from_the_closed_part_or_a_comment(self):
        for false in ("He signed for Miami on the same night for four years", "Some reader wrote that Stone is finished in Boston"):
            d = T.good()
            d["evidence"][0]["quotes"][0]["text"] = false
            self.assertIn(("quote", "evidence e1", "the sentence is not in s1"), D.check(d, T.TEXTS))

    def test_the_record_holds_no_text_and_no_told_status(self):
        good = {"status": "UNPROVEN", "reasons": ["TRANSFER_END_UNPROVEN"], "marks": [], "chars": 4, "text_sha256": D.text_hash("body"),
                "read_at": "2026-12-22T20:00:00+04:00", "revision": None}
        self.assertIsNone(D.reading_problem(good, "body"))
        for change in ({"status": "NO_CUT_FOUND"}, {"status": "PARTIAL"}, {"status": "WHOLE"}, {"reasons": []}, {"reasons": ["body"]}, {"reasons": ["TRANSFER_END_UNPROVEN", "body"]}, {"marks": ["body"]},
                       {"reasons": ["TRANSFER_END_UNPROVEN", "PUBLISHER_SAYS_LOCKED"]}, {"chars": 5}, {"text_sha256": D.text_hash("Body")}, {"chars": True},
                       {"read_at": "body"}, {"note": "x"}, {"revision": "1"}, {"text_sha256": None}):
            self.assertIsNotNone(D.reading_problem({**good, **change}, "body"), change)
        failed = {**good, "status": "FAILED", "reasons": ["NO_ANSWER"], "chars": 0, "text_sha256": None}
        self.assertIsNone(D.reading_problem(failed, None))
        for bad, text in ((failed, "body"), ({**failed, "chars": 3}, None), ({**failed, "reasons": []}, None), (None, "body"), (good, None), (good, " ")):
            self.assertIsNotNone(D.reading_problem(bad, text))


if __name__ == "__main__":
    unittest.main()
