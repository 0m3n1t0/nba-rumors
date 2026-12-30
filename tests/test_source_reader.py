"""D124, the research AI, stage 2 (his decisions 2026-12-22): W1-W21 and W29-W38 of docs/P1_RESEARCH_AI.md, part III
(W22-W28, W30-W32 are in test_measure.py and test_completeness.py). Invented pages from a server on this machine: they
prove the rules, never that a real site is read."""
import contextlib
import errno
import faulthandler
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

PUBLIC, REAL_LOOK = R._public, socket.getaddrinfo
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
        srv.every.append((self.command, self.headers["Host"].rsplit(":", 1)[0], self.path))
        if self.path != "/robots.txt":
            srv.seen.append((self.path, dict(self.headers)))
        answer = srv.pages.get((self.headers["Host"].rsplit(":", 1)[0], self.path)) or srv.pages.get(self.path.split("?")[0])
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


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128                   # forty may call at once; the library's own five would make some of them call again


class Local(unittest.TestCase):
    """A server on this machine, reached by the reader's own pool: only its look at the address lets this machine through, and
    that look is tested by itself (W8, W9, Addresses). `seen` holds the pages it was asked for, `every` all requests, robots.txt too; without a page of that name it answers 404."""

    def setUp(self):
        self.srv = Server(("127.0.0.1", 0), Handler)
        self.srv.pages, self.srv.seen, self.srv.every = {}, [], []
        R._known.clear()
        self.addCleanup(R._known.clear)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"
        for p in (mock.patch.object(R, "_public", lambda ip: ip in ("127.0.0.1", "::1")), mock.patch.object(R, "SILENCE", 5)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.at_rest)
        faulthandler.dump_traceback_later(400, file=sys.__stderr__)                  # a test that hangs shows where
        self.addCleanup(faulthandler.cancel_dump_traceback_later)

    def at_rest(self):
        """After every test: no reading, no waiter, no request and no question is left over."""
        end = time.monotonic() + 5
        while (left := {k: v for k, v in R.state().items() if v and k not in ("hosts", "bytes", "late") and not k.startswith("worker_")}) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual((left, dict(R._held)), ({}, {}))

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

        with mock.patch.object(R, "_public", lambda ip: True):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["NO_ANSWER"])      # not even its robots.txt
        self.assertEqual(self.srv.every, [])
        R._known.clear()
        with mock.patch.object(R, "_pool", lambda: urllib3.PoolManager(cert_reqs="CERT_NONE")), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.assertEqual(R.article({"link": link})[0]["reading"]["status"], "NO_CUT_FOUND")         # the server itself works

    def test_w9_addresses_that_are_not_read(self):
        with mock.patch.object(R, "_public", PUBLIC):                               # the real look: no address inside a network
            link = self.put("/a", page([LAST]))
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["NO_ANSWER"])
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
        self.assertEqual([(r["result"], r["why"]) for r in rows], [("ran", None), ("failed", "NO_ANSWER"), ("ran", None)] + [("refused", "no handler for this type")] * 2)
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
        p = mock.patch.object(R, "_public", PUBLIC)                                 # the real look, unless a test opens an address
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
        if family == socket.AF_INET6:
            self.assertEqual(srv.socket.getsockname()[0], ip)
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
            self.assertEqual((self.go(), self.called), ("NO_ANSWER", []), answer)
        with mock.patch.object(R, "_public", PUBLIC):
            for host in ("127.0.0.1", "[::1]", "[::ffff:127.0.0.1]"):                                       # a number in the link itself
                self.assertEqual((self.go(host), self.called), ("NO_ANSWER", []), host)
            with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                for host in ("2130706433", "0x7f.1", "0177.0.0.1", "127.1", "0"):                           # however it is written
                    self.assertEqual((self.go(host), self.called), ("NO_ANSWER", []), host)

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
                    self.assertEqual((self.go(path=path), calls, self.called), ("NO_ANSWER", [], []), answer)
            for host in ("168.63.129.16", "[::ffff:168.63.129.16]", "[::ffff:a83f:8110]"):
                with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                    self.assertEqual((self.go(host), calls), ("NO_ANSWER", []), host)
            with mock.patch.object(socket, "getaddrinfo", REAL_LOOK):
                for host in ("2822734096", "0xa83f8110", "168.63.33040", "0250.077.0201.020"):              # the same number, written otherwise
                    self.assertEqual((self.go(host), calls), ("NO_ANSWER", []), host)
            for path, host, answers, why in (("/hop", "site.example", (good, good, bad), "NO_ANSWER"),  # a page that sends there
                                             ("/a", "old.example", (good, bad), "NO_ANSWER"),          # a robots.txt that sends there
                                             ("/a", "site.example", (good, bad), "NO_ANSWER")):             # a name that changes its answer
                calls.clear()
                self.names(*answers)
                self.assertEqual((self.go(host, path), set(calls)), (why, {"8.8.8.9"}), (host, path))
            calls.clear()
            self.names(good)
            self.assertEqual((self.go(), calls), ("OK", ["8.8.8.9"] * 2))                                   # the test itself lets a public one through

    def test_not_every_address_of_a_long_answer_is_tried(self):
        tried = []

        def call(at, *a, **kw):
            tried.append(at[0])
            raise OSError
        many = [f"8.8.{i}.8" for i in range(40)]
        with mock.patch.object(R, "_public", PUBLIC), mock.patch.object(urllib3.util.connection, "create_connection", call), mock.patch.object(R, "TRIES", 1):
            self.names(many)
            self.assertEqual((self.go(), tried), ("NO_ANSWER", many[:R.ADDRESSES] * 2))                     # robots.txt and the page
            tried.clear()
            self.names([*many, "10.0.0.8"])                                                                 # but every one is looked at
            self.assertEqual((self.go(), tried), ("NO_ANSWER", []))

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
            self.assertEqual((self.go(), self.called), ("NO_ANSWER", []), repr(trouble))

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
        self.assertEqual((self.go(path="/hop"), self.called), ("NO_ANSWER", ["127.0.0.71"] * 2))

    def test_no_other_address_than_the_looked_at(self):
        """The library calls somebody else, or goes its own way after an update: nothing is sent, so nothing is read."""
        self.put("/a", page([LAST]))
        self.only("127.0.0.71")
        self.names(["127.0.0.71"])
        real, base = urllib3.util.connection.create_connection, urllib3.connection.HTTPConnection
        with mock.patch.object(urllib3.util.connection, "create_connection", lambda at, *a, **kw: real(("127.0.0.72", at[1]), *a, **kw)):
            self.assertEqual((self.go(), self.srv.every), ("NO_ANSWER", []))
        for _ in range(200):                                                                                # it was called, and heard nothing
            time.sleep(0 if self.called else 0.05)
        self.assertEqual((set(self.called), self.srv.every), ({"127.0.0.72"}, []))

        def own_way(self_):
            return real(("127.0.0.71", self_.port), 5)
        with mock.patch.object(R._Looked, "_new_conn", own_way):
            self.assertEqual((self.go(), self.srv.every), ("NO_ANSWER", []))
        self.assertTrue(issubclass(R._Http, base) and issubclass(R._Https, urllib3.connection.HTTPSConnection))
        self.assertEqual(self.go(), "OK")

    def test_the_next_address_of_the_same_look(self):
        self.put("/a", page([LAST]))
        self.only("127.0.0.71", "127.0.0.73", "2606:4700::1111")
        self.names(["127.0.0.73", "127.0.0.71"])                                                            # nobody listens on the first
        self.assertEqual((self.go(), self.called), ("OK", ["127.0.0.71"] * 2))
        self.names(["127.0.0.73"])
        self.assertEqual((self.go(), self.called), ("NO_ANSWER", []))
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
            self.assertEqual((self.go(), self.called), ("NO_ANSWER", []))

        # one name, both families: in the order of the answer, and the next one when nobody listens on the first
        self.only("::1", "127.0.0.71")
        self.names(["::1", "127.0.0.71"])
        self.assertEqual((self.go(), self.called), ("OK", ["::1"] * 2))
        self.names(["127.0.0.71", "::1"])
        self.assertEqual((self.go(), self.called), ("OK", ["127.0.0.71"] * 2))
        self.only("::1", "127.0.0.73")
        self.names(["127.0.0.73", "::1"])
        self.assertEqual((self.go(), self.called), ("OK", ["::1"] * 2))
        # one closed address among them closes the name, whichever family it is of
        self.only("127.0.0.71")
        for both in (["127.0.0.71", "::1"], ["::1", "127.0.0.71"], ["127.0.0.71", ("fe80::1", 1)]):
            self.names(both)
            self.assertEqual((self.go(), self.called), ("NO_ANSWER", []), both)
        # the address itself in the link, in brackets: its Host line, its rules, a page they close
        self.only("::1")
        self.names([])
        self.assertEqual((self.go("[::1]"), self.called), ("OK", ["::1"] * 2))
        self.assertEqual({h for _, h, _ in self.srv.every}, {"[::1]"})
        body = rules("Disallow: /b")
        self.srv.pages["[::1]", "/robots.txt"] = (200, {"Content-Length": str(len(body))}, body)
        self.put("/b", page([LAST]))
        self.assertEqual((self.go("[::1]", "/b"), self.called), ("ROBOTS", ["::1"]))
        # a redirect to a closed address of this family is not followed
        self.srv.pages["/a"] = (302, {"Location": f"http://[fe80::1]:{self.port}/a", "Content-Length": "0"}, b"")
        self.assertEqual((self.go("[::1]"), self.called), ("NO_ANSWER", ["::1"] * 3))                  # its rules, the page, the page once more
        # and the end of a request cuts this line too
        def drip(me):
            with contextlib.suppress(OSError):
                for n in range(200):
                    me.wfile.write(b"HTTP/1.1 200 OK\r\n" if not n else b"X-%d: a\r\n" % n)
                    time.sleep(0.05)
            return 200, {}, b""
        self.srv.pages["/a"], t = drip, time.monotonic()
        with mock.patch.object(R, "TOTAL", 0.4):
            self.assertEqual(self.go("[::1]"), "NO_ANSWER")
        self.assertLess(time.monotonic() - t, 3)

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
                self.assertEqual((e.exception.args, set(told)), (("NO_ANSWER",), {"site.example", "other.example"}))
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
    """R21-R40 (his decisions 2026-12-23; a file that cannot be read: D127, his final wording 2026-12-26). What counts is `every`: the list of what the server was really asked."""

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
        self.assertEqual("ROBOTS_NOT_READ" in got["reading"]["marks"], want in ("NOT_READ", "PIECE"), link)       # the page is read, and the record says so
        want = "ROBOTS" if want == "PIECE" else want                                 # a ban in what could be read of the file
        want = "NO_CUT_FOUND" if want == "NOT_READ" else want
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
        for _ in range(3):                                                          # an unread one is remembered as well
            self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["marks"], ["HTML_END_SEEN", "ROBOTS_NOT_READ"])
        self.assertEqual([p for _, _, p in self.srv.every], ["/robots.txt", "/a", "/a", "/a"])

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
        self.ask("/go", "NOT_READ", ["/robots.txt", "/go", "localhost/robots.txt", "localhost/c/d"])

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

    def test_r33_r35_what_cannot_be_read_is_no_ban(self):
        good = rules("Disallow: /b")
        g = gzip.compress(good)
        for status in (401, 403, 429, 400, 418, 451, 500, 503, 204, 206, 304):
            self.file(b"", status=status)
            self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])
        for body, head in ((good[:9], {"Content-Length": "500"}), (g[:-9], {"Content-Encoding": "gzip", "Content-Length": str(len(g) - 9)})):
            self.file(body, headers=head)
            self.ask("/a", "NOT_READ", ["/robots.txt"] * 2 + ["/a"])                # a broken transfer has its second chance
        for body, head in ((b"<!DOCTYPE html><html><body>Welcome</body></html>", {}), (b"\n <html></html>", {}), (g, {"Content-Encoding": "br"})):
            self.file(body, headers=head)
            self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])
        self.file(b"", status=302, headers={"Location": "http://[broken"})
        self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])
        self.file(b"", status=302, headers={"Location": "/robots.txt"})
        self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])                              # to itself: asked once
        with mock.patch.object(R, "SILENCE", 0.3):
            self.srv.pages["127.0.0.1", "/robots.txt"] = lambda _: __import__("time").sleep(0.8)
            self.ask("/a", "NOT_READ", ["/robots.txt"] * 2 + ["/a"])

    def test_r42_a_ban_that_was_read_is_a_ban(self):
        """Whatever came is obeyed: no proven end, a spoiled sign on another line, a file over the limit."""
        good = rules("Disallow: /b")
        self.srv.pages["127.0.0.1", "/robots.txt"] = (200, {}, good)                # it came, but nothing says that it is all
        self.ask("/b", "PIECE", ["/robots.txt"])
        self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])
        self.file(good + b"\nDisallow: /\xe9\n")
        self.ask("/b", "ROBOTS", ["/robots.txt"])
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        self.file(good + b"\n#" + b"x" * R.ROBOTS_BYTES)
        self.ask("/b", "ROBOTS", ["/robots.txt"])
        half = good + b"\n" + b"#" * (R.ROBOTS_BYTES - len(good) - 13) + b"\nDisallow: /a-long-way-down"
        self.assertEqual(half[:R.ROBOTS_BYTES][-12:], b"\nDisallow: /")            # the cut would close the whole site
        self.file(half)                                                              # a line cut in two is no rule
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])
        self.ask("/b", "ROBOTS", ["/robots.txt"])

    def test_r34_the_second_chance_is_enough(self):
        good = rules("Disallow: /b")
        answers = [(200, {"Content-Length": "500"}, good), (200, {"Content-Length": str(len(good))}, good)] * 2
        self.srv.pages["127.0.0.1", "/robots.txt"] = lambda _: answers.pop(0)
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt"] * 2 + ["/a"])
        self.ask("/b", "ROBOTS", ["/robots.txt"] * 2)

    def raw(self, body, **headers):
        self.srv.pages["127.0.0.1", "/robots.txt"] = (200, {k.replace("_", "-"): v for k, v in headers.items()}, body)

    def later(self, seconds):
        """The kept rules grow older; nothing else is touched."""
        R._known.update({k: x._replace(at=x.at - seconds) for k, x in R._known.items()})

    def reads(self, path):
        self.srv.every.clear()
        r = R.article({"link": self.base + path})[0]["reading"]
        return (r["reasons"] or ["OK"])[0], "ROBOTS_NOT_READ" in r["marks"], [p for _, _, p in self.srv.every]

    def test_r43_the_bans_of_a_piece(self):
        """The transfer broke, the ban had come: it is obeyed, its last line (perhaps a half) is not, and the record says that the file is not whole."""
        good, twice = rules("Disallow: /b") + b"\n", ["/robots.txt"] * 2
        long = good + b"".join(b"# %d\n" % (i * 7919) for i in range(400)) + b"Disallow: /a"
        z = {"gzip": gzip.compress(long), "deflate": zlib.compress(long)}
        for name, body, head in (("cut", good + b"Disallow: /", {"Content_Length": "900"}), ("cut, CR only", good.replace(b"\n", b"\r") + b"Disallow: /", {"Content_Length": "900"}),
                                 ("chunks", chunk(good, b"Disallow: /", end=b""), {"Transfer_Encoding": "chunked"}), ("half a chunk", chunk(good, end=b"") + b"ff\r\nDisallow: /", {"Transfer_Encoding": "chunked"}),
                                 ("gzip, no end", z["gzip"][:-300], {"Content_Encoding": "gzip"}), ("gzip, wrong sum", z["gzip"][:-8] + b"\0" * 8, {"Content_Encoding": "gzip"}),
                                 ("deflate", z["deflate"][:-300], {"Content_Encoding": "deflate"}), ("raw deflate", packed(long, -15)[:-300], {"Content_Encoding": "deflate"}),
                                 ("damage in the middle", z["gzip"][:700] + b"\xff" * 200, {"Content_Encoding": "gzip"})):
            with self.subTest(name):
                self.raw(body, **{"Content_Length": str(len(body)), **head} if "Transfer_Encoding" not in head else head)
                R._known.clear()
                self.assertEqual(self.reads("/b"), ("ROBOTS", True, twice))
                self.assertEqual(self.reads("/a"), ("OK", True, ["/a"]))
        for body, head in ((good, {"Content_Encoding": "br", "Content_Length": "900"}), (b"\0" * 90, {"Content_Encoding": "gzip"})):                    # nothing of it can be read
            self.raw(body, **head)
            R._known.clear()
            self.assertEqual(self.reads("/b")[:2], ("OK", True))

    def test_r44_what_one_try_brought_the_next_does_not_lose(self):
        answers = [(200, {"Content-Length": "900"}, rules("Disallow: /b") + b"\n"), (200, {"Content-Length": "900"}, b"User-ag")]
        self.srv.pages["127.0.0.1", "/robots.txt"] = lambda _: answers.pop(0)
        self.assertEqual(self.reads("/b"), ("ROBOTS", True, ["/robots.txt"] * 2))

    def test_r45_a_huge_file_is_read_up_to_the_limit_and_no_further(self):
        big = rules("Disallow: /b") + b"\n" + b"#" * 78 + b"\n"
        for body, head in ((big + b"#" * R.MAX_BYTES, {}), (gzip.compress(big + b"#" * (R.MAX_BYTES + 5)), {"Content_Encoding": "gzip"}), (b"#" * (R.ROBOTS_BYTES + 9), {})):
            self.raw(body, Content_Length=str(len(body)), **head)
            R._known.clear()
            self.assertEqual(self.reads("/b")[:2], ("ROBOTS" if body[:1] != b"#" else "OK", False))                # that much is all of it: no mark
        true, sent = R._readable, []
        with mock.patch.object(R, "_readable", lambda raw, name: sent.append(len(raw)) or true(raw, name)):
            self.raw(big + b"#" * R.MAX_BYTES, Content_Length=str(len(big) + R.MAX_BYTES))
            R._known.clear()
            self.reads("/b")
        self.assertLess(max(sent), R.ROBOTS_BYTES + 2 ** 17)                         # the rest was not even taken

    def test_r46_a_kept_ban_outlives_a_day_without_an_answer(self):
        broken = (b"", 503), (b"", 429), (b"", 403), (b"<html>busy</html>", 200)
        for body, status in broken:
            R._known.clear()
            self.file(rules("Disallow: /b"))
            self.assertEqual(self.reads("/b"), ("ROBOTS", False, ["/robots.txt"]))
            self.file(body, status=status)
            self.later(R.ROBOTS_KEPT - 60)
            self.assertEqual(self.reads("/b"), ("ROBOTS", False, []))               # still today's
            self.later(120)
            self.assertEqual(self.reads("/b"), ("ROBOTS", True, ["/robots.txt"]))
            self.assertEqual(self.reads("/a"), ("OK", True, ["/a"]))
            self.later(R.ROBOTS_AGAIN + 1)
            self.assertEqual(self.reads("/b"), ("ROBOTS", True, ["/robots.txt"]))   # and at every later try
            self.raw(rules("Disallow: /c") + b"\n", Content_Length="900")           # a piece of a newer one stands beside it
            self.later(R.ROBOTS_AGAIN + 1)
            self.assertEqual([self.reads(p)[0] for p in ("/b", "/c/d", "/a")], ["ROBOTS", "ROBOTS", "OK"])
            self.file(rules("Disallow: /a"))                                         # a whole new file ends them both
            self.later(R.ROBOTS_AGAIN + 1)
            self.assertEqual([self.reads(p)[:2] for p in ("/a", "/b", "/c/d")], [("ROBOTS", False), ("OK", False), ("OK", False)])
            self.file(b"", status=404)                                              # and so does its absence
            self.later(R.ROBOTS_KEPT + 1)
            self.assertEqual(self.reads("/a"), ("OK", False, ["/robots.txt", "/a"]))
        self.raw(rules("Disallow: /b") + b"\n", Content_Length="900")               # no file yesterday, a piece of one today
        self.later(R.ROBOTS_KEPT + 1)
        self.assertEqual(self.reads("/b")[:2], ("ROBOTS", True))

    def test_r47_a_file_that_could_not_be_read_is_asked_for_again_soon(self):
        self.file(b"", status=503)
        self.assertEqual(self.reads("/b"), ("OK", True, ["/robots.txt", "/b"]))
        self.file(rules("Disallow: /b"))
        self.later(R.ROBOTS_AGAIN - 60)
        self.assertEqual(self.reads("/b"), ("OK", True, ["/b"]))
        self.later(120)
        self.assertEqual(self.reads("/b"), ("ROBOTS", False, ["/robots.txt"]))

    def test_r48_a_slow_server_has_an_end(self):
        def drip(me):
            me.send_response(200)
            me.send_header("Content-Length", "400")
            me.end_headers()
            with contextlib.suppress(OSError):
                me.wfile.write(rules("Disallow: /b") + b"\n")
                for _ in range(300):                                                 # never silent for long, never done
                    time.sleep(0.05)
                    me.wfile.write(b"#")
            return 200, {}, b""
        self.srv.pages["127.0.0.1", "/robots.txt"] = drip
        t = time.monotonic()
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.4):
            self.assertEqual(self.reads("/b"), ("ROBOTS", True, ["/robots.txt"]))
        self.assertLess(time.monotonic() - t, 5)
        self.srv.pages["/a"] = drip                                                  # a page as well: refused, never taken in part
        self.file(b"", status=404)
        R._known.clear()
        with mock.patch.object(R, "TOTAL", 0.4):
            self.assertEqual(self.reads("/a"), ("TRANSFER_CUT", False, ["/robots.txt", "/a"]))
        self.assertLess(time.monotonic() - t, 10)

    def test_r51_headers_that_never_end(self):
        """The library's own limit starts anew with every line; and what was cut is no answer: it could have been any (RFC 9112, 8)."""
        def drip(me):
            with contextlib.suppress(OSError):
                me.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n")
                for n in range(200):
                    me.wfile.write(b"X-%d: a\r\n" % n)
                    time.sleep(0.05)
            return 200, {}, b""
        self.srv.pages["127.0.0.1", "/robots.txt"] = drip
        t = time.monotonic()
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.4):
            self.assertEqual(self.reads("/b"), ("OK", True, ["/robots.txt", "/b"]))
        self.assertLess(time.monotonic() - t, 3)
        self.file(b"", status=404)
        self.srv.pages["/a"], t = drip, time.monotonic()
        R._known.clear()
        with mock.patch.object(R, "TOTAL", 0.4):
            self.assertEqual(self.reads("/a"), ("NO_ANSWER", False, ["/robots.txt", "/a"]))
        self.assertLess(time.monotonic() - t, 3)

    def test_r51_the_end_is_one_for_all_hops(self):
        def slow(to):
            def answer(me):
                time.sleep(0.4)
                return 302, {"Location": to, "Content-Length": "0"}, b""
            return answer
        self.file(b"", status=404)
        self.srv.pages["/a"], self.srv.pages["/c/d"], t = slow("/c/d"), slow("/b"), time.monotonic()
        with mock.patch.object(R, "TOTAL", 0.6):
            self.assertEqual(self.reads("/a"), ("NO_ANSWER", False, ["/robots.txt", "/a", "/c/d"]))
        self.assertLess(time.monotonic() - t, 2)
        with mock.patch.object(R, "TOTAL", 30):
            self.assertEqual(self.reads("/a"), ("OK", False, ["/a", "/c/d", "/b"]))

    def test_r51_the_end_is_one_for_both_tries_and_for_a_file_that_moved(self):
        def drip(me):
            with contextlib.suppress(OSError):
                me.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")                             # no length: a cut looks like an ordinary end
                for _ in range(200):
                    me.wfile.write(b"<p>a</p>")
                    time.sleep(0.05)
            return 200, {}, b""

        def slow(then):
            def answer(me):
                time.sleep(0.8)
                self.srv.pages["/a"] = drip
                return then
            return answer
        self.file(b"", status=404)
        self.srv.pages["/a"], t = drip, time.monotonic()
        with mock.patch.object(R, "TOTAL", 0.4):
            self.assertEqual(self.reads("/a"), ("TRANSFER_CUT", False, ["/robots.txt", "/a"]))
        self.assertLess(time.monotonic() - t, 2)
        self.srv.pages["/a"], t = slow((200, {"Content-Length": "9"}, b"cut")), time.monotonic()
        with mock.patch.object(R, "TOTAL", 1):
            self.assertEqual(self.reads("/a"), ("TRANSFER_CUT", False, ["/a", "/a"]))
        self.assertLess(time.monotonic() - t, 1.75)
        self.srv.pages["127.0.0.1", "/robots.txt"] = slow((302, {"Location": self.other + "/robots.txt", "Content-Length": "0"}, b""))
        self.srv.pages["localhost", "/robots.txt"], t = drip, time.monotonic()
        R._known.clear()
        with mock.patch.object(R, "ROBOTS_TOTAL", 1):
            self.assertEqual(self.reads("/b")[:2], ("OK", True))
        self.assertLess(time.monotonic() - t, 1.75)

    def test_r51_what_the_name_server_raises_goes_on(self):
        class Stop(BaseException):
            pass
        with mock.patch.object(socket, "getaddrinfo", side_effect=Stop), self.assertRaises(Stop):
            R._names("site.example", 80, 5)

    def test_r51_a_name_server_that_does_not_answer(self):
        def ask(*a, **kw):
            time.sleep(3)
            return REAL_LOOK(*a, **kw)
        t = time.monotonic()
        with mock.patch.object(socket, "getaddrinfo", ask), mock.patch.object(R, "TOTAL", 0.3), mock.patch.object(R, "ROBOTS_TOTAL", 0.3):
            self.assertEqual(self.reads("/b"), ("NO_ANSWER", True, []))
        self.assertLess(time.monotonic() - t, 1.5)

    def test_r51_the_call_and_the_handshake(self):
        """An address that takes no call gets what is left of the time; one that takes it and says nothing is cut in the handshake."""
        waits, real = [], urllib3.util.connection.create_connection

        def call(at, wait, **kw):
            waits.append(wait)
            raise OSError("nobody")
        with mock.patch.object(urllib3.util.connection, "create_connection", call), mock.patch.object(R, "TOTAL", 5), mock.patch.object(R, "ROBOTS_TOTAL", 2):
            self.reads("/b")
        self.assertTrue(waits and all(0 < w <= 5 for w in waits) and min(waits) <= 2, waits)
        with socket.create_server(("127.0.0.1", 0)) as mute:
            t = time.monotonic()
            with mock.patch.object(R, "TOTAL", 0.4), mock.patch.object(R, "ROBOTS_TOTAL", 0.4):
                with self.assertRaises(R.Failed) as e:
                    R.fetch(f"https://127.0.0.1:{mute.getsockname()[1]}/a")
            self.assertEqual((e.exception.args[0], time.monotonic() - t < 3), ("NO_ANSWER", True))
        self.assertIs(urllib3.util.connection.create_connection, real)

    def test_r51_nothing_is_left_open(self):
        import os
        if not os.path.isdir("/proc/self/fd"):
            self.skipTest("no list of open files here")
        self.file(rules("Disallow: /c"))
        self.reads("/b")
        import gc
        gc.collect()
        time.sleep(0.2)
        files, threads = len(os.listdir("/proc/self/fd")), threading.active_count()
        for _ in range(20):
            self.assertEqual(self.reads("/b")[0], "OK")
        gc.collect()
        time.sleep(0.3)
        self.assertLessEqual(len(os.listdir("/proc/self/fd")), files + 3)
        self.assertLessEqual(threading.active_count(), threads + 3)

    def test_r52_a_ban_in_any_part_of_a_packed_file(self):
        """gzip may hold several members and all of them are the text (RFC 1952, 2.2): also when a later one, or the transfer, is spoiled."""
        first, ban, zipped = gzip.compress(b"# first\n"), gzip.compress(rules("Disallow: /b") + b"\n" + b"# x\n" * 3), {"Content-Encoding": "gzip"}
        two = first + ban
        self.file(two, headers=zipped)
        self.ask("/b", "ROBOTS", ["/robots.txt"])
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])                        # whole: no mark
        spoiled = bytearray(two)
        spoiled[-6] ^= 1                                                             # its check sum
        for body in (two + b"\x1f\x8b\x08\0garbage", two + b"garbage", two + gzip.compress(b"Allow: /")[:-3], bytes(spoiled), two[:-1]):
            self.file(body, headers=zipped)
            self.ask("/b", "PIECE", ["/robots.txt"] * 2)
            self.ask("/a", "NOT_READ", ["/robots.txt"] * 2 + ["/a"])
        self.file(two, headers={**zipped, "Content-Length": str(len(two) + 9)})      # the transfer is cut
        self.ask("/b", "PIECE", ["/robots.txt"] * 2)
        self.file(two)                                                               # packed, and nobody said so
        self.ask("/b", "PIECE", ["/robots.txt"])

    def test_r52_many_parts_take_no_time(self):
        """Both ways of reading, with a million empty members or one part after another: the work grows with the size, not with its square."""
        empty, t = gzip.compress(b""), time.monotonic()
        self.assertEqual(R.unpack(empty * 250_000, "gzip"), ("TOO_LARGE", b""))
        self.assertEqual(R._readable(empty * 25_000, "gzip"), b"")
        self.assertEqual(R.unpack(gzip.compress(b"x") * 5000, "gzip"), (None, b"x" * 5000))
        self.assertEqual(R.unpack(empty * (R.MEMBERS - 1) + gzip.compress(b"x"), "gzip"), (None, b"x"))
        self.assertLess(time.monotonic() - t, 20)                                    # a slow machine too; the square would take longer on a fast one
        with mock.patch.object(R, "_inflate", side_effect=R._inflate) as f:             # and a small file that unpacks to a huge one stops early
            self.assertEqual(len(R._readable(gzip.compress(b"#" * 5_000_000), "gzip")), R.ROBOTS_BYTES)
        self.assertEqual(f.call_args.args[3], R.ROBOTS_BYTES)

    def test_r53_every_record_says_that_the_rules_were_not_read(self):
        """The searches as the articles: their line of the log, a failed one too, and each thing they found (his 2026-12-28)."""
        import evergreen
        rss = b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title><item><title>Stone talks</title><link>https://n.example/1</link></item></channel></rss>'
        wiki = json.dumps({"query": {"pages": [{"pageid": 1, "lastrevid": 7}], "search": [{"title": "Stone", "pageid": 1, "snippet": "s", "timestamp": "2026-12-01T00:00:00Z"}]}}).encode()
        asks = [T.req("news_search", query="stone", days=3), T.req("quote_search", phrase="stone talks", days=3), T.req("wiki", query="stone")]
        with mock.patch.object(evergreen, "GOOGLE", self.base + "/rss?q={q}+when:{days}d"), mock.patch.object(R, "WIKI_API", self.base + "/w/api.php"):
            for status, marks in ((503, ["ROBOTS_NOT_READ"]), (404, []), (503, ["ROBOTS_NOT_READ"])):
                self.file(b"", status=status)
                self.srv.pages["/rss"], self.srv.pages["/w/api.php"] = [(200, {"Content-Length": str(len(x))}, x) for x in (rss, wiki)]
                R._known.clear()
                x = I.Investigation(R.handlers())
                x.start_round()
                rows = x.run(asks)
                self.assertEqual([(r["result"], r["marks"]) for r in rows], [("ran", marks)] * 3, rows)
                self.assertEqual([i["marks"] for i in x.items], [marks] * 3)
                self.srv.pages["/rss"] = self.srv.pages["/w/api.php"] = (500, {"Content-Length": "0"}, b"")
                x = I.Investigation(R.handlers())
                x.start_round()
                self.assertEqual([(r["result"], r["marks"]) for r in x.run(asks)], [("failed", marks)] * 3)
        self.assertEqual(I._marks(I.Found([1], ["ROBOTS_NOT_READ", "a text"])), ["ROBOTS_NOT_READ"])            # only the fixed ones
        self.assertEqual((I._marks([1]), I._marks(None), I._marks(ValueError())), ([], [], []))

    def test_r53_an_article_s_line_of_the_log(self):
        for status, marks in ((503, ["HTML_END_SEEN", "ROBOTS_NOT_READ"]), (404, ["HTML_END_SEEN"])):
            self.file(b"", status=status)
            R._known.clear()
            x = I.Investigation({**R.handlers(), "news_search": lambda p: [{"title": "t", "link": self.base + k} for k in ("/a", "/gone")]})
            x.start_round()
            x.run([T.req("news_search", query="stone", days=3)])
            x.start_round()
            rows = x.run([T.req("article_read", link=self.base + k) for k in ("/a", "/gone")])
            self.assertEqual([(r["result"], r["marks"]) for r in rows], [("ran", marks), ("failed", marks[1:])])

    def tries(self, *answers, host="127.0.0.1"):
        """The file as each next asking gets it: bytes = cut after them, a number = that status, else a whole answer."""
        left = list(answers)

        def answer(me):
            x = left.pop(0) if len(left) > 1 else left[0]
            return x if isinstance(x, tuple) else (x, {"Content-Length": "0"}, b"") if isinstance(x, int) else (200, {"Content-Length": str(len(x) + 99)}, x)
        self.srv.pages[host, "/robots.txt"] = answer

    def shut(self, *paths, base=None):
        """Which of these the reader refuses to ask for."""
        return [x for x in paths if R.article({"link": (base or self.base) + x})[0]["reading"]["reasons"] == ["ROBOTS"]]

    def test_r61_each_try_of_one_asking_counts(self):
        """The second answer broke elsewhere, or is shorter, or is no file at all: what the first one closed stays closed (D127)."""
        one, two = rules("Disallow: /one\nAllow: /a-long-line-that-makes-this-piece-the-longer-one") + b"\n", rules("Disallow: /two") + b"\n"
        loose = (200, {}, two)                                                       # no proven end
        for tries, want in (((one, two), ["/one", "/two"]), ((two, one), ["/one", "/two"]), ((one, loose), ["/one", "/two"]), ((one, 500), ["/one"]), ((one, 403), ["/one"]),
                            ((one, (200, {"Content-Length": "13"}, b"<html></html>")), ["/one"]), ((one, (200, {"Content-Length": "5", "Content-Encoding": "br"}, b"xxxxx")), ["/one"])):
            R._known.clear()
            self.tries(*tries)
            self.assertEqual(self.shut("/one", "/two", "/three"), want, tries)
            self.assertFalse(R._known[self.base][2])
        whole = (200, {"Content-Length": str(len(two))}, two)
        for last, want in ((whole, ["/two"]), (404, []), (410, [])):                 # the second try got the whole file, or there is none
            R._known.clear()
            self.tries(one, last)
            self.assertEqual(self.shut("/one", "/two"), want)
            self.assertTrue(R._known[self.base][2])

    def test_r62_no_ban_goes_until_a_whole_file_comes(self):
        """Five askings, a quarter of an hour apart, each cut after another ban; then all that is not a whole new file."""
        paths = [f"/p{n}" for n in range(10)]
        for whole, want in ((404, []), (410, []), ((200, {"Content-Length": str(len(rules("Disallow: /new")))}, rules("Disallow: /new")), ["/new"])):
            for first in (None, rules("Disallow: /old")):                            # with and without a whole file before them
                R._known.clear()
                old = []
                if first:
                    self.file(first)
                    self.assertEqual(self.shut("/old", "/p0"), ["/old"])
                    old = ["/old"]
                    self.later(R.ROBOTS_KEPT + 1)
                for n in range(5):
                    self.tries(rules(f"Disallow: /p{2 * n}") + b"\n", rules(f"Disallow: /p{2 * n + 1}") + b"\n")
                    self.assertEqual(self.shut("/old", *paths), old + paths[:2 * n + 2])
                    self.later(R.ROBOTS_AGAIN + 1)
                for nothing in (500, 503, 401, 403, 429, (200, {"Content-Length": "13"}, b"<html></html>"), (200, {}, b""), (200, {}, rules("Allow: /")), b"", (302, {"Location": "/robots.txt", "Content-Length": "0"}, b"")):
                    self.tries(nothing)
                    self.assertEqual(self.shut("/old", "/new", *paths), old + paths, nothing)
                    self.assertFalse(R._known[self.base][2])
                    self.later(R.ROBOTS_AGAIN + 1)
                self.tries(whole)
                self.assertEqual(self.shut("/old", "/new", *paths), want)

    def test_r62_nor_a_ban_that_was_read_on_another_host_s_way(self):
        """Its host is asked anew for its own page, and when the file cannot be read then, the bans of the piece hold."""
        self.moved(self.other + "/f")
        self.tries(rules("Disallow: /b\nDisallow: /f") + b"\n", host="localhost")
        self.assertEqual(self.shut("/b"), [])                                        # our file could not be asked for: theirs closes /f
        self.tries(503, host="localhost")
        self.srv.every.clear()
        self.assertEqual(self.shut("/b", "/a", base=self.other), ["/b"])
        self.assertEqual([p for _, h, p in self.srv.every if h == "localhost"], ["/robots.txt", "/a"])
        self.later(R.ROBOTS_AGAIN + 1)
        self.tries(404, host="localhost")
        self.assertEqual(self.shut("/b", base=self.other), [])

    def test_r63_the_kept_bans_have_a_limit(self):
        same = rules("Disallow: /b") + b"\n"
        self.tries(same)
        for _ in range(30):
            self.assertEqual(self.shut("/b"), ["/b"])
            self.later(R.ROBOTS_AGAIN + 1)
        self.assertEqual(len(R._known[self.base][1]), 1)                             # the same piece is kept once

        size = R._heap
        most = R.robots.read(b"user-agent:*\n" + b"allow:x\n" * (R.ROBOTS_BYTES // 8 - 2))
        self.assertLess(size([most]), R.ROBOTS_ROOM * 0.7)                           # one file, however it is made, is never too much
        body = gzip.compress(b"user-agent:*\n" + b"disallow:/a\n" * (R.ROBOTS_BYTES // 3))      # small on the way, four times too long when unpacked
        self.file(body, headers={"Content-Encoding": "gzip"})
        R._known.clear()
        self.assertEqual(self.shut("/a"), ["/a"])
        self.assertLessEqual(size(R._known[self.base][1]), size([most]) + 1000)
        host, peak = R.BLANK, 0
        for n in range(60):                                                          # hours of large pieces, each another one
            host = R._learnt(host, [(n + 1, R.robots.read(b"user-agent:*\n" + b"".join(b"disallow:/%d-%d\n" % (n, k) for k in range(20_000)), whole=False))], False, n + 1)
            peak = max(peak, size(host.sets))
            for k in (0, n):
                self.assertFalse(all(R.robots.allows(x, f"https://x.example/{k}-7") for x in host.sets), (n, k))       # and yet every ban holds
        self.assertLessEqual(peak, R.ROBOTS_ROOM)
        with mock.patch.object(R, "ROBOTS_ROOM", 3000):                               # on the wire: closed when it is too much, open again with a whole file
            R._known.clear()
            for n in range(16):
                self.tries(rules(f"Disallow: /p{n}") + b"\n")
                self.assertEqual(self.shut("/p0", f"/p{n}"), ["/p0", f"/p{n}"] if n else ["/p0", "/p0"])
                self.later(R.ROBOTS_AGAIN + 1)
            self.assertEqual(R._known[self.base][1][0], {"*": [(False, "/")]})
            self.tries(404)
            self.assertEqual(self.shut("/p0", "/a"), [])

    def test_r63_a_small_file_takes_little(self):
        """A thousand names with a thousand rules: each name would get them all."""
        import tracemalloc
        body = b"".join(b"User-agent: %s\n" % (chr(97 + i % 26) + chr(97 + i // 26 % 26) + chr(97 + i // 676)).encode() for i in range(4000)) + b"User-agent: *\n" + b"disallow:/b\n" * 4000
        tracemalloc.start()
        try:
            got = R.robots.read(body)
            self.assertLess(tracemalloc.get_traced_memory()[1], 20 * 2 ** 20)
        finally:
            tracemalloc.stop()
        self.assertEqual((list(got), len(got["*"])), (["*"], 4000))
        self.assertIsNotNone(R.robots.read(b"<!-- x -->\nUser-agent: other\nDisallow: /"))      # a file for others only is a file all the same

    def test_r63_too_many_parts_are_no_whole_file(self):
        """Over the limit of parts the reading stops before the standard's 500 KiB: that ends no older ban."""
        self.file(rules("Disallow: /b"))
        self.assertEqual(self.shut("/b"), ["/b"])
        self.later(R.ROBOTS_KEPT + 1)
        body = gzip.compress(rules("Disallow: /c") + b"\n") + gzip.compress(b"") * (R.MEMBERS + 5)
        self.file(body, headers={"Content-Encoding": "gzip", "Content-Length": str(len(body))})
        self.assertEqual(self.shut("/a", "/b", "/c"), ["/b", "/c"])
        self.assertFalse(R._known[self.base][2])

    def test_r64_names_that_never_answer(self):
        """A question to the name server cannot be stopped; a hundred of them must not leave a hundred threads."""
        free, asked = threading.Event(), []

        def dead(host, *a, **kw):
            asked.append(host)
            if host.startswith("dead"):
                free.wait(60)
                raise socket.gaierror("no such name")
            return REAL_LOOK("127.0.0.1", *a, **kw)
        mine = lambda: sum("(ask)" in x.name for x in threading.enumerate())         # the questions alone: a thread of an earlier test's server may still be ending
        with mock.patch.object(socket, "getaddrinfo", dead):
            try:
                for _ in range(40):                                                  # one name, asked for again and again
                    with self.assertRaises(OSError):
                        R._names("dead.example", 80, 0.005)
                self.assertEqual((asked, mine()), (["dead.example"], 1))
                self.assertTrue(R._names("good.example", 80, 5))                     # and the others are served meanwhile
                for n in range(100):
                    with self.assertRaises(OSError):
                        R._names(f"dead{n}.example", 80, 0.005)
                self.assertEqual(mine(), R.LOOKUPS)
                self.assertEqual(len(R._asked), R.LOOKUPS)
                t = time.monotonic()
                with self.assertRaises(OSError):                                     # no room: refused in time, not held
                    R._names("good.example", 80, 0.2)
                self.assertLess(time.monotonic() - t, 2)
            finally:
                free.set()
            self.assertTrue(R._names("good.example", 80, 10))                        # room again
        for _ in range(100):
            if not R._asked and not mine():
                break
            time.sleep(0.05)
        self.assertEqual((R._asked, mine()), ({}, 0))

    def test_r64_one_answer_for_all_who_ask(self):
        """Each of them looks at it for himself: an address inside a network opens for nobody."""
        go = threading.Event()

        def slow(*a, **kw):
            go.wait(10)
            return REAL_LOOK("127.0.0.1", 80, type=socket.SOCK_STREAM)
        got = []

        def ask():
            try:
                got.append(R._where("turn.example", 80, 10))
            except OSError as exc:
                got.append(str(exc))
        for public, want in ((True, ["127.0.0.1"]), (False, "not a public address")):
            got.clear()
            go.clear()
            with mock.patch.object(socket, "getaddrinfo", side_effect=slow) as looks, mock.patch.object(R, "_public", lambda ip: public), \
                    mock.patch.object(R, "LOOKUPS", 1):                              # also when there is no room for another question
                crowd = [threading.Thread(target=ask) for _ in range(8)]
                for x in crowd:
                    x.start()
                time.sleep(0.2)
                go.set()
                for x in crowd:
                    x.join()
            self.assertEqual((got, looks.call_count), ([want] * 8, 1))

    def crowd(self, *jobs):
        """All at once, each in a thread of its own; their answers in order."""
        out, start = [None] * len(jobs), threading.Barrier(len(jobs))

        def run(n):
            start.wait(10)
            out[n] = jobs[n]()
        all_ = [threading.Thread(target=run, args=(n,), daemon=True) for n in range(len(jobs))]
        for x in all_:
            x.start()
        end = time.monotonic() + 90
        for x in all_:
            x.join(max(0, end - time.monotonic()))
        stuck = [x.ident for x in all_ if x.is_alive()]
        if stuck:
            frames = sys._current_frames()
            self.fail(f"{len(stuck)} stuck, {R.state()}\n" + "\n".join("".join(traceback.format_stack(frames[i])) for i in stuck[:4] if i in frames))
        return out

    def test_r65_readings_side_by_side(self):
        """The mark is of the reading it belongs to: another one beside it neither lends it nor takes it away."""
        bad, good = self.world("bad.example", "good.example")
        self.srv.pages["/slow"] = lambda me: time.sleep(0.02) or self.srv.pages["/a"]
        self.file(b"", "bad.example", 503)
        self.file(b"", "good.example", 404)

        def read(host):
            return lambda: R.article({"link": host + "/slow"})[0]["reading"]["marks"]

        def search(host, boom):
            def ask(params):
                R._send(host + "/slow", {})
                if boom:
                    raise R.Failed("NO_ANSWER")
                return [1]

            def run():
                try:
                    return R._noted(ask)({}).marks
                except R.Failed as exc:
                    return exc.marks
            return run
        jobs = [f for h in (bad, good) for f in (read(h), search(h, False), search(h, True))]
        want = [["HTML_END_SEEN", "ROBOTS_NOT_READ"], ["ROBOTS_NOT_READ"], ["ROBOTS_NOT_READ"], ["HTML_END_SEEN"], [], []]
        for _ in range(15):
            R._known.clear()
            self.assertEqual(self.crowd(*jobs * 2), want * 2)
        R._send(bad + "/a", {})                                                      # outside a reading nobody notes, and nothing is left behind
        self.assertIsNone(R._not_read.get())
        with R._noting():
            R._note(bad)
            with R._noting():
                self.assertEqual(R._marks(), [])
            self.assertEqual(R._marks(), ["ROBOTS_NOT_READ"])

    def test_r65_two_that_learn_different_bans_at_once(self):
        """One reads the host's file on another host's way, the other for a page of that host: neither knows of the other's piece."""
        pages, both, first = [b"/one", b"/two"], threading.Barrier(2), threading.Event()

        def answer(me):
            path = pages.pop()
            first.set()
            both.wait(10)
            return 200, {}, b"User-agent: *\nDisallow: " + path + b"\n"
        self.moved(self.other + "/f")
        self.srv.pages["localhost", "/robots.txt"] = answer
        self.crowd(lambda: R.article({"link": self.base + "/a"}), lambda: first.wait(10) and R.article({"link": self.other + "/a"}))
        self.assertEqual(pages, [])
        self.assertEqual(self.shut("/one", "/two", "/a", base=self.other), ["/one", "/two"])

    def test_r65_the_silence_of_several(self):
        """The first one shuts the screen and the log, the last one opens them, in whatever order they end."""
        out, old, a, b = sys.stdout, logging.root.manager.disable, R.quiet(), R.quiet()
        a.__enter__()
        inside = sys.stdout
        b.__enter__()
        a.__exit__(None, None, None)
        self.assertIs(sys.stdout, inside)
        self.assertEqual(logging.root.manager.disable, logging.CRITICAL)
        b.__exit__(None, None, None)
        self.assertEqual((sys.stdout is out, logging.root.manager.disable), (True, old))
        with self.assertRaises(ZeroDivisionError), R.quiet():
            1 / 0
        self.assertEqual((sys.stdout is out, logging.root.manager.disable), (True, old))

    def asked(self, host="127.0.0.1"):
        return [p for _, h, p in self.srv.every if h == host].count("/robots.txt")

    def slow_file(self, then, host="127.0.0.1", wait=0.3):
        def answer(me):
            time.sleep(wait)
            return then
        self.srv.pages[host, "/robots.txt"] = answer

    def test_r66_many_at_once_ask_once(self):
        """Forty readings of one host: its file is asked for once, and each gets the same rules and a mark of its own."""
        ban = rules("Disallow: /b")
        whole = (200, {"Content-Length": str(len(ban))}, ban)
        for then, marks in ((whole, []), ((404, {"Content-Length": "0"}, b""), []), ((503, {"Content-Length": "0"}, b""), ["ROBOTS_NOT_READ"]), ((200, {}, ban), ["ROBOTS_NOT_READ"])):
            self.slow_file(then)
            for _ in range(2):                                                       # the second time from what is known
                R._known.clear()
                self.srv.every.clear()
                got = self.crowd(*[lambda: R.article({"link": self.base + "/b"})[0]["reading"]] * 40)
                self.assertEqual(self.asked(), 1)
                self.assertEqual({(tuple(r["reasons"]) == ("ROBOTS",), "ROBOTS_NOT_READ" in r["marks"]) for r in got}, {(then[2] == ban, bool(marks))})
                self.assertEqual(R._flying, {})
        self.crowd(*[lambda: R.article({"link": self.base + "/a"})] * 10)
        self.assertEqual(self.asked(), 1)

    def test_r66_a_try_that_breaks(self):
        """Two tries for all together, and both pieces hold for all."""
        self.tries(rules("Disallow: /one") + b"\n", rules("Disallow: /two") + b"\n")
        got = self.crowd(*[lambda p=p: R.article({"link": self.base + p})[0]["reading"]["reasons"] for p in ("/one", "/two", "/a")] * 8)
        self.assertEqual((got, self.asked()), ([["ROBOTS"], ["ROBOTS"], []] * 8, 2))

    def test_r66_the_end_frees_everyone(self):
        """The file never ends: all are free when the one reading is over, and read their page with the mark (D127)."""
        self.slow_file((200, {}, b""), wait=30)
        t = time.monotonic()
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.6):
            got = self.crowd(*[lambda: R.article({"link": self.base + "/a"})[0]["reading"]["marks"]] * 20)
        self.assertLess(time.monotonic() - t, 20)
        self.assertEqual((got, self.asked(), R._flying), ([["HTML_END_SEEN", "ROBOTS_NOT_READ"]] * 20, 1, {}))

    def test_r66_an_error_frees_everyone(self):
        """The reading itself falls: the next of those who wait takes it over, nobody hangs."""
        falls, real = [1, 1, 1], R._ask_rules

        def ask(*a):
            time.sleep(0.2)
            if falls:
                falls.pop()
                raise MemoryError
            return real(*a)

        def read():
            try:
                return R._rules(self.base)
            except MemoryError:
                return "fell"
        self.file(rules("Disallow: /b"))
        with mock.patch.object(R, "_ask_rules", ask):
            got = self.crowd(*[read] * 10)
        self.assertEqual(sorted(x if x == "fell" else str(x[1]) for x in got), ["True"] * 7 + ["fell"] * 3)
        self.assertEqual((R._flying, self.asked()), ({}, 1))

    def test_r66_a_reading_that_does_not_come_back(self):
        """Its end is certain, but whoever waits does not build on that: after a time he asks himself."""
        stuck = R._Flight(R._Trip(), True)
        R._flying[self.base] = stuck
        self.addCleanup(R._flying.clear)
        self.file(rules("Disallow: /b"))
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.2):
            t = time.monotonic()
            self.assertEqual(self.shut("/b"), ["/b"])
            self.assertLess(time.monotonic() - t, 3)

    def test_r67_on_the_way_of_many(self):
        """Twenty hosts whose files lie on one more host: that one's rules are asked for once for all."""
        names = [f"m{n}.example" for n in range(20)]
        hosts, there = self.world(*names), self.other
        self.lies("localhost", "/f", rules("Disallow: /b"))
        for then, mark in ((rules("Disallow: /x"), False), (None, True)):
            for n in names:
                self.moved(there + "/f", n)
            now, top = [0], [0]

            def file(me, answer=(200, {"Content-Length": str(len(then))}, then) if then else (503, {"Content-Length": "0"}, b"")):
                now[0] += 1
                top[0] = max(top[0], now[0])
                time.sleep(0.3)
                now[0] -= 1
                return answer
            self.srv.pages["localhost", "/robots.txt"] = file
            R._known.clear()
            self.srv.every.clear()
            got = self.crowd(*[lambda h=h, p=p: R.article({"link": h + p})[0]["reading"] for h, p in zip(hosts, ["/a", "/b"] * 10)])
            self.assertEqual([r["reasons"] for r in got], [[], ["ROBOTS"]] * 10)
            self.assertEqual({"ROBOTS_NOT_READ" in r["marks"] for r in got}, {mark})
            self.assertEqual(top[0], 1)                                              # never two at a time
            self.assertLessEqual(self.asked("localhost"), 1 if then else len(names))         # unread on another's way it is asked for anew, by each way once at most
            self.assertEqual(R._flying, {})

    def until(self, what):
        """Waits for a state, not for a time; the limit is only for a test that has failed already."""
        end = time.monotonic() + 60
        while not what():
            self.assertLess(time.monotonic(), end, R.state())
            time.sleep(0.005)

    def test_r67_a_page_does_not_wait_for_another_host_s_way(self):
        """The way of one stands before two's file and gets no answer. Two's own page asks for itself and is through while the
        way still stands. (Until 2026-12-29 this went by sleeping; on a slow machine the page came before the way did, and
        then the way rightly waited for the page: another case.)"""
        one, two = self.world("one.example", "two.example")
        way_asks, page_through = threading.Event(), threading.Event()
        ban, asked = rules("Disallow: /b"), []

        def two_file(me):
            asked.append(1)
            if len(asked) == 1:
                way_asks.set()
                page_through.wait(60)
                return 503, {"Content-Length": "0"}, b""
            return 200, {"Content-Length": str(len(ban))}, ban
        self.moved(two + "/f", "one.example")
        self.srv.pages["two.example", "/robots.txt"] = two_file

        def page():
            way_asks.wait(60)
            got = self.shut("/b", base=two), R._flying.get(two), R.state()["readings"]
            page_through.set()
            return got
        got = self.crowd(lambda: R.article({"link": one + "/a"})[0]["reading"]["status"], page)
        self.assertEqual((got[1], len(asked)), ((["/b"], None, 2), 2))               # the way's two readings were still open

    def test_r67_pages_share_theirs_after_a_way_has_ended(self):
        """One page's reading stands; the way that asked before it ends; the next pages join the page's reading and ask no third time."""
        one, two = self.world("one.example", "two.example")
        way_asks, page_asks, way_over, all_in = (threading.Event() for _ in range(4))
        ban, asked = rules("Disallow: /b"), []

        def two_file(me):
            asked.append(1)
            if len(asked) == 1:
                way_asks.set()
                page_asks.wait(60)
                return 403, {"Content-Length": "0"}, b""
            page_asks.set()
            all_in.wait(60)
            return 200, {"Content-Length": str(len(ban))}, ban
        self.moved(two + "/f", "one.example")
        self.srv.pages["two.example", "/robots.txt"] = two_file
        read = lambda h, p: R.article({"link": h + p})[0]["reading"]["reasons"]

        def next_one():
            way_over.wait(60)
            return read(two, "/b")

        def way():
            read(one, "/a")
            way_over.set()

        def opens():
            self.until(lambda: way_over.is_set() and R._count["waiting"] == 2)
            all_in.set()
        got = self.crowd(way, lambda: way_asks.wait(60) and read(two, "/b"), next_one, next_one, opens)
        self.assertEqual((got[1:4], len(asked)), ([["ROBOTS"]] * 3, 2))

    def test_r67_an_unfinished_way_is_nobody_else_s_answer(self):
        """On the ways of two others the same rules are wanted. The first way's time ends with nothing read: the second does not
        take that for the host's word, it asks itself."""
        three, calls, first = self.world("three.example")[0], [], threading.Event()
        short, long = R._Trip(), R._Trip()

        def ask(origin, trip):
            calls.append(trip)
            if trip is short:
                first.set()
                self.until(lambda: R._count["waiting"] == 1)
                short.end = time.monotonic() - 1
                return [], False, next(R._turns)
            return self.told([{"*": [(False, "/f")]}])
        with mock.patch.object(R, "_ask_rules", ask):
            got = self.crowd(lambda: R._rules(three, short), lambda: first.wait(60) and R._rules(three, long))
        self.assertEqual((got, calls), ([([], False), ([{"*": [(False, "/f")]}], True)], [short, long]))

    def test_r67_what_a_ring_is(self):
        x, y, z = R._Trip(), R._Trip(), R._Trip()
        of_x, of_y, of_z = (R._Flight(t, True) for t in (x, y, z))
        self.assertFalse(R._in_a_ring(of_x, None))                                   # a page holds nothing others wait for
        x.waits, y.waits = of_y, of_z
        self.assertTrue(R._in_a_ring(of_x, z))
        self.assertFalse(R._in_a_ring(of_x, R._Trip()))
        of_y.done.set()                                                              # over: x goes on, and waits for nobody
        self.assertFalse(R._in_a_ring(of_x, z))

    def test_r67_no_ring_of_waiting(self):
        """Each host's rules lie behind the next one's, and all are wanted at the same time: nobody waits for himself."""
        for size in (2, 3, 6):
            names = [f"r{size}{n}.example" for n in range(size)]
            hosts = self.world(*names)
            for n, name in enumerate(names):
                self.slow_file((302, {"Location": hosts[(n + 1) % size] + "/f", "Content-Length": "0"}, b""), name, 0.05)
            for _ in range(4):
                R._known.clear()
                self.srv.every.clear()
                t = time.monotonic()
                got = self.crowd(*[lambda h=h: R.article({"link": h + "/a"})[0]["reading"] for h in hosts * 3])
                self.assertLess(time.monotonic() - t, 40)                            # far from the 60 seconds of a wait that only time ends
                self.assertEqual({r["status"] for r in got}, {"NO_CUT_FOUND"})
                self.assertIn("ROBOTS_NOT_READ", [m for r in got for m in r["marks"]])
                self.assertLessEqual(sum(self.asked(n) for n in names), size * size + size)
                self.assertEqual(R._flying, {})

    def many(self, count, rules_each, ask=None):
        """Hosts with large files of their own, learnt one after another without a server."""
        files = {f"https://h{n}.example": n for n in range(count)}
        big = lambda n: R.robots.read(b"user-agent:*\n" + b"".join(b"disallow:/%d-%d\n" % (n, k) for k in range(rules_each)))
        return files, lambda origin, trip: self.told([big(files[origin])])

    def told(self, sets, full=True):
        """What _ask_rules gives back."""
        turn = next(R._turns)
        return [(turn, x) for x in sets], full, turn

    def takes(self, sets):
        return R._sized("https://h0.example", R._Host(sets=sets, turns=(1,), full=True)).size

    def closed(self, origin, path):
        return not all(R.robots.allows(x, origin + path) for x in R._rules(origin)[0])

    def test_r68_all_hosts_together_have_a_limit(self):
        """The largest others give theirs up; none of the bans is lost, and a file read again brings the very rules back."""
        files, whole = self.many(40, 3000)
        room = self.takes([whole("https://h0.example", None)[0][0][1]]) * 5
        with mock.patch.object(R, "ROBOTS_ALL", room), mock.patch.object(R, "_ask_rules", whole):
            R._known["https://small.example"] = R._Host(time.monotonic(), [{"*": [(False, "/x")]}], True, 200, (0,))
            for origin in files:
                R._rules(origin)
                self.assertLessEqual(sum(x[3] for x in R._known.values()), room)
            self.assertEqual(R._known["https://small.example"][2], True)             # the small one stayed
            shut = [o for o in files if R._known[o][1] == [R.SHUT]]
            self.assertGreaterEqual(len(shut), 35)
            back = shut[0]
            self.assertEqual((self.closed(back, "/0-7"), self.closed(back, "/other")), (True, False))      # asked again: exactly its rules
            gone = next(o for o in files if R._known[o][1] == [R.SHUT])
            with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([], False)):        # and when it cannot be read again
                self.assertTrue(self.closed(gone, f"/{files[gone]}-7"))
                self.assertFalse(R._rules(gone)[1])                                  # the record says so
                self.assertEqual(R._rules("https://new.example"), ([], False))       # a host of which nothing was read is not closed (D127)
            self.later(R.ROBOTS_AGAIN + 1)
            with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([])):         # a whole new file, or none, opens it
                self.assertFalse(self.closed(gone, f"/{files[gone]}-7"))

    def test_r68_one_large_file_for_many_middling_ones(self):
        """As many give theirs up as it takes, and no more."""
        ban = lambda n, k: [{"*": [(False, f"/{n}-{i}") for i in range(k)]}]
        files = {f"https://h{n}.example": ban(n, 100) for n in range(10)}
        big = "https://big.example"
        files[big] = ban("big", 550)
        one = self.takes(ban(0, 100))
        with mock.patch.object(R, "ROBOTS_ALL", one * 10 + 1000), mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told(files[origin])):
            for o in files:
                R._rules(o)
            self.assertLessEqual(sum(x[3] for x in R._known.values()), one * 10 + 1000)
            shut = [x.size for x in R._known.values() if x.sets == [R.SHUT]]
            self.assertGreater(len(shut), 2)
            self.assertGreater(sum(x[3] for x in R._known.values()) + one - shut[0], one * 10 + 1000)      # one fewer would have been too few
            self.assertEqual(R._known[big][1], files[big])

    def test_r68_from_many_hosts_at_once(self):
        files, whole = self.many(48, 1500)
        room = self.takes([whole("https://h0.example", None)[0][0][1]]) * 4
        with mock.patch.object(R, "ROBOTS_ALL", room), mock.patch.object(R, "_ask_rules", whole):
            got = self.crowd(*[lambda o=o, n=n: (self.closed(o, f"/{n}-3"), self.closed(o, "/other")) for o, n in files.items()])
            self.assertEqual(got, [(True, False)] * 48)                              # each got its own rules, whatever was given up meanwhile
            self.assertLessEqual(sum(x[3] for x in R._known.values()), room)
            for o in files:
                self.assertFalse(all(R.robots.allows(x, f"{o}/{files[o]}-3") for x in R._known[o][1]))

    def test_r68_on_the_wire(self):
        one, two = self.world("one.example", "two.example")
        for host, ban in (("one.example", "/b"), ("two.example", "/c")):
            self.file(rules(f"Disallow: {ban}\nDisallow: /long-{'x' * 300}"), host)
        with mock.patch.object(R, "ROBOTS_ALL", self.takes([R.robots.read(rules("Disallow: /b\nDisallow: /long-" + "x" * 300))]) + self.takes([R.SHUT]) + 100):
            self.assertEqual(self.shut("/b", "/a", base=one), ["/b"])
            self.assertEqual(self.shut("/c", "/a", base=two), ["/c"])
            self.assertEqual(R._known[one][1], [R.SHUT])
            self.assertEqual(self.shut("/b", "/a", base=one), ["/b"])                # asked again and known again
            self.assertEqual(R._known[two][1], [R.SHUT])
            self.file(b"", "two.example", 503)
            got = R.article({"link": two + "/c"})[0]["reading"]
            self.assertEqual((got["reasons"], got["marks"]), (["ROBOTS"], ["ROBOTS_NOT_READ"]))        # closed, and it shows why
            self.later(R.ROBOTS_AGAIN + 1)
            self.file(b"", "two.example", 404)
            self.assertEqual(self.shut("/c", "/a", base=two), [])

    def test_r69_one_host_too_many(self):
        """Hosts without a ban are forgotten first. When all have bans, a new one is not asked for anything, not even its file."""
        names = [f"q{n}.example" for n in range(6)]
        hosts = self.world(*names)
        for n, name in enumerate(names):
            self.file(rules("Disallow: /b") if n not in (1, 5) else b"", name)
        with mock.patch.object(R, "ROBOTS_HOSTS", 3):
            for h in hosts[:4]:
                self.shut("/b", base=h)
            self.assertEqual(set(R._known), {hosts[0], hosts[2], hosts[3]})
            self.srv.every.clear()
            got = R.article({"link": hosts[4] + "/a"})[0]
            self.assertEqual((got["reading"]["status"], got["reading"]["reasons"], self.srv.every), ("FAILED", ["ROBOTS_NO_ROOM"], []))
            self.assertIsNone(D.reading_problem(got["reading"], None))
            for h in (hosts[0], hosts[2], hosts[3]):
                self.assertEqual(self.shut("/b", "/a", base=h), ["/b"])              # those known go on as before
            self.later(R.ROBOTS_KEPT + 1)
            self.moved(hosts[5] + "/f", names[0])                                    # nor on another host's way
            self.assertEqual(self.shut("/b", "/a", base=hosts[0]), ["/b"])
            self.assertNotIn("q5.example", [h for _, h, _ in self.srv.every])
            self.assertEqual(R._flying, {})

    def heap(self, count, file, room=None):
        """(what the memory grew by, what the reader counts) after so many hosts were learnt; the readings themselves are over."""
        import gc
        import tracemalloc
        R._known.clear()
        with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([R.robots.read(file(int(origin[9:-8])).encode())])), mock.patch.object(R, "ROBOTS_ALL", room or R.ROBOTS_ALL):
            gc.collect()
            tracemalloc.start()
            try:
                for n in range(count):
                    R._rules(f"https://h{n}.example")
                gc.collect()
                return tracemalloc.get_traced_memory()[0], sum(x.size for x in R._known.values())
            finally:
                tracemalloc.stop()
                R._known.clear()

    def test_r69_the_size_is_the_real_one(self):
        """Never less than the memory really taken, with every list, pair and name; not much more either."""
        head = "User-agent: *\n"
        for name, count, file in (("many short rules", 3, lambda n: head + "".join(f"Disallow: /{n}-{k}\n" for k in range(20_000))),
                                  ("long ones", 3, lambda n: head + "".join(f"Disallow: /{n}-{k}-{'l' * 90}\n" for k in range(4000))),
                                  ("two bytes a letter", 3, lambda n: head + "".join(f"Disallow: /{n}-{k}-ა\n" for k in range(9000))),
                                  ("four", 3, lambda n: head + "".join(f"Disallow: /{n}-{k}-\U0001f600\n" for k in range(9000))),
                                  ("both groups", 40, lambda n: "User-agent: nbarumorspipeline\nDisallow: /x\n" + head + "".join(f"Disallow: /{n}-{k}\n" for k in range(90))),
                                  ("one rule for each host", 2500, lambda n: head + f"Disallow: /{n}\n"),
                                  ("hosts without a ban", 2500, lambda n: head)):
            real, counted = self.heap(count, file)
            self.assertLessEqual(real, counted, name)
            self.assertLess(counted, 2 * real, name)
        room = 3 * 2 ** 20                                                           # and under the limit it is the memory that stays under it
        for file in (lambda n: head + "".join(f"Disallow: /{n}-{k}\n" for k in range(5000)), lambda n: head + "".join(f"Disallow: /{n}-{k}\n" for k in range(30))):
            real, counted = self.heap(700 if "/0-31\n" not in file(0) else 40, file, room)
            self.assertLessEqual(counted, room)
            self.assertLessEqual(real, room)

    def test_r70_ten_thousand_hosts_at_once(self):
        """All begin at the same moment: the places are counted before anything is asked, and few requests are out at a time.
        One process of this size is all a machine may have room for (32 000 threads on the usual one): READER_HOSTS makes it smaller
        for runs side by side."""
        p = mock.patch.object(R, "ROBOTS_HOSTS", int(os.environ.get("READER_HOSTS", R.ROBOTS_HOSTS)))
        p.start()
        self.addCleanup(p.stop)
        count, now, peak, asked, lock = R.ROBOTS_HOSTS + 500, [0], [0], [0], threading.Lock()

        class Got:
            status, headers = 200, {"Content-Length": "26"}

            def __init__(self):
                self.left = [b"User-agent: *\nDisallow: /b"]

            def read1(self, *a, **kw):
                return self.left.pop() if self.left else b""

            def close(self):
                pass

        class Pool:
            def request(self, *a, **kw):
                with lock:
                    asked[0] += 1
                    now[0] += 1
                    peak[0] = max(peak[0], now[0])
                time.sleep(0.002)
                with lock:
                    now[0] -= 1
                return Got()
        out, go, ready, off = [], threading.Event(), threading.Semaphore(0), []

        def one(n):
            ready.release()
            go.wait(120)
            if off:
                return
            try:
                out.append(R._rules(f"https://h{n}.example")[1])
            except R._NoRoom:
                out.append("no room")
        old, often = threading.stack_size(131072), sys.getswitchinterval()
        sys.setswitchinterval(1)                                                     # Python wakes every thread that wants to run each 5 ms: ten thousand of them
                                                                                     # keep the machine busy with waking alone (measured without this reader too)
        try:
            with mock.patch.object(R, "_pool", Pool), mock.patch.object(R, "ROBOTS_TOTAL", 400):
                all_ = [threading.Thread(target=one, args=(n,), daemon=True) for n in range(count)]
                try:
                    for x in all_:
                        x.start()
                except RuntimeError:                                                 # said at once, and the others are let go
                    off.append(1)
                    go.set()
                    self.fail("this machine has no room for so many threads now")
                for _ in all_:
                    ready.acquire(timeout=120)
                go.set()
                end = time.monotonic() + 400
                for x in all_:
                    x.join(max(0, end - time.monotonic()))
                self.assertFalse(any(x.is_alive() for x in all_))
        finally:
            sys.setswitchinterval(often)
            threading.stack_size(old)
        self.assertLessEqual(peak[0], 16)
        self.assertEqual((len(R._known), out.count(True), out.count("no room"), asked[0]), (R.ROBOTS_HOSTS, R.ROBOTS_HOSTS, 500, R.ROBOTS_HOSTS))
        self.assertLessEqual(sum(x[3] for x in R._known.values()), R.ROBOTS_ALL)

    def test_r70_pages_too(self):
        """Sixty pages at once, on the wire: never more than sixteen together, and all of them read."""
        now, peak, lock = [0], [0], threading.Lock()

        def answer(me):
            with lock:
                now[0] += 1
                peak[0] = max(peak[0], now[0])
            time.sleep(0.05)
            with lock:
                now[0] -= 1
            return self.srv.pages["/a"]
        self.file(b"", status=404)
        for n in range(60):
            self.srv.pages[f"/p{n}"] = answer
        got = self.crowd(*[lambda n=n: R.article({"link": f"{self.base}/p{n}"})[0]["reading"]["status"] for n in range(60)])
        self.assertEqual((got, peak[0] <= 16), (["NO_CUT_FOUND"] * 60, True))

    def test_r70_no_thread_to_be_had(self):
        """The machine gives no more threads: nothing is asked without someone to end it, and nothing is left hanging."""
        self.file(rules("Disallow: /b"))
        real = threading.Thread.start

        def start(x):
            if x.name.startswith("Thread-") and getattr(x, "_target", None) is not None and "process_request" in repr(x._target):
                return real(x)                                                       # the test's own server
            raise RuntimeError("can't start new thread")
        with mock.patch.object(threading.Thread, "start", start):
            self.assertEqual(self.reads("/a")[0], "ROBOTS_NO_ROOM")                  # our own want: the host is not said to be silent
        self.assertEqual(self.reads("/b"), ("ROBOTS", False, ["/robots.txt"]))

    def test_r70_no_place_in_time(self):
        """Every place is taken until the end: then the host is asked for nothing, neither its file nor its page, for its rules were not
        even asked for. That is said by a code of its own, is not kept as an unread file, and all who waited are free together."""
        for _ in range(16):
            self.assertTrue(R._open[True].acquire(timeout=1))
        try:
            self.srv.every.clear()
            t = time.monotonic()
            with mock.patch.object(R, "ROBOTS_TOTAL", 4):
                got = self.crowd(*[lambda: R.article({"link": self.base + "/a"})[0]["reading"]] * R.READINGS)
            self.assertLess(time.monotonic() - t, 7)                                 # not one after another
            self.assertEqual({(r["status"], *r["reasons"]) for r in got}, {("FAILED", "ROBOTS_NO_ROOM")})
            self.assertEqual((self.srv.every, dict(R._known)), ([], {}))
        finally:
            for _ in range(16):
                R._open[True].release()
        self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])                        # a place again: as ever
        for _ in range(16):
            R._open[False].acquire()
        try:
            with mock.patch.object(R, "TOTAL", 0.4):
                self.assertEqual(self.reads("/a"), ("NO_ANSWER", False, []))         # a page's own end holds in the line as well
        finally:
            for _ in range(16):
                R._open[False].release()

    def test_r70_time_lost_in_the_line_is_not_the_host_s(self):
        """A place came free late and the host had too little time left: its file is not unread for that. A ban of its first try stays."""
        self.slow_file((200, {"Content-Length": "0"}, b""), wait=1.5)
        for _ in range(16):
            R._open[True].acquire()
        threading.Timer(0.6, R._open[True].release).start()
        try:
            with mock.patch.object(R, "ROBOTS_TOTAL", 1):
                self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], ["ROBOTS_NO_ROOM"])
        finally:
            for _ in range(15):
                R._open[True].release()
        class Once:
            """A place for the first requests, and none for the next."""
            given, most = 0, 1

            def acquire(self, blocking=True, timeout=0):
                self.given += 1
                if self.given > self.most and blocking:
                    time.sleep(timeout)
                return self.given <= self.most

            def release(self):
                pass
        self.tries(rules("Disallow: /b") + b"\n")
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.6), mock.patch.dict(R._open, {True: Once()}):
            self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], ["ROBOTS_NO_ROOM"])
        self.tries(503)
        self.assertEqual(self.shut("/b", "/a"), ["/b"])

        R._known.clear()                                                             # the line was before another host's rules, on the way of the second try
        self.tries(rules("Disallow: /b") + b"\n", (302, {"Location": self.other + "/f", "Content-Length": "0"}, b""))
        two = Once()
        two.most = 2
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.6), mock.patch.dict(R._open, {True: two}):
            self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], ["ROBOTS_NO_ROOM"])
        self.tries(503)
        self.assertEqual(self.shut("/b", "/a"), ["/b"])

    def test_r70_a_short_line_changes_nothing(self):
        """It stood in line for a moment and then the host itself had no file to give: that is an unread file as ever (D127)."""
        self.file(b"", status=503)
        for _ in range(16):
            R._open[True].acquire()
        threading.Timer(0.3, R._open[True].release).start()
        try:
            self.assertEqual(self.reads("/a"), ("OK", True, ["/robots.txt", "/a"]))
        finally:
            for _ in range(15):
                R._open[True].release()

    def test_r70_who_ran_out_of_time_speaks_for_himself(self):
        """On the ways of two others the same file is wanted. The first way ends in the line; the second has time left and asks itself."""
        calls = []

        def ask(origin, trip):
            calls.append(1)
            if len(calls) == 1:
                time.sleep(0.5)
                trip.starved = True
                return [], False, next(R._turns)
            return self.told([])
        out = []

        def first():
            try:
                R._rules(self.other, R._Trip())
            except R._Busy:
                out.append("busy")
        with mock.patch.object(R, "_ask_rules", ask):
            self.crowd(first, lambda: time.sleep(0.2) or out.append(R._rules(self.other, R._Trip())))
        self.assertEqual((out, len(calls)), (["busy", ([], True)], 2))

    def race(self, late, whole, then=()):
        """Two readings of other's file: one on the way of a page of ours, asked first and answered last; one for a page of its own."""
        first, over, n = threading.Event(), threading.Event(), []

        def answer(me):
            n.append(1)
            if len(n) == 1:
                first.set()
                over.wait(10)
                return late
            return whole if len(n) == 2 else then
        self.moved(self.other + "/f")
        self.srv.pages["localhost", "/robots.txt"] = answer

        def second():
            first.wait(10)
            try:
                return self.shut("/old", "/new", "/a", base=self.other)
            finally:
                self.then = R._known.get(self.other)
                over.set()
        return self.crowd(lambda: R.article({"link": self.base + "/a"})[0]["reading"], second)

    def test_r71_an_older_answer_that_comes_last(self):
        """The whole new file lifts the ban; the older reading, cut after that very ban, is through only afterwards."""
        old = rules("Disallow: /old") + b"\n"
        cut = (200, {}, old)                                                         # no proven end: a piece
        new = rules("Disallow: /new")
        for whole, want in (((200, {"Content-Length": str(len(new))}, new), ["/new"]), ((404, {"Content-Length": "0"}, b""), []), ((410, {"Content-Length": "0"}, b""), [])):
            R._known.clear()
            got = self.race(cut, whole)
            self.assertEqual(got[1], want)
            self.assertEqual(self.shut("/old", "/new", "/a", base=self.other), want)          # the old ban did not come back
            self.assertEqual((R._known[self.other], self.then.full), (self.then, True))       # untouched, its age too
        R._known.clear()                                                             # an older whole file does not lift a newer ban either
        self.race((200, {"Content-Length": str(len(old))}, old), (200, {"Content-Length": str(len(new))}, new))
        self.assertEqual(self.shut("/old", "/new", "/a", base=self.other), ["/new"])
        R._known.clear()                                                             # nor does an older 404
        self.race((404, {"Content-Length": "0"}, b""), (200, {"Content-Length": str(len(new))}, new))
        self.assertEqual(self.shut("/old", "/new", "/a", base=self.other), ["/new"])
        R._known.clear()                                                             # but of two pieces both hold, in any order
        self.race(cut, (200, {}, new))
        self.assertEqual(self.shut("/old", "/new", "/a", base=self.other), ["/old", "/new"])

    def test_r71_a_newer_ban_of_a_slow_reading_holds(self):
        """The older reading's second try goes out after the whole file came: what it closes is newer than that file (D127)."""
        late = rules("Disallow: /late") + b"\n"
        self.race((200, {"Content-Length": "999"}, rules("Disallow: /old") + b"\n"), (404, {"Content-Length": "0"}, b""), (200, {"Content-Length": "999"}, late))
        self.assertEqual(self.shut("/old", "/late", "/a", base=self.other), ["/late"])

    def test_r71_every_order(self):
        """All orders in which four answers can come, against the plain rule: what holds is the newest whole file and each piece newer than it."""
        import itertools
        ban = lambda n: {"*": [(False, f"/{n}")]}
        for wholes in itertools.product((False, True), repeat=4):
            newest = max((n for n in range(1, 5) if wholes[n - 1]), default=0)
            want = {f"/{n}" for n in range(1, 5) if n >= max(newest, 1)}
            for order in itertools.permutations(range(1, 5)):
                host = R.BLANK
                for n in order:
                    host = R._learnt(host, [(n, ban(n))], wholes[n - 1], n)
                self.assertEqual({r for x in host.sets for _, r in x["*"]}, want, (wholes, order))
                self.assertEqual(host.full, newest == 4, (wholes, order))
                self.assertEqual(len(host.sets), len(host.turns))

    def test_r71_given_up_bans_and_their_age(self):
        """A host that gave its rules up keeps their age: an older whole file does not open it, a newer one does."""
        x = lambda n: [(n, {"*": [(False, f"/{n}")]})]
        R._known["https://a.example"] = R._learnt(R.BLANK, x(5), True, 5)
        with mock.patch.object(R, "ROBOTS_ALL", 1):
            R._keep("https://b.example", R._learnt(R.BLANK, x(6), True, 6))
        a = R._known["https://a.example"]
        self.assertEqual((a.sets, a.full, a.at), ([R.SHUT], False, R.NEVER))
        self.assertEqual(R._learnt(a, [], True, 4).sets, [R.SHUT])
        self.assertEqual(R._learnt(a, [], True, 7).sets, [])

    def test_r72_what_a_fault_would_show(self):
        """The numbers for whoever looks for one: no name and no address among them, all at rest after the readings."""
        rest = R.state()
        self.assertEqual({k: v for k, v in rest.items() if k != "late" and not k.startswith("worker_")}, dict.fromkeys(("hosts", "bytes", "readings", "flights", "oldest", "waiting", "pages", "robots", "names"), 0))
        self.slow_file((404, {"Content-Length": "0"}, b""), wait=0.6)
        seen = []
        got = self.crowd(*[lambda: R.article({"link": self.base + "/a"})[0]["reading"]["status"]] * 3, lambda: time.sleep(0.3) or seen.append(R.state()))
        self.assertEqual(got[:3], ["NO_CUT_FOUND"] * 3)
        self.assertEqual([seen[0][k] for k in ("readings", "flights", "waiting", "robots", "pages")], [1, 1, 2, 1, 0])
        self.assertTrue(all(type(v) is int for v in seen[0].values()))
        R._flying[self.base] = R._Flight(R._Trip(), True)                            # one that does not come back is counted
        R._known.clear()
        with mock.patch.object(R, "ROBOTS_TOTAL", 0.2):
            self.reads("/a")
        self.assertEqual(R.state()["late"], rest["late"] + 1)
        R._flying.clear()

    def test_r72_readings_that_fall_one_after_another(self):
        """Each one falls after a while. Whoever waits does not wait for all of them in a row: after twice the time he asks himself."""
        def ask(*a):
            time.sleep(0.4)
            raise MemoryError

        def read():
            t = time.monotonic()
            with contextlib.suppress(MemoryError):
                R._rules(self.base)
            return time.monotonic() - t
        with mock.patch.object(R, "_ask_rules", ask), mock.patch.object(R, "ROBOTS_TOTAL", 0.5):
            got = self.crowd(*[read] * 25)                                           # in a row they would take ten seconds
        self.assertLess(max(got), 4)

    # ---------- what a page may cost ----------

    def heavy(self, body, **head):
        packed = gzip.compress(body, 1)
        self.srv.pages["/heavy"] = (200, {"Content-Encoding": "gzip", "Content-Length": str(len(packed))}, packed)
        return R.article({"link": self.base + "/heavy"})[0]["reading"]

    def test_r80_a_page_that_eats_memory(self):
        """90 KB on the wire took 2 GB here. Its reading is ended, the reader itself keeps its size, and the next page is read as ever."""
        self.file(b"", status=404)
        room = lambda: int(open("/proc/self/statm").read().split()[1]) * 4096
        for unit in (b"<b/>", b"<p a=1 b=2 c=3>x</p>"):
            before, top, stop = room(), [0], threading.Event()

            def look():
                while not stop.wait(0.01):
                    top[0] = max(top[0], room())
            x = threading.Thread(target=look, daemon=True)
            x.start()
            r = self.heavy(b"<html><body>" + unit * (19_000_000 // len(unit)) + b"</body></html>")
            stop.set()
            x.join()
            self.assertEqual((r["status"], r["reasons"], r["chars"]), ("FAILED", ["PAGE_TOO_HEAVY"], 0))
            self.assertLess(top[0] - before, 150 * 2 ** 20)
            self.assertIsNone(D.reading_problem(r, None))
            self.assertIsNone(R._worker.run)                                         # that process is gone
            self.assertEqual(self.reads("/a")[0], "OK")

    def test_r80_a_page_that_eats_time(self):
        """Its cost grows with the square of its size; TOTAL ends the transfer only."""
        self.file(b"", status=404)
        with mock.patch.object(R._worker, "seconds", 2):
            t = time.monotonic()
            self.assertEqual(self.heavy(b"<html><body>" + b"<p>a</p>" * 100_000 + b"</body></html>")["reasons"], ["PAGE_TOO_HEAVY"])
            self.assertLess(time.monotonic() - t, 8)
        self.assertEqual(self.reads("/a")[0], "OK")

    def test_r80_the_worker_falls(self):
        """Killed before, or in the middle: a failed page at most, never another page's answer."""
        self.file(b"", status=404)
        self.reads("/a")
        R._worker.run.kill()
        R._worker.run.wait()
        self.assertEqual(self.reads("/a")[0], "OK")                                  # found dead: a new one
        self.srv.pages["/big"] = page([LAST] + [f"Sentence number {n} of a longer page stands here." for n in range(9000)])
        body = self.srv.pages["/big"]
        run = R._worker.run
        threading.Timer(0.05, run.kill).start()
        with contextlib.suppress(R.Failed):
            R._worker.read("page", body if isinstance(body, bytes) else body[2])
        got = R.article({"link": self.base + "/a"})[0]
        self.assertIn(LAST, got["text"])
        self.assertNotIn("Sentence number", got["text"])

    def test_r80_no_secret_goes_to_it(self):
        self.reads("/a")
        R._worker.end()
        with mock.patch.dict(os.environ, {"WIKIMEDIA_TOKEN": CANARY, "X": CANARY}):
            self.file(b"", status=404)
            self.reads("/a")
            seen = Path(f"/proc/{R._worker.run.pid}/environ").read_bytes()
            self.assertNotIn(CANARY.encode(), seen + Path(f"/proc/{R._worker.run.pid}/cmdline").read_bytes())
        R._worker.end()

    def test_r80_a_text_of_too_many_letters(self):
        with mock.patch.object(R, "PAGE_TEXT", 1000):
            got = R.parsed("page", ("<html><body><article>" + "".join(f"<p>This is sentence {n} of the article.</p>" for n in range(200)) + "</article></body></html>").encode())
        self.assertEqual(got, {"failed": "PAGE_TOO_HEAVY"})

    def test_r80_every_letter_comes_back(self):
        text = "ქართული ტექსტი, é, 😀 and an end. "
        got = R._worker.read("page", f"<html><body><article><p>{text * 9}</p></article></body></html>".encode())
        self.assertIn(text.strip(), got["text"])
        self.assertEqual(R._worker.read("feed", b"<rss version='2.0'><channel><item><title>a \xe1\x83\x90</title><link>https://n.example/1</link></item></channel></rss>")["entries"][0]["title"], "a ა")

    def test_r80_each_kind_of_answer_has_its_size(self):
        """What is read for a search or for a link is small; a larger answer is refused, as it comes and also when it is unpacked."""
        self.file(b"", status=404)
        import evergreen
        doors = lambda how: R._Door().get(self.base + "/x") if how == "GET" else R._Door().post(self.base + "/x", {}, b"")
        ask = {R.ANSWER_BYTES: [lambda: R.news({"query": "stone", "days": 3}), lambda: R.wiki_search({"query": "stone"}), lambda: doors("POST").raise_for_status()],
               R.DOOR_BYTES: [lambda: doors("GET").raise_for_status()]}
        with mock.patch.object(evergreen, "GOOGLE", self.base + "/x?q={q}+when:{days}d"), mock.patch.object(R, "WIKI_API", self.base + "/x"):
            for most, all_ in ask.items():
                for packed in (False, True):
                    body = b" " * (most + 1)
                    body = gzip.compress(body) if packed else body
                    self.srv.pages["/x"] = (200, {"Content-Length": str(len(body)), **({"Content-Encoding": "gzip"} if packed else {})}, body)
                    for n, one in enumerate(all_):
                        with self.assertRaises((R.Failed, ValueError)) as e:
                            one()
                        if isinstance(e.exception, R.Failed):
                            self.assertEqual(e.exception.args, ("TOO_LARGE",), (most, packed, n))

    def test_r80_memory_that_ends_inside_a_library(self):
        import trafilatura
        page_ = b"<html><body><p>One sentence stands here.</p></body></html>"
        with mock.patch.object(trafilatura, "extract", side_effect=MemoryError):
            self.assertEqual(R.parsed("page", page_), {"failed": "PAGE_TOO_HEAVY"})
        for exc in (ValueError, RecursionError, KeyError, UnicodeError):
            with mock.patch.object(trafilatura, "extract", side_effect=exc):
                self.assertEqual(R.parsed("page", page_), {"failed": "PARSER_FAILED"})        # it fell over the page; whether it holds a text nobody knows
        for kind, inside in (("feed", "_feed"), ("door", "_signature"), ("wiki", "_wiki_page"), ("page", "signs")):
            with mock.patch.object(R, inside, side_effect=IndexError):
                self.assertEqual(R.parsed(kind, page_), {"failed": "PARSER_FAILED"}, kind)

    def test_r80_what_a_large_page_left_behind(self):
        self.reads("/a")
        run = R._worker.run
        R._worker.read("feed", b"<rss version='2.0'><channel></channel></rss>")
        self.assertIs(R._worker.run, run)                                            # the same process for small ones
        with contextlib.suppress(R.Failed):
            R._worker.read("page", b"<html><body>" + b" " * 1_000_001 + b"</body></html>")
        self.assertIsNone(R._worker.run)

    def test_r80_the_two_signs_of_a_link_page(self):
        """They are the site's words: in what the library gets they stay two values and are no HTML."""
        self.file(b"", status=404)
        body = b"<html><c-wiz><div jscontroller='x' data-n-a-sg='a\"><b>' data-n-a-ts='1'></div></c-wiz></html>"
        self.srv.pages["/x"] = (200, {"Content-Length": str(len(body))}, body)
        from googlenewsdecoder import _parse
        self.assertEqual(_parse.parse_signature(R._Door().get(self.base + "/x").text), ('a"><b>', "1"))

    def test_r81_articles_stand_in_the_same_line(self):
        for _ in range(R.READINGS):
            R._places.acquire()
        try:
            with mock.patch.object(R, "TOTAL", 0.05):
                got = R.article({"link": self.base + "/a"})[0]["reading"]
                self.assertEqual((got["reasons"], D.reading_problem(got, None)), (["NO_ROOM"], None))
        finally:
            for _ in range(R.READINGS):
                R._places.release()

    def test_r80_the_limits_behind_the_watch(self):
        """The system itself refuses the worker more than its room and 2 GiB of addresses; and an answer has its own size."""
        self.reads("/a")
        limits = Path(f"/proc/{R._worker.run.pid}/limits").read_text()
        self.assertRegex(limits, rf"Max address space\s+{R.PAGE_ROOM + 2 * 2 ** 30}\s+{R.PAGE_ROOM + 2 * 2 ** 30}")
        import page_worker
        with mock.patch.object(page_worker, "ANSWER", 40), self.assertRaises(R.Failed) as e:
            R._worker.read("page", self.srv.pages["/a"][2])
        self.assertEqual((e.exception.args, R._worker.run), (("PAGE_TOO_HEAVY",), None))

    def test_r80_half_a_letter_comes_back(self):
        """JSON may hold one half of a letter of two halves; it is odd, and no reason to lose the page."""
        text = json.dumps({"parse": {"revid": 7, "text": "<p>A sentence with half a letter \ud83d stands in this article today.</p>"}}).encode()
        self.assertIn("\ud83d", R._wiki_page(text, 7))
        got = R._worker.read("wiki", text, 7)["text"]
        self.assertIn("stands in this article", got)

    def test_r80_what_is_given_back_is_given_back(self):
        """Left to itself the C library kept the blocks of large pages for each thread: 1 GB after 200 pages."""
        room = lambda: int(open("/proc/self/statm").read().split()[1]) * 4096
        gate, source, before = threading.Semaphore(4), gzip.compress(b"x" * 19_000_000, 1), room()

        def one():
            with gate:
                R.unpack(source, "gzip")
        for _ in range(3):
            self.crowd(*[one] * 24)
        self.assertLess(room() - before, 60 * 2 ** 20)

    def test_r81_the_line_has_an_end(self):
        """A few readings at a time, some more in line, and whoever comes then is told at once."""
        now, top, lock = [0], [0], threading.Lock()

        def search(params):
            with lock:
                now[0] += 1
                top[0] = max(top[0], now[0])
            time.sleep(0.2)
            with lock:
                now[0] -= 1
            return []

        def ask():
            try:
                return len(R._noted(search)({}))
            except R.Failed as exc:
                return exc.args[0]
        with mock.patch.object(R, "_line", threading.BoundedSemaphore(R.READINGS + 6)):
            got = self.crowd(*[ask] * (R.READINGS + 16))
        self.assertEqual((got.count(0), got.count("NO_ROOM"), top[0]), (R.READINGS + 6, 10, R.READINGS))
        with mock.patch.object(R, "_places", threading.BoundedSemaphore(1)), mock.patch.object(R, "TOTAL", 0.05):
            self.assertEqual(sorted(map(str, self.crowd(ask, ask))), ["0", "NO_ROOM"])
            self.assertEqual(ask(), 0)                                               # and the places are given back

    # ---------- the sixth review (2026-12-30) ----------

    def test_r82_one_file_is_never_too_much(self):
        """Whatever it is made of, a file of the greatest length stays under the limit of one host, also when it names us and * at once."""
        us = R.robots.TOKEN.encode()
        for names in ([b"*"], [us], [b"*", us], [us, b"*"], [us, b"*"] * 40):
            head = b"".join(b"user-agent:%s\n" % n for n in names)
            for row in (b"allow:\n", b"allow:x\n", b"allow:\xff\n", b"allow:\xff\xff\n", b"allow:\xf0\x9f\x98\x80\n", b"disallow:/\n", b"allow:%s\n" % (b"x" * 40)):
                rows = row * ((R.ROBOTS_BYTES - len(head)) // len(row))
                got = R.robots.read(head + rows)
                host = R._learnt(R.BLANK, [(1, got)], True, 1)
                self.assertEqual((host.sets, host.full), ([got], True), (names[:2], row[:12]))           # kept as it is, not closed for want of room
                self.assertLess(R._heap(host.sets), R.ROBOTS_ROOM * 0.75, (names[:2], row[:12]))
        many = {"*": [(False, f"/{n}") for n in range(90)]}
        with mock.patch.object(R, "ROBOTS_ROOM", 9000):                               # an older whole file that comes late ends what is older than itself, also where newer pieces took the room
            late = R._learnt(R._Host(sets=[many], turns=(9,)), [(5, {"*": [(False, "/x")]})], True, 5)
        self.assertEqual((late.sets, late.turns, late.since, late.full), ([R.SHUT], (9,), 5, False))
        body = b"user-agent:*\ndisallow:/all\nuser-agent:%s\ndisallow:/us\n" % us                        # and what is left out was not for us
        self.assertEqual(R.robots.read(body), {R.robots.TOKEN: [(False, "/us")]})
        self.assertEqual([R.robots.allows(R.robots.read(body), "https://x.example" + p) for p in ("/all", "/us")], [True, False])

    def test_r82_a_name_as_long_as_a_book(self):
        """No name is longer than 254 signs; one of a megabyte would be kept with its host, and no ban could give up its place for it."""
        for n, want in ((240, True), (3_000_000, False)):
            link = f"https://{'d' * n}.example/x"
            self.assertEqual(R.robots.address(link) is not None, want)
        self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["LINK_REFUSED"])
        self.assertEqual(len(R._known), 0)
        self.assertEqual((len(R.robots.address("https://" + "d" * 250 + ".com/")), R.robots.address("https://" + "d" * 251 + ".com/")), (263, None))

    def test_r83_places_count_too(self):
        """A place is taken before a host's rules are known: many at once stay under the limit of all."""
        room = 200_000
        with mock.patch.object(R, "ROBOTS_ALL", room):
            for n in range(12):
                with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([{"*": [(False, f"/{n}-{i}") for i in range(100)]}])):
                    R._rules(f"https://h{n}.example")
            for n in range(300):
                with R._lock:
                    R._admit(f"https://new{n}.example")
                self.assertLessEqual(sum(x.size for x in R._known.values()), room, n)
            for n in range(300):
                with R._lock:
                    R._leave(f"https://new{n}.example")
            self.assertTrue(all(R._known[f"https://h{n}.example"].sets for n in range(12)))          # and the bans gave up their size, not their force
            self.assertIn([R.SHUT], [x.sets for x in R._known.values()])

    def test_r83_no_ban_is_made_up(self):
        """Rules that forbid nothing give way like others, but the host is not closed for it (D127): it is unread again."""
        for allows, closed in (([(True, "/a")] * 500 + [(False, "")], False), ([(True, "/a")] * 500 + [(False, "/b")], True)):
            R._known.clear()
            with mock.patch.object(R, "ROBOTS_ALL", 30_000):
                for host in ("https://one.example", "https://two.example"):
                    with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([{"*": list(allows)}])):
                        R._rules(host)
                with mock.patch.object(R, "_ask_rules", lambda origin, trip: self.told([], False)):
                    self.assertEqual(R._rules("https://one.example"), ([R.SHUT] if closed else [], False))

    def test_r84_against_a_plain_model(self):
        """Thousands of readings in any order, whole, in pieces, failed, late, with little room for one host, for all and for their
        number. The model knows only what was read: a ban holds until a whole file, or word that there is none, that was asked for later."""
        import random
        paths = [f"/{c}{k}" for c in "abc" for k in range(8)]
        seen = dict.fromkeys(("shut", "forgotten", "no place", "older whole file", "opened"), 0)
        for seed in range(30):
            rnd = random.Random(seed)
            R._known.clear()
            hosts = [f"https://h{n}{'x' * rnd.choice((0, 0, 150))}.example" for n in range(9)]
            model = {h: (0, []) for h in hosts}                                      # when the last whole file was asked for; [(turn, its bans)]
            under_way = []
            with mock.patch.multiple(R, ROBOTS_HOSTS=6, ROBOTS_ROOM=2600, ROBOTS_ALL=9000):
                for step in range(400):
                    if under_way and rnd.random() < 0.55:
                        h, turn = under_way.pop(rnd.randrange(len(under_way)))
                        kind = rnd.choice(("whole", "whole", "none", "piece", "piece", "piece", "nothing", "allows"))
                        bans = rnd.sample(paths, rnd.randint(1, 12)) if kind in ("whole", "piece") else []
                        sets = [] if kind in ("none", "nothing") else [{"*": [(True, "/zz")] * (kind == "allows") * 6 + [(False, p) for p in bans]}]
                        full = kind in ("whole", "none", "allows")
                        since, pieces = model[h]
                        if turn >= since:
                            pieces = [x for x in pieces if not full or x[0] > turn] + ([(turn, frozenset(bans))] if bans else [])
                            model[h] = (turn if full else since, pieces)
                        else:
                            seen["older whole file"] += full
                        with R._lock:                                                # what _rules does with an answer
                            was = R._known[h]
                            now = R._learnt(was, [(turn, x) for x in sets], full, turn)
                            if now is not was:
                                seen["opened"] += was.sets == [R.SHUT] and now.sets != was.sets
                                R._keep(h, now)
                            R._leave(h)
                    else:
                        h = rnd.choice(hosts)
                        before = set(R._known)
                        with R._lock:
                            try:
                                R._admit(h)
                                under_way.append((h, next(R._turns)))
                            except R._NoRoom:
                                seen["no place"] += 1
                        seen["forgotten"] += bool(before - set(R._known))
                    self.assertLessEqual(len(R._known), 6)
                    self.assertLessEqual(sum(x.size for x in R._known.values()), 9000)
                    for h, (_, pieces) in model.items():
                        x = R._known.get(h, R.BLANK)
                        banned = {p for _, one in pieces for p in one}
                        shut = {p for p in paths if not all(R.robots.allows(s, h + p) for s in x.sets)}
                        self.assertLessEqual(R._heap(x.sets), 2600)
                        self.assertEqual(len(x.sets), len(x.turns))
                        self.assertEqual(R._sized(h, x).size if h in R._known else 0, x.size)      # the number kept is the number there is
                        self.assertEqual(shut, set(paths) if R.SHUT in x.sets else banned, (seed, step, h))
                        self.assertTrue(banned or R.SHUT not in x.sets, (seed, step))              # closed only where a ban was read
                        self.assertFalse(R.SHUT in x.sets and x.full)
                        seen["shut"] += R.SHUT in x.sets
                while under_way:
                    with R._lock:
                        R._leave(under_way.pop()[0])
            self.assertFalse(R._held)
        self.assertTrue(all(n > 20 for n in seen.values()), seen)

    @contextlib.contextmanager
    def false_worker(self, does: str, seconds: float = 1.5):
        """A program in the worker's place that breaks its word as `does` says; `say` writes an answer."""
        import page_worker as W
        with tempfile.TemporaryDirectory() as d:
            code = f"""import json, os, struct, sys, time
HEAD, BACK = struct.Struct({W.HEAD.format!r}), struct.Struct({W.BACK.format!r})
def ask():
    size, asked, kind, _ = HEAD.unpack(sys.stdin.buffer.read(HEAD.size))
    return asked, sys.stdin.buffer.read(size).decode()
def say(asked, answer, size=None):
    os.write(1, BACK.pack(len(answer) if size is None else size, asked) + answer)
good = lambda text: json.dumps({{"text": text, "signs": [], "end": True}}).encode()
{does}
"""
            Path(d, "w.py").write_text(code)
            Path(d, "w").write_text(f"#!/bin/sh\nexec {sys.executable} -I {d}/w.py\n")
            Path(d, "w").chmod(0o755)
            worker = W.Worker(2 ** 30, seconds, 5)
            with mock.patch.object(W.sys, "executable", f"{d}/w"):
                try:
                    yield worker
                finally:
                    worker.end()

    def test_r85_every_way_a_worker_can_fail(self):
        """Nothing hangs, nothing but a fixed code comes out, and the answer to the next question is its own."""
        import page_worker
        self.assertGreater(page_worker.ANSWER, R.PAGE_TEXT * 5)                      # four bytes a letter, and room for the signs
        first = "asked, text = ask()\nif text == 'bad':\n    {}\nelse:\n    say(asked, good(text))\n    time.sleep(9)"
        for name, does, kind, quick in (
                ("gone at once", "sys.exit(3)", "gone", True),
                ("gone without a word", "sys.exit(0)", "gone", True),
                ("killed from outside", "os.kill(os.getpid(), 9)", "gone", True),
                ("half an answer", "say(asked, good(text)[:9], 60)", "gone", True),
                ("half of the length", "os.write(1, b'123')", "gone", True),
                ("half an answer, then silence", "say(asked, good(text)[:9], 60); time.sleep(9)", "time", False),
                ("silence", "time.sleep(9)", "time", False),
                ("its output closed, itself alive", "os.close(1); time.sleep(9)", "gone", True),
                ("no JSON", "say(asked, b'{\"text\": '); time.sleep(9)", "form", True),
                ("no letters", "say(asked, b'\\xff\\xfe\\x00'); time.sleep(9)", "form", True),
                ("a depth without end", "say(asked, b'[' * 200000); time.sleep(9)", "form", True),
                ("a list", "say(asked, b'[1]'); time.sleep(9)", "form", True),
                ("null", "say(asked, b'null'); time.sleep(9)", "form", True),
                ("nothing", "say(asked, b''); time.sleep(9)", "form", True),
                ("a field missing", "say(asked, b'{\"text\": \"x\", \"end\": true}'); time.sleep(9)", "form", True),
                ("a number for a text", "say(asked, b'{\"text\": 5, \"signs\": [], \"end\": true}'); time.sleep(9)", "form", True),
                ("a failure without a code", "say(asked, b'{\"failed\": [1]}'); time.sleep(9)", "form", True),
                ("another question's answer", "say(asked - 1, good('OLD')); time.sleep(9)", "number", True),
                ("more than an answer", "say(asked, good(text) + b'zz', len(good(text))); time.sleep(9)", "number", True),
                ("a length without end", "say(asked, b'', 2 ** 63); time.sleep(9)", "size", True),
                ("one over the limit", f"say(asked, b'', {page_worker.ANSWER + 1}); time.sleep(9)", "size", True)):
            with self.subTest(name), self.false_worker(first.format(does)) as worker:
                began = time.monotonic()
                with self.assertRaises(R.Failed) as told:
                    worker.read("page", b"bad")
                self.assertEqual(told.exception.args, ("PAGE_TOO_HEAVY" if kind in ("time", "size") else "WORKER_FAILED",))       # and never NO_TEXT: that would speak of the page
                self.assertEqual(dict(worker.faults), {kind: 1})
                self.assertLess(time.monotonic() - began, 1.4 if quick else 4)
                self.assertIsNone(worker.run)                                        # it is ended, and nothing of it is left
                self.assertEqual(worker.read("page", b"mine")["text"], "mine")

    def test_r85_it_does_not_listen(self):
        """More than a pipe holds, and nobody reads it: an end in time; its input closed: at once."""
        import page_worker as W
        for does, code, kind, most in (("time.sleep(9)", "PAGE_TOO_HEAVY", "time", 4), ("os.close(0); time.sleep(9)", "WORKER_FAILED", "gone", 1.4)):
            with self.false_worker(does) as worker:
                began = time.monotonic()
                with self.assertRaises(R.Failed) as told:
                    worker.read("page", b"x" * 3_000_000)
                self.assertEqual(told.exception.args, (code,))
                self.assertEqual(dict(worker.faults), {kind: 1})
                self.assertLess(time.monotonic() - began, most)

        worker = W.Worker(2 ** 30, 2, 5)                                             # and one that cannot be started at all
        with mock.patch.object(W.sys, "executable", "/nonexistent/python"), self.assertRaises(R.Failed) as told:
            worker.read("page", b"x")
        self.assertEqual((told.exception.args, dict(worker.faults), worker.run), (("WORKER_FAILED",), {"gone": 1}, None))

    def test_r85_an_answer_nobody_asked_for(self):
        """It says one thing more after its answer. The next question gets a failure or its own answer, never the old one."""
        does = "while True:\n    asked, text = ask()\n    say(asked, good(text))\n    time.sleep(0.05)\n    say(asked, good('OLD ' + text))"
        with self.false_worker(does) as worker:
            got = []
            for n in range(12):
                try:
                    got.append(worker.read("page", b"%d" % n)["text"])
                except R.Failed as exc:
                    got.append(exc.args[0])
                time.sleep(0.1)
            self.assertTrue(all(x in (str(n), "WORKER_FAILED") for n, x in enumerate(got)), got)
            self.assertIn("WORKER_FAILED", got)

    def test_r85_through_an_article(self):
        """The record of a reading whose worker fell is a proper one, and the reading after it is not harmed."""
        import dossier
        self.file(b"", status=404)
        real = R._worker
        for does in ("sys.exit(0)", "asked, text = ask(); say(asked, b'[1]')", "asked, text = ask(); say(asked - 1, good('OLD'))"):
            with self.false_worker(does) as worker, mock.patch.object(R, "_worker", worker):
                got = R.article({"link": self.base + "/a"})
            self.assertEqual((len(got), got[0]["reading"]["status"], got[0]["reading"]["reasons"]), (1, "FAILED", ["WORKER_FAILED"]))
            self.assertIsNone(dossier.reading_problem(got[0]["reading"], None))
        self.assertIs(R._worker, real)
        self.assertEqual(self.reads("/a")[0], "OK")

    def test_r85_faults_do_not_pile_up(self):
        """Many fall one after another: no process, no thread and no open file more than before."""
        mine = lambda: (len(os.listdir("/proc/self/fd")), threading.active_count(), sum(len(Path(f"/proc/self/task/{t}/children").read_text().split()) for t in os.listdir("/proc/self/task")))
        with self.false_worker("ask(); sys.exit(1)") as worker:
            before = mine()
            for _ in range(60):
                with self.assertRaises(R.Failed):
                    worker.read("page", b"x")
            now = mine()                                                             # fewer is no fault: an earlier test's server may have been ending
            self.assertTrue(all(x <= y for x, y in zip(now, before)), (now, before))

    def test_r85_side_by_side_while_it_falls(self):
        """Sixteen ask at once while the worker is killed again and again: each gets his own text or a failure, nobody another's."""
        import page_worker as W
        worker, stop, got = W.Worker(2 ** 30, 20, 60), threading.Event(), {}

        def one(n):
            for k in range(3):
                try:
                    text = worker.read("page", page([f"The guard number {n * 100 + k} spoke to his coach after the game."]))["text"]
                    got[n, k] = f"number {n * 100 + k} spoke" in text and text.count("guard number") == 1
                except R.Failed as exc:
                    got[n, k] = exc.args[0]

        def killer():
            while not stop.wait(0.9):
                run = worker.run
                if run:
                    run.kill()
        threads = [threading.Thread(target=one, args=(n,)) for n in range(16)]
        threading.Thread(target=killer, daemon=True).start()
        for x in threads:
            x.start()
        for x in threads:
            x.join(120)
        stop.set()
        worker.end()
        self.assertEqual(len(got), 48)
        self.assertLessEqual(set(got.values()), {True, "WORKER_FAILED"})
        self.assertIn(True, got.values())

    def test_r85_the_line_for_it(self):
        """Who does not come to his turn in time is told so, and the one before him is not disturbed."""
        with self.false_worker("while True:\n    asked, text = ask()\n    time.sleep(1.2)\n    say(asked, good(text))", 5) as worker:
            worker.line, got = 0.3, []
            first = threading.Thread(target=lambda: got.append(worker.read("page", b"first")["text"]))
            first.start()
            time.sleep(0.2)
            with self.assertRaises(R.Failed) as told:
                worker.read("page", b"second")
            self.assertEqual(told.exception.args, ("NO_ROOM",))
            first.join(10)
            self.assertEqual(got, ["first"])
            worker.line = 5
            self.assertEqual(worker.read("page", b"third")["text"], "third")

    # ---------- the seventh review (2026-12-30) ----------

    def test_r86_a_head_has_an_end(self):
        """The head of one answer, all lines together: the library alone takes a hundred lines of 64 KB, some 50 MiB when read."""
        self.file(b"", status=404)
        for name, head, want in (("large", {f"X-{n}": "a" * 60_000 for n in range(4)}, "OK"), ("too large", {f"X-{n}": "a" * 60_000 for n in range(5)}, "NO_ANSWER"),
                                 ("a cookie for everybody", {f"X-{n}": "a" * 700 for n in range(80)}, "OK")):
            body = page([LAST, LAST])
            self.srv.pages["/h"] = (200, {**head, "Content-Length": str(len(body))}, body)
            got = R.article({"link": self.base + "/h"})[0]["reading"]
            self.assertEqual((got["reasons"] or ["OK"])[0], want, name)

        def before(h):                                                               # answers before the answer, without an end
            with contextlib.suppress(OSError):
                for _ in range(400):
                    h.wfile.write(b"HTTP/1.1 100 Continue\r\nX: " + b"a" * 30_000 + b"\r\n\r\n")
            return 200, {}, page([LAST])
        self.srv.pages["/c"] = before
        began = time.monotonic()
        self.assertEqual(R.article({"link": self.base + "/c"})[0]["reading"]["reasons"], ["NO_ANSWER"])
        self.assertLess(time.monotonic() - began, 5)

    def test_r87_our_own_want_is_not_the_host_s(self):
        """No memory, no open file: neither "no answer" nor "rules not read" may be said of the host, and no page behind a ban is asked for."""
        self.file(rules("Disallow: /b"))
        self.srv.pages["/b"] = page([LAST])
        for trouble in (MemoryError(), OSError(errno.EMFILE, "x"), OSError(errno.ENOMEM, "x"), OSError(errno.ENFILE, "x"), OSError(errno.ENOBUFS, "x"), RuntimeError("can't start new thread")):
            for wrapped in (False, True):
                def fall(*a, **kw):
                    if wrapped:
                        raise urllib3.exceptions.ProtocolError("x") from trouble
                    raise trouble
                R._known.clear()
                self.srv.seen.clear()
                with mock.patch.object(R, "_pool", fall):
                    got = R.article({"link": self.base + "/b"})[0]["reading"]
                self.assertEqual((got["reasons"], got["marks"], self.srv.seen), (["ROBOTS_NO_ROOM"], [], []), (trouble, wrapped))
                self.assertEqual(self.reads("/b")[0], "ROBOTS")                      # asked anew at once, without the wait for a file that could not be read
                with mock.patch.object(R, "_pool", fall):                             # and with the rules known, the page's own turn
                    self.assertEqual(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], ["NO_ROOM"])
        self.assertFalse(R._ours(ConnectionResetError(errno.ECONNRESET, "x")) or R._ours(RuntimeError("other")) or R._ours(None))

    def test_r87_a_want_opens_no_closed_page(self):
        """Memory is short only while the rules are read, and is there again for the page: the page behind the ban is not asked for."""
        self.file(rules("Disallow: /b"))
        self.srv.pages["/b"] = page([LAST])
        real = R._request

        def request(url, *a):
            if a[-2]:                                                                # it is the rules that are asked for
                raise MemoryError
            return real(url, *a)
        with mock.patch.object(R, "_request", request):
            self.assertEqual(self.reads("/b"), ("ROBOTS_NO_ROOM", False, []))
        pool, fallen = R._pool, []

        def once(*a, **kw):                                                          # the same, met inside the request
            if len(fallen) < R.TRIES:
                fallen.append(1)
                raise MemoryError
            return pool(*a, **kw)
        R._known.clear()
        with mock.patch.object(R, "_pool", once):
            self.assertNotIn("/b", self.reads("/b")[2])

    def test_r87_a_ban_that_was_read_before_the_want(self):
        """The first try brings a piece with a ban, the second finds no memory: the ban holds."""
        self.tries(rules("Disallow: /b") + b"\n")
        real, count = R.robots.read, []

        def read(*a, **kw):
            count.append(1)
            if len(count) == 2:
                raise MemoryError
            return real(*a, **kw)
        with mock.patch.object(R.robots, "read", read):
            self.assertEqual(self.reads("/b")[0], "ROBOTS_NO_ROOM")
        self.assertEqual(len(count), 2)
        self.assertEqual([len(x.sets) for x in R._known.values()], [1])
        self.file(b"", status=503)
        self.assertEqual(self.reads("/b")[0], "ROBOTS")

    def test_r87_wherever_the_memory_ends(self):
        """At any place of a reading or a search the record says NO_ROOM, and the next one is whole."""
        self.file(b"", status=404)
        for where, name in ((R, "unpack"), (R, "_reading"), (R._worker, "read")):
            real, told = getattr(where, name), []

            def once(*a, **kw):
                told.append(1)
                if len(told) == 1:
                    raise MemoryError
                return real(*a, **kw)
            with mock.patch.object(where, name, once):
                self.assertIn(R.article({"link": self.base + "/a"})[0]["reading"]["reasons"], (["NO_ROOM"], ["ROBOTS_NO_ROOM"]), name)
            self.assertEqual(self.reads("/a")[0], "OK", name)

        def search(params):
            raise MemoryError
        with self.assertRaises(R.Failed) as told:
            R._noted(search)({})
        self.assertEqual((told.exception.args, told.exception.marks), (("NO_ROOM",), []))

    def test_r88_what_the_next_stage_hears(self):
        """The research sees why: a page without a text, a page the library fell over and a worker that fell are three things. Each is
        FAILED, none leaves a text, and the link may be asked for again."""
        import investigate
        self.file(b"", status=404)
        link = self.base + "/a"
        inv = investigate.Investigation({"article_read": R.article, "news_search": lambda p: [{"title": "x", "link": link}]})
        inv.start_round()
        ask = {"type": "article_read", "params": {"link": link}, "question": "What was said?"}
        inv.links[link] = {"title": "x", "link": link}
        whys = []
        for does in ("asked, text = ask(); say(asked, b'{\"failed\": \"NO_TEXT\"}')", "asked, text = ask(); say(asked, b'{\"failed\": \"PARSER_FAILED\"}')", "sys.exit(0)"):
            with self.false_worker(does) as worker, mock.patch.object(R, "_worker", worker):
                whys.append([(x["result"], x["why"]) for x in inv.run([ask])])
            self.assertEqual((inv.readings[link]["status"], inv.texts), ("FAILED", {}))
        self.assertEqual(whys, [[("failed", x)] for x in ("NO_TEXT", "PARSER_FAILED", "WORKER_FAILED")])
        self.assertEqual([x["result"] for x in inv.run([ask])], ["ran"])
        self.assertIn(LAST, inv.texts[link])

    def test_r88_searches_and_the_link_page_say_it_too(self):
        self.file(b"", status=404)
        with self.false_worker("sys.exit(0)") as worker, mock.patch.object(R, "_worker", worker):
            with mock.patch.object(R, "fetch", lambda *a, **kw: (b"<rss/>", True)), self.assertRaises(R.Failed) as told:
                R.handlers()["news_search"]({"query": "x", "days": 2})
            self.assertEqual(told.exception.args, ("WORKER_FAILED",))
            with mock.patch.object(R, "_send", lambda *a, **kw: R._answer(None, 200, {}, b"<html></html>", True)), self.assertRaises(R.Failed) as told:
                R._address("https://news.google.com/rss/articles/CBMiAAA?oc=5")
            self.assertEqual(told.exception.args, ("WORKER_FAILED",))
            self.assertEqual(R.state()["worker_gone"], worker.faults["gone"])

    # ---------- the eighth review (2026-12-30) ----------

    def test_r89_the_library_is_the_one_that_was_tested(self):
        """The reader stands on urllib3's connections, pools and answers; no version but the tested one may come in, a newer one least of all."""
        import importlib.metadata
        import re
        rows = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text().splitlines()
        self.assertEqual([x for x in rows if re.match(r"urllib3\b", x)], [f"urllib3=={importlib.metadata.version('urllib3')}"])
        self.assertEqual(urllib3.__version__, importlib.metadata.version("urllib3"))

    def test_r89_a_chunk_line_has_an_end(self):
        """The line before a chunk and the lines after the last one count in no limit of ours. Python's own http.client ends them (64 KB
        a line), since the reader takes its bytes with read1(); urllib3's own way, read_chunked(), had no such limit before 2.8.0."""
        self.file(b"", status=404)
        for name, start in (("a chunk's length", b""), ("what stands beside it", b"5;a="), ("after the last one", b"5\r\nhello\r\n0\r\nX: ")):
            sent = []

            def endless(h):
                h.send_response(200)
                h.send_header("Content-Type", "text/html")
                h.send_header("Transfer-Encoding", "chunked")
                h.end_headers()
                with contextlib.suppress(OSError):
                    h.wfile.write(start)
                    for _ in range(600):
                        h.wfile.write(b"5" * 100_000)
                        sent.append(1)
                raise ConnectionAbortedError
            self.srv.pages["/c"] = endless
            began = time.monotonic()
            got = R.article({"link": self.base + "/c"})
            self.assertEqual((got[0]["reading"]["status"], got[0].get("text")), ("FAILED", None), name)
            self.assertLess(len(sent), 600, name)                                    # the reader left: nobody took the sixty megabytes
            self.assertLess(time.monotonic() - began, 10, name)

    def test_r49_how_long_each_wait_is(self):
        got = []

        class Pool:
            def request(self_, method, url, timeout=None, **kw):
                got.append((url.rpartition("/")[2], timeout.connect_timeout, timeout.read_timeout))
                raise OSError
        with mock.patch.object(R, "SILENCE", 300), mock.patch.object(R, "_pool", Pool):
            self.assertEqual(self.reads("/a")[:2], ("NO_ANSWER", True))              # the record of a failure says it too
        self.assertEqual(set(got), {("robots.txt", 30, 30), ("a", 30, 300)})

    def test_r50_other_letters_than_utf8(self):
        self.put("/caf%E9", page([LAST]))
        self.file(b"User-agent: *\nDisallow: /caf\xe9\n")                            # the octet itself is compared, RFC 9309, 2.2.2
        self.ask("/caf%E9", "ROBOTS", ["/robots.txt"])
        for name in ("utf-16", "utf-16-be"):
            self.file((b"\xfe\xff" if name.endswith("be") else b"") + "User-agent: *\nDisallow: /b\n".encode(name))
            self.ask("/b", "ROBOTS", ["/robots.txt"])
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/a"])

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
            self.ask("/a", "NOT_READ", ["/robots.txt", "localhost/robots.txt", "/a"])

    def test_r41_a_file_that_moved_opens_no_page(self):
        """His final check of 2026-12-23 found it: a host's robots.txt that sent to a page forbidden on another host had
        that page asked for. The first case is that one. Since 2026-12-28 the file is followed (RFC 9309, 2.3.1.2), but never past
        the rules of the host it lies on."""
        self.put("/secret", page([LAST]))
        self.file(rules("Disallow: /secret"), "localhost")
        self.moved(self.other + "/secret")
        self.ask("/a", "NOT_READ", ["/robots.txt", "localhost/robots.txt", "/a"])
        self.put("/rules/here", rules("Disallow: /b"))
        self.file(rules("Disallow: /"), "localhost")
        for to in ("/rules/here", "/secret", "/a", "/", "/robots.txt?x=1", "/robots.txt/", "/robots.txt/../secret", "//robots.txt", "/ROBOTS.TXT", "/robots.txt%2F", "/x/robots.txt", "/robots.txt%00"):
            for status in R.HOPS if to == "/secret" else (301,):
                self.moved(self.other + to, status=status)
                self.ask("/a", "NOT_READ", ["/robots.txt", "localhost/robots.txt", "/a"])
        for to in ("file:///etc/passwd", "ftp://localhost/robots.txt", "http://[broken", "data:text/plain,User-agent:*"):
            self.moved(to)
            self.ask("/a", "NOT_READ", ["/robots.txt", "/a"])
        third, = self.world("third.example")                                         # the second step is looked at as the first
        self.file(rules("Disallow: /secret"), "third.example")
        self.moved(self.other + "/robots.txt")
        self.moved(third + "/secret", "localhost")
        self.ask("/a", "NOT_READ", ["/robots.txt", "localhost/robots.txt", "third.example/robots.txt", "/a"])

    def test_r41_nor_on_the_way_of_a_page_a_search_or_a_link(self):
        self.put("/secret", page([LAST]))
        self.file(rules("Disallow: /secret"))
        self.moved(self.base + "/secret", "localhost")
        self.hop("/go", self.other + "/a")
        self.ask("/go", "NOT_READ", ["/robots.txt", "/go", "localhost/robots.txt", "localhost/a"])
        for ask in (lambda: R.fetch(self.other + "/a"), lambda: R._Door().get(self.other + "/a"), lambda: R._Door().post(self.other + "/a", {}, b"")):
            R._known.clear()
            self.srv.every.clear()
            ask()
            self.assertEqual([h + p for _, h, p in self.srv.every], ["localhost/robots.txt", "127.0.0.1/robots.txt", "localhost/a"])       # the page it sent to is never asked for

    def world(self, *names):
        """Hosts of this server under names of their own, each another authority."""
        real = socket.getaddrinfo
        p = mock.patch.object(socket, "getaddrinfo", lambda host, port, *a, **kw: real("127.0.0.1" if host in names else host, port, *a, **kw))
        p.start()
        self.addCleanup(p.stop)
        return [f"http://{n}:{self.srv.server_port}" for n in names]

    def lies(self, host, path, body, **headers):
        self.srv.pages[host, path] = (200, {"Content-Length": str(len(body)), **headers}, body)

    def test_r54_the_moved_file_is_followed(self):
        """RFC 9309, 2.3.1.2: to any address, also of another host, and it speaks for the host that was asked first."""
        self.lies("localhost", "/rules/here.txt", rules("Disallow: /b"))
        for theirs in (rules("Disallow: /a"), rules("Disallow: /rules\nAllow: /rules/here"), b""):
            self.file(theirs, "localhost")
            for status in R.HOPS:
                self.moved(self.other + "/rules/here.txt", status=status)
                self.ask("/b", "ROBOTS", ["/robots.txt", "localhost/robots.txt", "localhost/rules/here.txt"])
                self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "localhost/robots.txt", "localhost/rules/here.txt", "/a"])      # their ban on /a is theirs
        self.file(rules("Disallow: /a"), "localhost")
        self.ask(self.other + "/b", "NO_CUT_FOUND", ["localhost/robots.txt", "localhost/b"])                                   # and ours is ours
        self.ask(self.other + "/a", "ROBOTS", ["localhost/robots.txt"])
        self.lies("127.0.0.1", "/en/robots.txt", rules("Disallow: /b"))
        for to in ("/en/robots.txt", "en/robots.txt", "/x/../en/robots%2Etxt#y", "http://u:p@127.0.0.1:%d/en/robots.txt" % self.srv.server_port):      # on the same host
            self.moved(to)
            self.ask("/b", "ROBOTS", ["/robots.txt", "/en/robots.txt"])
            self.ask("/a", "NO_CUT_FOUND", ["/robots.txt", "/en/robots.txt", "/a"])
        self.assertNotIn("Authorization", json.dumps([h for _, h in self.srv.seen]))

    def test_r54_no_key_goes_along(self):
        self.moved(self.other + "/rules/here.txt")
        self.srv.pages["localhost", "/rules/here.txt"] = lambda me: got.append(dict(me.headers)) or (200, {"Content-Length": "0"}, b"")
        got = []
        self.srv.pages["127.0.0.1", "/robots.txt"][1]["Set-Cookie"] = "k=" + CANARY
        R.fetch(self.base + "/a", {"Authorization": CANARY, "Cookie": CANARY})
        self.assertEqual(len(got), 1)
        self.assertNotIn(CANARY, json.dumps(got))

    def test_r55_five_steps_and_no_more(self):
        self.lies("127.0.0.1", "/r5", rules("Disallow: /b"))
        self.moved("/r1")
        for n in range(1, 5):
            self.hop(f"/r{n}", f"/r{n + 1}")
        way = ["/robots.txt", "/r1", "/r2", "/r3", "/r4", "/r5"]
        self.ask("/b", "ROBOTS", way)
        self.hop("/r5x", "/r6")
        self.hop("/r4", "/r5x")
        self.lies("127.0.0.1", "/r6", rules("Disallow: /b"))
        self.ask("/b", "NOT_READ", way[:5] + ["/r5x", "/b"])                          # the sixth is not taken
        names = [f"h{n}.example" for n in range(1, 6)]
        hosts = self.world(*names)
        self.moved(hosts[0] + "/f")
        for n, name in enumerate(names):
            self.file(rules("Disallow: /b"), name)
            if n < 4:
                self.srv.pages[name, "/f"] = (302, {"Location": hosts[n + 1] + "/f", "Content-Length": "0"}, b"")
        self.lies(names[4], "/f", rules("Disallow: /c"))
        self.ask("/c/d", "ROBOTS", ["/robots.txt"] + [n + p for n in names for p in ("/robots.txt", "/f")])                    # five other hosts, each one's rules first
        self.ask("/b", "NO_CUT_FOUND", ["/robots.txt"] + [n + p for n in names for p in ("/robots.txt", "/f")] + ["/b"])

    def test_r56_circles_end(self):
        one, two, three = self.world("one.example", "two.example", "three.example")
        link = one + "/a"
        self.moved(two + "/robots.txt", "one.example")                               # each sends to the other
        self.moved(one + "/robots.txt", "two.example")
        self.ask(link, "NOT_READ", ["one.example/robots.txt", "two.example/robots.txt", "one.example/a"])
        for to in ("/robots.txt", "/x/../robots.txt", "/robots%2Etxt", "/robots.txt#x"):        # to itself, however it is spelled
            self.moved(to, "one.example")
            self.ask(link, "NOT_READ", ["one.example/robots.txt", "one.example/a"])
        self.moved(one + "/x", "one.example")                                        # on one host
        self.srv.pages["one.example", "/x"] = (302, {"Location": "/x", "Content-Length": "0"}, b"")
        self.ask(link, "NOT_READ", ["one.example/robots.txt", "one.example/x", "one.example/a"])
        self.moved(two + "/f", "one.example")                                        # each one's rules lie behind the other's: neither file is asked for
        self.moved(one + "/f", "two.example")
        self.ask(link, "NOT_READ", ["one.example/robots.txt", "two.example/robots.txt", "one.example/a"])
        self.moved(three + "/f", "two.example")                                      # and round three
        self.moved(one + "/f", "three.example")
        self.ask(link, "NOT_READ", ["one.example/robots.txt", "two.example/robots.txt", "three.example/robots.txt", "one.example/a"])
        self.assertEqual(list(R._known), [one])                                      # what the circle left open says nothing of the others
        self.file(rules("Disallow: /a"), "two.example")
        self.assertEqual(R.article({"link": two + "/a"})[0]["reading"]["reasons"], ["ROBOTS"])

    def test_r56_a_chain_that_never_ends(self):
        """Every host's file lies on the next host: each needs the rules of one more."""
        names = [f"n{i}.example" for i in range(60)]
        hosts = self.world(*names)
        for n, host in zip(names, hosts[1:]):
            self.moved(host + "/f", n)
        R._known.clear()
        self.srv.every.clear()
        got = R.article({"link": hosts[0] + "/a"})[0]["reading"]
        self.assertEqual((got["status"], "ROBOTS_NOT_READ" in got["marks"]), ("NO_CUT_FOUND", True))
        self.assertEqual([p for _, _, p in self.srv.every], ["/robots.txt"] * R.ROBOTS_ASKS + ["/a"])
        for n, host, after in zip(names, hosts, hosts[1:]):                          # with steps of its own on every host: all are counted
            self.moved("/s1", n)
            for path, to in (("/s1", "/s2"), ("/s2", "/s3"), ("/s3", after + "/f")):
                self.srv.pages[n, path] = (302, {"Location": to, "Content-Length": "0"}, b"")
        R._known.clear()
        self.srv.every.clear()
        R.article({"link": hosts[0] + "/a"})
        self.assertEqual(len(self.srv.every), R.ROBOTS_ASKS + 1)

    def test_r56_there_and_back_is_no_circle(self):
        """The file goes by another host and comes home: that host's rules are known by then."""
        one, two = self.world("one.example", "two.example")
        self.moved(two + "/f", "one.example")
        self.file(rules("Disallow: /b"), "two.example")
        self.srv.pages["two.example", "/f"] = (302, {"Location": one + "/g", "Content-Length": "0"}, b"")
        self.lies("one.example", "/g", rules("Disallow: /a"))
        way = ["one.example/robots.txt", "two.example/robots.txt", "two.example/f", "one.example/g"]
        self.ask(one + "/a", "ROBOTS", way)
        self.ask(one + "/b", "NO_CUT_FOUND", way + ["one.example/b"])

    def test_r57_only_public_addresses(self):
        for ip in ("127.0.0.9", "10.0.0.8", "169.254.169.254", "192.168.1.1", "168.63.129.16", "[::ffff:127.0.0.9]", "[fe80::1]", "0x7f000009", "2130706441"):
            for path in ("/robots.txt", "/latest/meta-data"):
                self.moved(f"http://{ip}{path}")
                with mock.patch.object(urllib3.util.connection, "create_connection", side_effect=urllib3.util.connection.create_connection) as calls:
                    self.ask("/a", "NOT_READ", ["/robots.txt"] * 2 + ["/a"])
                    self.assertEqual({c.args[0][0] for c in calls.call_args_list}, {"127.0.0.1"}, ip)

    def test_r57_a_name_that_turns_inward(self):
        """Public when the other host's rules are read, inside a moment later: that call has a look of its own."""
        inner, real = [], socket.getaddrinfo

        def look(host, port, *a, **kw):
            if host == "turn.example":
                inner.append(1)
                return real("127.0.0.1" if len(inner) % 2 else "10.0.0.8", port, *a, **kw)
            return real(host, port, *a, **kw)
        self.moved(f"http://turn.example:{self.srv.server_port}/f")
        with mock.patch.object(socket, "getaddrinfo", look), mock.patch.object(R, "TRIES", 1), \
                mock.patch.object(urllib3.util.connection, "create_connection", side_effect=urllib3.util.connection.create_connection) as calls:
            self.ask("/a", "NOT_READ", ["/robots.txt", "turn.example/robots.txt", "/a"])
        self.assertEqual({c.args[0][0] for c in calls.call_args_list}, {"127.0.0.1"})

    def test_r58_one_end_for_everything_on_the_way(self):
        one, two, three = self.world("one.example", "two.example", "three.example")

        def slow(then, wait=0.5):
            def answer(me):
                time.sleep(wait)
                return then
            return answer
        to = lambda url: (302, {"Location": url, "Content-Length": "0"}, b"")
        self.srv.pages["one.example", "/robots.txt"] = slow(to(two + "/f"))
        self.srv.pages["two.example", "/robots.txt"] = slow(to(three + "/f"))
        self.srv.pages["three.example", "/robots.txt"] = slow((200, {"Content-Length": "0"}, b""), 30)
        self.srv.handle_error = lambda *a: None
        t = time.monotonic()
        with mock.patch.object(R, "ROBOTS_TOTAL", 1.4):
            self.ask(one + "/a", "NOT_READ", ["one.example/robots.txt", "two.example/robots.txt", "three.example/robots.txt", "one.example/a"])
        self.assertLess(time.monotonic() - t, 2.3)
        # what ran out on another host's way is asked for anew when the host's own page is wanted
        self.file(rules("Disallow: /a"), "two.example")
        self.assertEqual(R.article({"link": two + "/a"})[0]["reading"]["reasons"], ["ROBOTS"])

    def test_r59_a_spoiled_file_at_the_new_place(self):
        """As at the old one: the bans that came are obeyed, and nothing is held for whole that is not."""
        self.file(b"", "localhost")
        self.moved(self.other + "/f")
        asked, good = ["/robots.txt", "localhost/robots.txt", "localhost/f"], rules("Disallow: /b") + b"\n# x\n"
        zipped = gzip.compress(good) + b"garbage"
        for body, head in ((good, {"Content-Length": "900"}), (zipped, {"Content-Encoding": "gzip"})):
            self.lies("localhost", "/f", body, **head)
            self.ask("/b", "PIECE", ["/robots.txt", *asked[1:], "/robots.txt", "localhost/f"])
            self.ask("/a", "NOT_READ", ["/robots.txt", *asked[1:], "/robots.txt", "localhost/f", "/a"])
        self.srv.pages["localhost", "/f"] = (200, {}, good)                          # no proven end
        self.ask("/b", "PIECE", asked)
        self.lies("localhost", "/f", b"<!DOCTYPE html><html><form>Sign in</form></html>")         # a page to sign in: no rules, and nothing is filled in
        self.ask("/a", "NOT_READ", asked + ["/a"])
        self.assertEqual({m for m, _, _ in self.srv.every}, {"GET"})
        for status in (401, 403, 429, 500):
            self.srv.pages["localhost", "/f"] = (status, {"Content-Length": "0"}, b"")
            self.ask("/a", "NOT_READ", asked + ["/a"])
        for status in (404, 410):
            self.srv.pages["localhost", "/f"] = (status, {"Content-Length": "0"}, b"")
            self.ask("/a", "NO_CUT_FOUND", asked + ["/a"])
        self.lies("localhost", "/f", good)
        for status in (403, 503):                                                    # the other host's own rules cannot be read: no ban (D127), and the record says so
            self.file(b"", "localhost", status)
            self.ask("/a", "NOT_READ", asked + ["/a"])
            self.ask("/b", "PIECE", asked)

    def test_r59_an_older_ban_stays(self):
        self.file(rules("Disallow: /b\nDisallow: /f"))
        self.assertEqual(self.reads("/b")[:2], ("ROBOTS", False))
        self.lies("127.0.0.1", "/f", rules("Disallow: /c"))
        self.moved("/f")                                                             # moved to a place its older copy closes: not asked for
        self.later(R.ROBOTS_KEPT + 1)
        self.assertEqual(self.reads("/b"), ("ROBOTS", True, ["/robots.txt"]))
        self.lies("127.0.0.1", "/g", rules("Disallow: /c"))
        self.moved("/g")
        self.later(R.ROBOTS_AGAIN + 1)
        self.assertEqual(self.reads("/b"), ("OK", False, ["/robots.txt", "/g", "/b"]))               # a whole new file ends it

    def test_r60_four_hundred_worlds(self):
        """Hosts whose files lie anywhere, checked by a second, plain reckoning; and in the wild ones no closed address is asked for."""
        import random
        rnd, names = random.Random(28), [f"w{i}.example" for i in range(5)]
        hosts = dict(zip(names, self.world(*names)))
        places = ["/f", "/g", "/robots.txt"]
        for i in range(400):
            plain, own, jump = i % 2 == 0, {}, {}
            for k in [k for k in self.srv.pages if isinstance(k, tuple)]:
                del self.srv.pages[k]
            for n in names:
                files = {p: [d for d in ("/a", "/b", "/f", "/g") if rnd.random() < 0.35] for p in places}
                for p in places:
                    # plain worlds: only the first host's chain moves; every other host's own file lies where it should
                    if rnd.random() < 0.6 and not (plain and p == "/robots.txt" and n != names[0]):
                        jump[n, p] = (rnd.choice(names[1:] if plain else names), rnd.choice(places))
                        to = jump[n, p]
                        self.srv.pages[n, p] = (302, {"Location": hosts[to[0]] + to[1], "Content-Length": "0"}, b"")
                    else:
                        own[n, p] = files[p]
                        self.lies(n, p, rules("\n".join("Disallow: " + d for d in files[p])))
            self.srv.every.clear()
            R._known.clear()
            got = R.article({"link": hosts[names[0]] + "/a"})[0]["reading"]
            asked = [(h, p) for _, h, p in self.srv.every]
            for h, p in asked:
                self.assertFalse(p != "/robots.txt" and p in own.get((h, "/robots.txt"), []), (i, h, p, jump))
            self.assertLessEqual(len(asked), R.ROBOTS_ASKS + 1)
            if plain:
                at, seen, bans = (names[0], "/robots.txt"), [], None
                while at not in seen and len(seen) < 6:
                    seen.append(at)
                    if at in own:
                        bans = own[at]
                        break
                    at = jump[at]
                    if at[1] != "/robots.txt" and at[1] in own[at[0], "/robots.txt"]:
                        break
                self.assertEqual((got["reasons"] == ["ROBOTS"], "ROBOTS_NOT_READ" in got["marks"]), (bool(bans and "/a" in bans), bans is None), (i, own, jump))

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
            self.assertEqual(R._address(link), self.base + "/a")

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
        self.assertEqual((src.count("_pool()."), src.count(".request("), src.count("trip=trip")), (1, 1, 1))
        holds = {f.name for f in ast.walk(ast.parse(src)) if isinstance(f, ast.FunctionDef) for x in ast.walk(f) if isinstance(x, ast.Name) and x.id == "_pool"}
        self.assertEqual(holds, {"_request"})
        self.assertEqual(src.count("_request("), 2)                                  # itself, and _send after it asked the rules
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
