"""D124, robots.txt (his decisions 2026-12-23): R1-R20 of the plan. Rules and addresses only, no network. What the server is
really asked stands in test_source_reader.py (RobotsFile)."""
import ast
import json
import random
import sys
import time
import unittest
from pathlib import Path

import clean_env  # noqa: F401  (before any module of src/)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import robots as B  # noqa: E402
from urllib3.util import parse_url  # noqa: E402

SITE = "https://x.example"


def may(rules, path, **kw):
    text = rules if "user-agent" in rules.lower() else "User-agent: *\n" + rules
    return B.allows(B.read(text.encode(), who=kw.get("token", B.TOKEN)), B.address(SITE + path), **kw)


class Rules(unittest.TestCase):
    def table(self, rows):
        for rules, path, want in rows:
            self.assertEqual(may(rules, path), want, (rules, path))

    def test_r1_r3_whose_rules(self):
        ours, all_ = "User-agent: NBARumorsPipeline\nDisallow: /ours\n", "User-agent: *\nDisallow: /all\n"
        self.table([(all_, "/all", False), (ours + all_, "/all", True), (all_ + "\n" + ours, "/ours", False), (all_ + "\n" + ours, "/all", True),
                    ("User-agent: GPTBot\nDisallow: /", "/a", True)])
        for who in ("nba", "NBARumors", "NBARumorsPipelines", "NBARumorsPipeline-News", "x NBARumorsPipeline", "trafilatura", "GPTBot", "Googlebot", "ClaudeBot"):
            self.assertTrue(may(f"User-agent: {who}\nDisallow: /", "/a"), who)
        for who in ("NBARUMORSPIPELINE", "nbarumorspipeline", "NBARumorsPipeline/1.0", "NBARumorsPipeline/2 (x)"):
            self.assertFalse(may(f"User-agent: {who}\nDisallow: /", "/a"), who)
        two = "User-agent: NBARumorsPipeline\nDisallow: /a\n\nUser-agent: x\nDisallow: /b\n\nUser-agent: nbarumorspipeline\nDisallow: /c\n"
        self.table([(two, "/a", False), (two, "/b", True), (two, "/c", False)])
        self.assertTrue(may("User-agent: NBARumorsPipeline\n\nUser-agent: *\nDisallow: /\n".replace("\n\n", "\nAllow:\n\n"), "/a"))     # our own group, with nothing in it

    def test_r4_one_group_for_several(self):
        text = "User-agent: x\nUser-agent: NBARumorsPipeline\nSitemap: https://x.example/s\nCrawl-delay: 5\n\nDisallow: /a\nUser-agent: y\nDisallow: /b\n"
        self.table([(text, "/a", False), (text, "/b", True)])
        self.table([("User-agent: x\nSitemap: s\nUser-agent: *\nDisallow: /a", "/a", False), ("User-agent: *\nSitemap: s\nUser-agent: x\nDisallow: /a", "/a", False), ("User-agent: * \nDisallow: /a", "/a", False)])

    def test_r5_r7_from_the_first_letter_and_the_longest(self):
        self.table([("Disallow: /w/", "/w/api.php", False), ("Disallow: /w/", "/w/", False), ("Disallow: /w/", "/w", True), ("Disallow: /w/", "/wiki/Page", True),
                    ("Disallow: /w/", "/W/api.php", True), ("Disallow: /w/", "/a/w/x", True), ("Disallow: /w", "/wiki/Page", False), ("Disallow: w/", "/w/x", True),
                    ("Disallow: /", "/", False), ("Disallow: /", "/robots.txt", True), ("Disallow: /a", "", True)])
        for a in ("Disallow: /a\nAllow: /a/open", "Allow: /a/open\nDisallow: /a"):
            self.table([(a, "/a/x", False), (a, "/a/open/x", True), (a, "/a", False)])
        self.table([("Allow: /a\nDisallow: /a/shut", "/a/shut", False), ("Allow: /a\nDisallow: /a", "/a", True), ("Disallow: /a\nAllow: /a", "/a", True),
                    ("Allow: /page\nDisallow: /*.htm", "/page.htm", False), ("Allow: /::::\nDisallow: /*aaaa", "/::::aaaa", False), ("Allow: /$\nDisallow: /", "/", True), ("Allow: /$\nDisallow: /", "/x", False)])

    def test_r8_the_two_signs(self):
        self.table([("Disallow: /*.php", "/a/b.php", False), ("Disallow: /*.php", "/a.php?x", False), ("Disallow: /*.php$", "/a.php", False), ("Disallow: /*.php$", "/a.php?x", True),
                    ("Disallow: /*.php$", "/a.php.php", False), ("Disallow: /a*", "/abc", False), ("Disallow: /a*b*c", "/axxbxxcxx", False), ("Disallow: /a*b*c", "/axxcxxb", True),
                    ("Disallow: /a$", "/a", False), ("Disallow: /a$", "/ab", True), ("Disallow: /a$b", "/a$b", False), ("Disallow: /a$b", "/a", True), ("Disallow: *", "/x", False),
                    ("Disallow: /a*a$", "/a", True), ("Disallow: /a*a$", "/aa", False), ("Disallow: **", "/x", False), ("Disallow: $", "/", True), ("Disallow: /x*$", "/xyz", False),
                    ("Disallow: /*/*/deep", "/a/b/deep", False), ("Disallow: /*/*/deep", "/a/deep", True)])
        real = "Disallow: /wiki/Special:\nDisallow: /wiki/Special%3A\nDisallow: /wiki/Special:EntityData/\nAllow: /wiki/Special:EntityData/*.\n"      # Wikidata's own lines
        self.table([(real, "/wiki/Special:EntityData/Q42.json", True), (real, "/wiki/Special:EntityData/Q42", False), (real, "/wiki/Special:Search", False),
                    (real, "/wiki/Special%3ASearch", False), (real, "/wiki/Q42", True)])

    def test_r5_wikipedias_own_lines(self):
        """The excerpt read 2026-12-23: the interface is closed but for four doors, the articles are open."""
        real = ("Allow: /w/api.php?action=mobileview&\nAllow: /w/load.php?\nAllow: /api/rest_v1/?doc\nAllow: /w/rest.php/site/v1/sitemap\n"
                "Disallow: /w/\nDisallow: /api/\nDisallow: /trap/\nDisallow: /wiki/Special:\nDisallow: /wiki/Special%3A\n")
        self.table([(real, "/w/api.php?action=query&list=search", False), (real, "/w/index.php?title=A&oldid=1", False), (real, "/api/rest_v1/page/html/A", False),
                    (real, "/wiki/Special:Search?search=a", False), (real, "/wiki/Kobe_Bryant", True), (real, "/wiki/2012%E2%80%9313_Los_Angeles_Lakers_season", True),
                    (real, "/w/api.php?action=mobileview&page=A", True), (real, "/w/rest.php/site/v1/sitemap", True), (real, "/wiki/Trap", True), (real, "/", True)])

    def test_r9_r10_queries_and_spelling(self):
        self.table([("Disallow: /*?q=", "/s?q=1", False), ("Disallow: /s?q=", "/s?r=1&q=2", True), ("Disallow: /s", "/s?q=1", False),
                    ("Disallow: /~joe", "/%7Ejoe", False), ("Disallow: /%7ejoe", "/~joe", False), ("Disallow: /w/", "/%77/x", False), ("Disallow: /%77/", "/w/x", False),
                    ("Disallow: /a%2Fb", "/a/b", True), ("Disallow: /a/b", "/a%2Fb", True), ("Disallow: /a%2fb", "/a%2Fb", False), ("Disallow: /ქ", "/%E1%83%A5", False),
                    ("Disallow: /%e1%83%a5", "/ქ", False), ("Disallow: /a b", "/a%20b", False), ("Disallow: /a%20b", "/a b", False), ("Disallow: /x:y", "/x%3Ay", False),
                    ("Disallow: /x%3ay", "/x:y", False), ("Disallow: /x%y", "/x%25y", False), ("Disallow: /a%2A", "/a*", False), ("Disallow: /a%2A", "/ab", True),
                    ("Disallow: /a%24", "/a$", False), ("Disallow: /a%24", "/a", True), ("Disallow: /*?*/shut", "/a?b=%2Fshut", False)])

    def test_r11_an_address_that_walks_about(self):
        for path in ("/a/../w/x", "/./w/x", "/a/%2E%2E/w/x", "/a/%2e./w/x", "/../w/x", "/w/x#y", "/w/./x"):
            self.assertFalse(may("Disallow: /w/", path), path)
        for path in ("//w/x", "/w%2Fx", "/w/../x", "/a?/w/x", "/%2577/x"):                  # other addresses: the site did not forbid them
            self.assertTrue(may("Disallow: /w/", path), path)

    def test_r12_r13_how_people_write_the_file(self):
        self.table([("Disallow:", "/a", True), ("Disallow: /a # not here", "/a", False), ("#Disallow: /a", "/a", True), ("user-AGENT :  *\r\ndisALLOW:/a\r\n", "/a", False),
                    ("\ufeffUser-agent: *\nDisallow: /a", "/a", False), ("User-agent: *\rDisallow: /a", "/a", False), ("User-agent: *\n\n\nDisallow: /a", "/a", False),
                    ("User-agent: *\n???\nHello there\nDisallow /b\nNoindex: /c\nDisallow: /a", "/a", False), ("User-agent: *\nDisallow /b\nDisallow: /a", "/b", True),
                    ("Disallow: /a\nUser-agent: x\nDisallow: /", "/a", True), ("User-agent: *\nDisallow: /a\u2028b", "/a", True)])
        for clear in (b"", b"# x", b"Sitemap: x", b"hello", b"<p>x</p>\nUser-agent: *\nDisallow: /a"):
            self.assertIsNotNone(B.read(clear), clear)
        for no_file in (b"<html>", b"\n\t<!doctype html>", b"\xef\xbb\xbf<html>"):
            self.assertIsNone(B.read(no_file), no_file)
        spoiled = B.read(b"User-agent: *\nDisallow: /\xe9\nDisallow: /a")                    # its own line only
        self.assertEqual([B.allows(spoiled, SITE + x) for x in ("/a", "/b")], [False, True])

    def test_r18_googles_own_parser_says_the_same(self):
        """cases/robots_google.json: files made at random and what Google's open parser (github.com/google/robotstxt 22b355f)
        answered for our name. Left out: %41 for A, which RFC 9309 has us read and Google does not, and Google's own index.html."""
        rows = json.loads((ROOT / "tests/cases/robots_google.json").read_text(encoding="utf-8"))
        self.assertGreater(min(sum(want == w for *_, want in rows) for w in (True, False)), 100)
        for text, url, want in rows:
            self.assertEqual(B.allows(B.read(text.encode()), url), want, (text, url))

    def test_r14_a_hostile_rule_costs_nothing(self):
        t = time.monotonic()
        for rule in ("/" + "*a" * 200 + "$", "/" + "*" * 5000 + "b", "/" + "a*" * 2000):
            may(f"Disallow: {rule}", "/" + "a" * 5000 + "c")
        may("\n".join(f"Disallow: /{i}*x*y$" for i in range(5000)), "/" + "xy" * 500)
        self.assertLess(time.monotonic() - t, 3)

    def test_r15_r16_what_is_checked_is_what_goes_out(self):
        self.assertEqual(B.address(" HTTPS://User:pw@X.Example:443/%7ea/./b/../c?d=%2f#e "), "https://x.example/~a/c?d=%2F")
        self.assertEqual([B.address(u) for u in ("http://x.example", "http://x.example:80?q", "http://x.example:81/", "https://[::1]:8/a")],
                         ["http://x.example/", "http://x.example/?q", "http://x.example:81/", "https://[::1]:8/a"])
        for bad in ("file:///etc/passwd", "ftp://x.example/a", "x.example/a", "//x.example/a", "https:///a", "https://", "", "javascript:x", "https://x.example:99999/", "https://x.example:a/"):
            self.assertIsNone(B.address(bad), bad)
        rnd = random.Random(5)
        for _ in range(3000):
            u = SITE + "/" + "".join(rnd.choice(("a", "/", ".", "..", "%2e", "%2E%2e", "%2F", "%77", "%", "%zz", "?", "&", "=", "*", "$", "\\", " ", "\n", "é", "ქ", "#", "@", ":", "%25", "%32%45", '"', "[")) for _ in range(rnd.randint(0, 12)))
            out = B.address(u)
            self.assertEqual((B.address(out), parse_url(out).url, parse_url(out).request_uri), (out, out, out[len(SITE):]), u)       # the library changes nothing more
            self.assertTrue(out.isascii())
            self.assertFalse(any(x in ("..", ".") for x in out.partition("?")[0].split("/")), u)

    def test_r17_the_standards_own_examples(self):
        """RFC 9309, 2.2.1 (merged groups), 2.2.2 (the table) and 5.1, 5.2."""
        self.table([("Disallow: /foo/bar?baz=quz", "/foo/bar?baz=quz", False), ("Disallow: /foo/bar?baz=https://foo.bar", "/foo/bar?baz=https%3A%2F%2Ffoo.bar", False),
                    ("Disallow: /foo/bar?baz=https%3A%2F%2Ffoo.bar", "/foo/bar?baz=https://foo.bar", False), ("Disallow: /foo/bar/\u30c4", "/foo/bar/%E3%83%84", False),
                    ("Disallow: /foo/bar/%E3%83%84", "/foo/bar/\u30c4", False), ("Disallow: /foo/bar/%62%61%7A", "/foo/bar/baz", False)])
        simple = ("User-Agent: *\nDisallow: *.gif$\nDisallow: /example/\nAllow: /publications/\n\nUser-Agent: foobot\nDisallow:/\nAllow:/example/page.html\n"
                  "Allow:/example/allowed.gif\n\nUser-Agent: barbot\nUser-Agent: bazbot\nDisallow: /example/page.html\n\nUser-Agent: quxbot\n")
        for who, path, want in (("x", "/a.gif", False), ("x", "/example/a", False), ("x", "/publications/a", True), ("x", "/", True), ("foobot", "/a", False), ("foobot", "/example/page.html", True),
                                ("foobot", "/example/allowed.gif", True), ("barbot", "/example/page.html", False), ("bazbot", "/example/page.html", False), ("barbot", "/a.gif", True),
                                ("quxbot", "/example/a", True)):
            self.assertEqual(may(simple, path, token=who), want, (who, path))
        longest = "User-Agent: foobot\nAllow: /example/page/\nDisallow: /example/page/disallowed.gif\n"
        self.assertFalse(may(longest, "/example/page/disallowed.gif", token="foobot"))

    def test_r19_r20_only_an_answer_and_no_exceptions(self):
        src = (ROOT / "src/robots.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        self.assertEqual({getattr(n, 'module', a.name) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} - {"__future__"}, {"re", "urllib3.exceptions", "urllib3.util"})
        self.assertFalse({getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)} & {"open", "print", "request", "urlopen", "write"})
        self.assertNotRegex(src.lower(), "wikipedia|google|espn")
        self.assertEqual(B.allows.__code__.co_varnames[:B.allows.__code__.co_argcount], ("groups", "url", "token"))


if __name__ == "__main__":
    unittest.main()
