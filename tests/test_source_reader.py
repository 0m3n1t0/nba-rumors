"""D124, the research AI, stage 2 (his decisions 2026-12-22): W1-W21 and W29-W38 of docs/P1_RESEARCH_AI.md, part III
(W22-W28, W30-W32 are in test_measure.py and test_completeness.py). Invented pages from a server on this machine: they
prove the rules, never that a real site is read."""
import contextlib
import gzip
import http.server
import io
import json
import logging
import ssl
import subprocess
import sys
import tempfile
import threading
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

SAFE_POOL = R._pool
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


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        srv = self.server
        srv.seen.append((self.path, dict(self.headers)))
        answer = srv.pages.get(self.path.split("?")[0])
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


class Local(unittest.TestCase):
    """A server on this machine; the safe pool, which refuses such an address, is tested by itself (W8, W9)."""

    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.pages, self.srv.seen = {}, []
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
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), warnings.catch_warnings(record=True) as warned, \
                mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(gnewsdecoder=self.loud)}):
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
    def loud(link, timeout):
        print(link)
        logging.getLogger("decoder").error(link)
        raise OSError(link)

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
        import trafilatura.downloads as lib
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with tempfile.TemporaryDirectory() as tmp:                                 # made here and thrown away: no key is kept
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                            "-keyout", f"{tmp}/k", "-out", f"{tmp}/c"], check=True, capture_output=True)
            ctx.load_cert_chain(f"{tmp}/c", f"{tmp}/k")
        self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True)
        self.srv.handle_error = lambda *a: None
        self.put("/a", page([LAST]))
        link = f"https://localhost:{self.srv.server_port}/a"

        def pool():
            real = lib.create_pool
            with mock.patch.object(lib, "create_pool", lambda ssrf_protection, **kw: real(ssrf_protection=False, **kw)):
                return SAFE_POOL()
        with mock.patch.object(R, "_pool", pool):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["NO_ANSWER"])
        self.assertEqual(self.srv.seen, [])
        with mock.patch.object(R, "_pool", lambda: urllib3.PoolManager(cert_reqs="CERT_NONE")), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.assertEqual(R.article({"link": link})[0]["reading"]["status"], "NO_CUT_FOUND")         # the server itself works

    def test_w9_addresses_that_are_not_read(self):
        with mock.patch.object(R, "_pool", SAFE_POOL):                              # the real one: no address inside a network
            link = self.put("/a", page([LAST]))
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["NO_ANSWER"])
            self.assertEqual(self.srv.seen, [])
        hop = self.srv.pages["/hop"] = (302, {"Location": "/a", "Content-Length": "0"}, b"")
        self.assertTrue(hop)
        self.assertEqual(R.article({"link": self.base + "/hop"})[0]["reading"]["status"], "NO_CUT_FOUND")
        self.srv.seen.clear()
        for link in ("https://www.youtube.com/watch?v=1", "https://youtu.be/1", "file:///etc/passwd", "ftp://x.example/a", "https:///a"):
            self.assertEqual(R.article({"link": link})[0]["reading"]["reasons"], ["LINK_REFUSED"], link)
        for answer in ({"success": False}, {"success": True, "decoded_url": "https://news.google.com/x"}, {"success": True}):
            with mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(gnewsdecoder=lambda *a, r=answer, **k: r)}):
                self.assertEqual(R.article({"link": "https://news.google.com/rss/1"})[0]["reading"]["reasons"], ["LINK_NOT_DECODED"])
        with mock.patch.dict(sys.modules, {"googlenewsdecoder": types.SimpleNamespace(gnewsdecoder=lambda *a, **k: {"success": True, "decoded_url": self.base + "/a"})}):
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
