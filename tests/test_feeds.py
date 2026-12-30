"""D18: src/feeds.py, the reader of the open RSS feeds. No network: every answer is made up here."""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import urllib.response
from datetime import datetime, timezone
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_env  # noqa: F401,E402
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import feeds  # noqa: E402

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
A = {"name": "A", "url": "https://www.a.test/feed"}


def item(n, date="Sat, 26 Dec 2026 10:00:00 +0000", link=None, title=None, summary="Short line."):
    when = f"<pubDate>{date}</pubDate>" if date else ""
    return (f"<item><title>{title or f'Story {n}'}</title><link>{link or f'https://www.a.test/{n}'}</link>{when}<description><![CDATA[{summary}]]></description>"
            "<content:encoded><![CDATA[THE WHOLE ARTICLE]]></content:encoded><media:thumbnail url='https://www.a.test/PHOTO.jpg'/></item>")


def rss(*items):
    return ('<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:media="http://search.yahoo.com/mrss/">'
            f"<channel><title>A</title>{''.join(items)}</channel></rss>").encode()


class Web:
    """answers: url -> (status, body, marks) or an exception; robots.txt is 404 unless given."""

    def __init__(self, **answers):
        self.answers, self.asked = {k.replace("__", "/"): v for k, v in answers.items()}, []

    def count(self):
        """(requests for a robots.txt, requests for a feed)"""
        robots = sum(urlsplit(u).path == "/robots.txt" for u, _ in self.asked)
        return robots, len(self.asked) - robots

    def __call__(self, url, known):
        self.asked.append((url, dict(known)))
        a = self.answers.get(url, (404, b"", {}))
        if isinstance(a, Exception):
            raise a
        return a


def web(body=b"", status=200, marks=None, robots=None):
    w = Web()
    w.answers[A["url"]] = body if isinstance(body, Exception) else (status, body, marks or {})
    if robots is not None:
        w.answers["https://www.a.test/robots.txt"] = robots if isinstance(robots, (tuple, Exception)) else (200, robots, {})
    return w


class Reader(unittest.TestCase):
    def test_a_lead_holds_no_article_and_no_photo(self):
        long = "word " * 200
        store = {}
        r = feeds.read([{**A, "mixed": True, "asks": True}], store, NOW,
                       web(rss(item(1, summary="<p>He &amp; she.</p><p>The post <a href='x'>Story 1</a> appeared first on <a href='y'>A</a>.</p>"), item(2, summary=long))))
        text = json.dumps(store)
        self.assertNotIn("WHOLE ARTICLE", text)
        self.assertNotIn("PHOTO", text)
        one, two = (next(x for x in store["leads"].values() if x["title"] == f"Story {n}") for n in (1, 2))
        self.assertEqual((one["line"], one["publisher"], one["published"]), ("He & she.", "A", "2026-12-26T10:00:00+00:00"))
        self.assertTrue(one["mixed"] and one["asks"] and "weak" not in one)
        self.assertLessEqual(len(two["line"]), feeds.SUMMARY + 3)
        self.assertEqual((r["read"], r["of"], r["new"], r["not read"]), (1, 1, 2, []))

    def test_several_readings_keep_what_the_feed_lost(self):
        store = {}
        feeds.read([A], store, NOW, web(rss(item(1), item(2))))
        r = feeds.read([A], store, NOW, web(rss(item(2, link="http://www.a.test/2?utm_source=rss#x"), item(3))))
        self.assertEqual((r["new"], sorted(x["title"] for x in store["leads"].values())), (1, ["Story 1", "Story 2", "Story 3"]))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x" / "s.json"
            self.assertEqual(feeds.load(p), {})
            feeds.save(p, store)
            self.assertEqual(feeds.load(p), store)
            p.write_text("{cut", encoding="utf-8")
            with self.assertRaises(ValueError):
                feeds.load(p)

    def test_a_failed_feed_is_never_no_news(self):
        cases = {"HTTP_403": web(status=403), "HTTP_429": web(status=429), "FAILED_TimeoutError": web(TimeoutError()), "NOT_A_FEED": web(b"<html><body>Are you human?</body></html>"),
                 "TOO_BIG": web(b"x" * (feeds.MAX_BYTES + 1)), "EMPTY": web(rss()), "CUT": web(rss(item(1), item(2), item(3))[:-120]), "UNUSABLE": web(rss(item(1, link="javascript:x"))), "OK": web(rss(item(1))), "NOT_MODIFIED": web(status=304)}
        for state, w in cases.items():
            store = {}
            r = feeds.read([A], store, NOW, w)
            self.assertEqual(r["feeds"][0]["state"], state)
            ok = state in ("OK", "NOT_MODIFIED")
            self.assertEqual((r["read"], len(r["not read"]), "read" in store["feeds"][A["url"]]), (int(ok), int(not ok), ok), state)
            self.assertEqual(w.count(), (1, 1), state)                                          # one of each kind, no second try after a refusal

    def test_a_cut_feed_gives_its_whole_stories_and_is_asked_for_again(self):
        store, whole = {}, rss(item(1), item(2), item(3))
        r = feeds.read([A], store, NOW, web(whole[:whole.index(b"Story 3")], marks={"etag": "cut", "modified": "cut"}))
        self.assertEqual((r["feeds"][0]["state"], r["read"], sorted(x["title"] for x in store["leads"].values())), ("CUT", 0, ["Story 1", "Story 2"]))
        w = web(whole)
        r = feeds.read([A], store, NOW, w)
        self.assertEqual((r["new"], next(k for u, k in w.asked if u == A["url"]).get("etag")), (1, None))

    def test_a_small_fault_in_a_whole_file_is_no_cut(self):
        fault = b"\n" + rss(item(1), item(2))                                                  # as Eurohoops sends it
        self.assertEqual((feeds.leads(fault, A, NOW)[0], feeds.leads(fault[:-6], A, NOW)[0]), ("OK", "CUT"))

    def test_a_feed_cut_at_any_byte(self):
        """Wherever the file breaks off: never OK, never a half story, and every whole story is there."""
        body = rss(item(1, title="O’Neal &amp; Jokić"), item(2, summary="It’s <b>loud</b>."), item(3, link="https://www.a.test/3-long-name"))
        full = {x["link"]: x for x in feeds.leads(body, A, NOW)[1]}
        self.assertEqual(len(full), 3)
        for n in range(1, len(body)):
            state, found = feeds.leads(body[:n], A, NOW)
            self.assertIn(state, ("CUT", "NOT_A_FEED"), n)
            self.assertEqual((len(found), [x for x in found if x != full.get(x["link"])]), (body[:n].count(b"</item>"), []), n)

    def test_damage_inside_a_file(self):
        """The end is there, the middle is not right: CUT too, and only the stories that are whole."""
        good = rss(item(1), item(2), item(3))
        at = good.index(b"Story 2")
        atom = (b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>A</title><entry><title>Story 1</title><link href="https://www.a.test/1"/></entry>'
                b'<entry><title>Story 2</title><link href="https://www.a.test/2')
        for body, titles in ((good.replace(b"Story 2", b"Story & 2"), ["Story 1", "Story 3"]), (good.replace(b"Story 2", b"Story \xff 2"), ["Story 1", "Story 3"]),
                             (good.replace(b"Story 2</title>", b"Story 2"), ["Story 1", "Story 3"]), (good[:at] + good[good.index(b"Story 3") + 40:], ["Story 1"]),
                             (good + b"<rss>", ["Story 1", "Story 2", "Story 3"]), (atom, ["Story 1"])):
            state, found = feeds.leads(body, A, NOW)
            self.assertEqual((state, sorted(x["title"] for x in found)), ("CUT", titles), body[at - 10:at + 30])

    def test_a_cut_feed_keeps_the_marks_of_the_last_good_reading(self):
        store, whole = {}, rss(item(1), item(2), item(3))
        feeds.read([A], store, NOW, web(rss(item(1)), marks={"etag": "good"}))
        r = feeds.read([A], store, NOW, web(whole[:-150], marks={"etag": "cut"}))
        self.assertEqual((r["feeds"][0]["state"], r["read"], r["not read"], len(store["leads"])), ("CUT", 0, ["A: CUT"], 2))
        w = web(whole, marks={"etag": "new"})
        r = feeds.read([A], store, NOW, w)
        self.assertEqual((next(k for u, k in w.asked if u == A["url"])["etag"], r["read"], r["new"], len(store["leads"])), ("good", 1, 1, 3))

    def test_a_failure_takes_nothing_from_the_history(self):
        store = {}
        feeds.read([A], store, NOW, web(rss(item(1), item(2))))
        before = json.dumps(store["leads"], sort_keys=True)
        for w in (web(status=403), web(TimeoutError()), web(rss()), web(b"<html></html>")):
            r = feeds.read([A], store, NOW, w)
            self.assertEqual((json.dumps(store["leads"], sort_keys=True), r["new"], r["read"]), (before, 0, 0))
            self.assertEqual(r["feeds"][0]["last read"], NOW.isoformat())                       # the last good reading stays known

    def test_one_story_in_two_feeds_is_one_lead(self):
        w = web(rss(item(1), item(1), item(2)))
        w.answers["https://www.a.test/gossip/feed"] = (200, rss(item(1, link="https://WWW.a.test/1?utm_medium=x"), item(3)), {})
        store = {}
        r = feeds.read([A, {"name": "A", "url": "https://www.a.test/gossip/feed"}], store, NOW, w)
        self.assertEqual(([x["new"] for x in r["feeds"]], len(store["leads"])), ([2, 1], 3))

    def test_one_dead_feed_stops_no_other(self):
        w = web(TimeoutError())
        w.answers["https://b.test/feed"] = (200, rss(item(9)), {})
        r = feeds.read([A, {"name": "B", "url": "https://b.test/feed"}], {}, NOW, w)
        self.assertEqual([x["state"] for x in r["feeds"]], ["FAILED_TimeoutError", "OK"])

    def test_robots(self):
        """D127, the owner's wording: unread is no ban; a closed path is closed, and only that path."""
        for robots in ((404, b"", {}), (403, b"", {}), (500, b"", {}), TimeoutError(), b"<html>\nUser-agent: *\nDisallow: /\n</html>", b"User-agent: *\nDisallow: /admin", b"User-agent: Other\nDisallow: /"):
            self.assertEqual(feeds.read([A], {}, NOW, web(rss(item(1)), robots=robots))["feeds"][0]["state"], "OK", robots)
        for robots in (b"User-agent: *\nDisallow: /feed", b"User-agent: *\nDisallow: /", b"User-agent: NBARumorsBot\nDisallow: /"):
            w = web(rss(item(1)), robots=robots)
            self.assertEqual(feeds.read([A], {}, NOW, w)["feeds"][0]["state"], "ROBOTS", robots)
            self.assertNotIn(A["url"], [u for u, _ in w.asked])
            self.assertEqual(w.count(), (1, 0))
        w = web(rss(item(1)), robots=b"User-agent: *\nDisallow: /private")
        w.answers["https://www.a.test/nba/feed"] = (200, rss(item(2)), {})
        feeds.read([A, {"name": "A", "url": "https://www.a.test/nba/feed"}], {}, NOW, w)
        self.assertEqual(w.count(), (1, 2))                                                     # one robots.txt a host, one request a feed

    def test_the_two_kinds_of_request_of_a_whole_run(self):
        w = Web()
        feeds.read(feeds.FEEDS, {}, NOW, w)
        hosts = {urlsplit(f["url"]).netloc for f in feeds.FEEDS}
        self.assertEqual(w.count(), (len(hosts), len(feeds.FEEDS)))
        self.assertEqual(w.count(), (17, 18))                                                   # TalkBasket has two feeds
        first = {}
        for u, _ in w.asked:
            first.setdefault(urlsplit(u).netloc, u)
        self.assertTrue(all(urlsplit(u).path == "/robots.txt" for u in first.values()))         # robots.txt comes first

    def test_an_unchanged_feed_is_not_sent_twice(self):
        store = {}
        feeds.read([A], store, NOW, web(rss(item(1)), marks={"etag": "e1", "modified": "m1"}))
        feeds.read([A], store, NOW, web(b"<html>oops</html>", marks={"etag": "bad", "modified": "bad"}))
        w = web(status=304)
        feeds.read([A], store, NOW, w)
        known = next(k for u, k in w.asked if u == A["url"])
        self.assertEqual((known["etag"], known["modified"]), ("e1", "m1"))

    def test_dates(self):
        store = {}
        r = feeds.read([A], store, NOW, web(rss(item(1, date=None), item(2, date="Sat, 02 Jan 2027 10:00:00 +0000"), item(3, date="Fri, 25 Dec 2026 20:00:00 -0500"))))
        self.assertEqual({x["title"]: x["published"] for x in store["leads"].values()},
                         {"Story 1": None, "Story 2": None, "Story 3": "2026-12-26T01:00:00+00:00"})
        self.assertEqual((r["feeds"][0]["undated"], r["feeds"][0]["newest"]), (2, "2026-12-26T01:00:00+00:00"))

    def test_links(self):
        self.assertEqual(feeds.clean_link("http://A.test/x?id=5&utm_source=a&fbclid=1#c"), "https://a.test/x?id=5")
        for bad in ("javascript:alert(1)", "ftp://a.test/x", "/x", ""):
            self.assertEqual(feeds.clean_link(bad), "")
        store = {}
        feeds.read([A], store, NOW, web(rss(item(1, link="javascript:alert(1)"), item(2))))
        self.assertEqual(len(store["leads"]), 1)

    def test_a_feed_does_not_move_to_another_site(self):
        h = feeds._SameSite()
        req = urllib.request.Request("https://www.a.test/feed")
        for to in ("https://a.test/rss", "https://www.a.test/rss", "https://A.test/rss", "https://a.test:443/rss"):
            self.assertEqual(h.redirect_request(req, None, 301, "", {}, to).full_url, to)
        for to in ("https://b.test/feed", "https://a.test.b.test/feed", "https://sub.a.test/feed", "http://a.test/feed", "http://a.test:443/feed", "https://a.test:8443/feed",
                   "https://a.test:80/feed", "https://a.test:0/feed", "https://a.test:99999/feed", "https://a.test:x/feed", "https://a.test@b.test/feed",
                   "https://user@a.test/feed", "https://user:pw@a.test/feed", "https://user:pw@www.a.test:443/feed", "https://:pw@a.test/feed", "https://@a.test/feed"):
            with self.assertRaises(urllib.error.HTTPError):
                h.redirect_request(req, None, 301, "", {}, to)

    def test_a_refused_redirect_sends_no_second_request(self):
        """The real urllib opener that fetch() builds; only the line itself is replaced. Every request that would leave is written down."""
        sent, goes = [], {}

        def answer(req):
            sent.append(req.full_url)
            head, to = Message(), goes.get(req.full_url)
            if to:
                head["Location"] = to
            body = b"" if to else rss(item(1)) if "robots" not in req.full_url else b"User-agent: *\nDisallow: /admin"
            r = urllib.response.addinfourl(io.BytesIO(body), head, req.full_url, 302 if to else 200)
            r.msg = "x"
            return r

        class Https(urllib.request.BaseHandler):
            def https_open(self, req):
                return answer(req)

        class Http(urllib.request.BaseHandler):
            def http_open(self, req):
                return answer(req)

        with mock.patch.object(urllib.request, "HTTPSHandler", Https), mock.patch.object(urllib.request, "HTTPHandler", Http):
            for to in ("https://b.test/feed", "http://www.a.test/feed", "https://www.a.test:8443/feed", "https://user@www.a.test/x", "https://user:pw@www.a.test/x", "//b.test/feed"):
                sent.clear()
                goes.clear()
                goes[A["url"]] = to
                self.assertEqual(feeds.fetch(A["url"], {}), (302, b"", {}), to)
                self.assertEqual(sent, [A["url"]], to)
            sent.clear()
            store = {}
            r = feeds.read([A], store, NOW)                                                     # the whole way, robots.txt too
            self.assertEqual((sent, r["feeds"][0]["state"], r["read"], store["leads"]), (["https://www.a.test/robots.txt", A["url"]], "HTTP_302", 0, {}))
            goes["https://www.a.test/robots.txt"] = "https://b.test/robots.txt"                 # refused: unread, so no ban
            goes.pop(A["url"])
            sent.clear()
            self.assertEqual(feeds.read([A], {}, NOW)["feeds"][0]["state"], "OK")
            self.assertEqual(sent, ["https://www.a.test/robots.txt", A["url"]])
            for to in ("https://a.test/rss", "/rss"):                                           # an allowed one is followed
                sent.clear()
                goes[A["url"]] = to
                self.assertEqual(feeds.fetch(A["url"], {})[0], 200)
                self.assertEqual(sent, [A["url"], "https://a.test/rss" if to[0] == "h" else "https://www.a.test/rss"])

    def test_the_list_and_nothing_calls_it_yet(self):
        urls = [f["url"] for f in feeds.FEEDS]
        self.assertEqual(len(urls), len(set(urls)))
        for u in urls:
            self.assertTrue(u.startswith("https://"))
        for name, url, mixed in (("CBS Sports", "https://www.cbssports.com/rss/headlines/nba/", True), ("Yahoo Sports", "https://sports.yahoo.com/nba/rss/", False),
                                 ("ClutchPoints", "https://clutchpoints.com/nba/feed", False), ("HITC", "https://www.hitc.com/nba/feed/", False),
                                 ("Yardbarker", "https://www.yardbarker.com/rss/sport/3", False),
                                 ("EssentiallySports", "https://www.essentiallysports.com/category/nba/feed/", False)):   # their terms ask for a permission
            self.assertEqual([f for f in feeds.FEEDS if f["name"] == name], [{"name": name, "url": url, **({"mixed": True} if mixed else {}), "asks": True}])
        for u in urls:
            for no in ("iheart", "news.google", "courtlistener", "reddit", "sbnation", "sportsnaut", "espn", "nba.com", "sec.gov", "silverscreenandroll", "frontofficesports", "sportico"):
                self.assertNotIn(no, u)
        for f in (ROOT / "src").glob("*.py"):
            if f.name != "feeds.py":
                self.assertNotRegex(f.read_text(encoding="utf-8"), r"(?m)^\s*(import feeds\b|from feeds\b)", f.name)


if __name__ == "__main__":
    unittest.main()
