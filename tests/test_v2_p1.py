"""D124 P1, preparation (his answers 2026-12-22): the dossier's mechanical checks, the research
executor, provenance, and the evidence auditor on invented answers. Offline: no model, no network."""
import contextlib
import copy
import io
import json
import sys
import types
import unittest
from pathlib import Path

import clean_env  # noqa: F401  (before any module of src/)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
with contextlib.redirect_stdout(io.StringIO()):
    import dossier as D  # noqa: E402
    import evidence_audit as A  # noqa: E402
    import investigate as I  # noqa: E402

TEXTS = {
    "s1": "Boston lost again on Friday.\nJaylen Stone said the coach was lazy with the passes in the fourth quarter. "
          "He then left the arena without another word.\nThe team plays Miami next.",
    "s2": "Reporter Ann Lee saw the argument herself. Stone and coach Bill Marsh argued for five minutes near the bench.",
    "s3": "According to Ann Lee of the Daily Hoop, Stone and coach Bill Marsh argued for five minutes. Fans noticed.",
}


def src(sid, publisher, origin="ORIGINAL", reporter=None, relies=(), kind="article"):
    return {"sid": sid, "url": f"https://x.example/{sid}", "publisher": publisher, "tier": 1, "date": None,
            "kind": kind, "text_sha256": D.text_hash(TEXTS.get(sid, "")), "origin": origin, "reporter": reporter,
            "relies_on": list(relies)}


def rel(sentence, sid=None, outlet=None, reporter=None):
    return {"sid": sid, "outlet": outlet, "reporter": reporter, "sentence": sentence}


def ev(eid, claim, type_, quotes=(), premises=(), **kw):
    base = {"eid": eid, "claim": claim, "type": type_, "relation": None if premises else "DIRECT", "speaker": None,
            "reporter": None, "motive_of": None, "official": False,
            "quotes": [{"sid": s, "text": t} for s, t in quotes], "premises": list(premises), "date": None,
            "qualifiers": []}
    return {**base, **kw}


def good():
    return {
        "story": {"title": "Stone vs Marsh", "kind": "beef", "formats": ["short"],
                  "people": [{"name": "Jaylen Stone", "role": "player"}, {"name": "Bill Marsh", "role": "coach"}]},
        "sources": [src("s1", "Boston Paper", reporter="Tom Fry"), src("s2", "Daily Hoop", reporter="Ann Lee"),
                    src("s3", "Hoop Repeat", "DERIVED", relies=[rel("According to Ann Lee of the Daily Hoop", outlet="Daily Hoop", reporter="Ann Lee")])],
        "evidence": [
            ev("e1", "Stone called the coach lazy with the passes.", "FACT",
               [("s1", "Jaylen Stone said the coach was lazy with the passes in the fourth quarter")], official=True, speaker="Jaylen Stone"),
            ev("e2", "They argued for five minutes.", "REPORTED",
               [("s2", "Stone and coach Bill Marsh argued for five minutes near the bench"),
                ("s3", "Stone and coach Bill Marsh argued for five minutes")], relation="ATTRIBUTED", reporter="Ann Lee"),
            ev("e3", "The two are at odds.", "INFERENCE", premises=["e1", "e2"])],
        "timeline": [{"date": "2026-12-18", "event": "the argument", "eids": ["e2"]}],
        "background": [{"text": "It was a loss.", "eids": ["e1"]}],
        "conflicts": [], "gaps": [{"gid": "g1", "question": "Did Marsh answer?", "why": "no report"}],
        "analysis": {"thesis": "t", "steps": [{"text": "a", "eids": ["e1"]}],
                     "alternatives": [{"text": "b", "support": "c", "weakness": "d"}], "counter": "x", "next": "y"},
        "original_value": "Both sides in one place.",
        "angles": [{"emotion": "anger", "shock": "lazy", "eids": ["e1"], "risk": "low"},
                   {"emotion": "tension", "shock": "five minutes", "eids": ["e2"], "risk": "low"}],
        "audience_value": "v",
        "promise_boundaries": {"may_claim": [{"text": "lazy", "eids": ["e1"], "gids": []}], "must_hedge": [],
                               "must_not_claim": [{"text": "Marsh answered", "eids": [], "gids": ["g1"]}]},
        "ethics": [], "signature": {"angle": "a", "structure": "b", "emotion": "c", "thesis": "d"}}


class DossierChecks(unittest.TestCase):
    def codes(self, d, texts=TEXTS, **kw):
        return {c for c, _, _ in D.check(d, texts, **kw)}

    def test_a_sound_dossier_has_no_problem(self):
        self.assertEqual(D.check(good(), TEXTS), [])

    def test_schema(self):
        for change in (lambda d: d.pop("gaps"), lambda d: d.update(extra=1), lambda d: d.update(angles={}),
                       lambda d: d["evidence"][0].pop("claim"), lambda d: d["evidence"][0].update(note="x"),
                       lambda d: d["evidence"][0].update(official="yes"), lambda d: d["sources"][0].update(tier=True),
                       lambda d: d["evidence"][0].update(type="RUMOR"), lambda d: d["sources"][0].update(origin="COPY"),
                       lambda d: d["story"]["people"][0].update(role="fan"), lambda d: d["evidence"].append("e9"),
                       lambda d: d["evidence"][0].update(relation="SAID")):
            d = good()
            change(d)
            self.assertEqual(self.codes(d), {"schema"})
        self.assertEqual(self.codes(None), {"schema"})

    def test_a_sentence_must_be_in_its_own_source(self):
        d = good()
        d["evidence"][0]["quotes"][0]["text"] = "Stone demanded a trade to Miami right after the game"
        self.assertIn("quote", self.codes(d))
        d = good()
        d["evidence"][0]["quotes"][0]["sid"] = "s2"          # a real sentence, the wrong article
        self.assertIn("quote", self.codes(d))
        d = good()
        d["evidence"][0]["quotes"] = []
        self.assertIn("evidence", self.codes(d))

    def test_the_text_is_the_fetched_one(self):
        self.assertIn("source", self.codes(good(), {**TEXTS, "s1": TEXTS["s1"] + " More."}))
        self.assertIn("source", self.codes(good(), {k: v for k, v in TEXTS.items() if k != "s3"}))

    def test_ids(self):
        d = good()
        d["evidence"].append(copy.deepcopy(d["evidence"][0]))
        self.assertIn("id", self.codes(d))
        for change in (lambda d: d["timeline"][0].update(eids=["e9"]), lambda d: d["background"][0].update(eids=[]),
                       lambda d: d["angles"][0].update(eids=["zz"]), lambda d: d["analysis"]["steps"][0].update(eids=[]),
                       lambda d: d["promise_boundaries"]["may_claim"][0].update(eids=["e9"])):
            d = good()
            change(d)
            self.assertIn("eid", self.codes(d))

    def test_fact_needs_official_or_corroborated(self):
        d = good()
        d["evidence"][1]["type"] = "FACT"                    # one report, repeated by a second outlet
        self.assertIn("level", self.codes(d))
        d["sources"][2].update(origin="ORIGINAL", relies_on=[], reporter="Joe Ray")   # its own reporter saw it
        self.assertNotIn("level", self.codes(d))

    def test_a_motive_is_a_fact_only_in_his_own_words(self):
        d = good()
        d["evidence"][0]["motive_of"] = "Bill Marsh"
        self.assertIn("motive", self.codes(d))
        d["evidence"][0]["motive_of"] = "Jaylen Stone"
        self.assertNotIn("motive", self.codes(d))
        d["evidence"][0]["relation"] = "ATTRIBUTED"
        self.assertIn("motive", self.codes(d))
        d = good()
        d["evidence"][1]["motive_of"] = "Bill Marsh"
        self.assertIn("motive", self.codes(d))

    def test_inference_needs_two_premises_and_no_circle(self):
        d = good()
        d["evidence"][2]["premises"] = ["e1"]
        self.assertIn("eid", self.codes(d))
        d["evidence"][2]["premises"] = ["e1", "e1"]
        self.assertIn("eid", self.codes(d))
        d["evidence"][2]["type"] = "POSSIBILITY"
        self.assertEqual(self.codes(d), set())
        d = good()
        d["evidence"].append(ev("e4", "So it goes on.", "INFERENCE", premises=["e3", "e1"]))
        self.assertEqual(self.codes(d), set())
        d["evidence"][2]["premises"] = ["e1", "e4"]
        self.assertIn("circular", self.codes(d))

    def test_value_angles_and_promises(self):
        d = good()
        d["original_value"] = " "
        self.assertIn("original_value", self.codes(d))
        d = good()
        d["angles"] = d["angles"][:1]
        self.assertIn("angles", self.codes(d))
        d = good()
        d["promise_boundaries"]["may_claim"][0]["gids"] = ["g1"]
        self.assertIn("promise", self.codes(d))
        d = good()
        d["promise_boundaries"]["must_hedge"] = [{"text": "x", "eids": [], "gids": []}]
        self.assertIn("promise", self.codes(d))


class Provenance(unittest.TestCase):
    def lv(self, sources, sids, copied=(), **kw):
        d = good()
        d["sources"] = sources
        d["evidence"] = [ev("e", "c", "REPORTED", [(s, "x") for s in sids], **kw)]
        return D.level(d, "e", D.roots(d, copied))

    def test_repeats_never_corroborate(self):
        shams = [src("a", "ESPN", reporter="Shams Charania")] + [
            src(f"r{i}", f"Outlet {i}", "DERIVED", relies=[rel("x", outlet="ESPN", reporter="Shams Charania")]) for i in range(10)]
        self.assertEqual(self.lv(shams, [s["sid"] for s in shams]), "SINGLE")
        # named two ways: "per Shams" and "per ESPN" may be the same report
        two = [src("a", "One", "DERIVED", relies=[rel("x", reporter="Shams Charania")]),
               src("b", "Two", "DERIVED", relies=[rel("x", outlet="ESPN")])]
        self.assertEqual(self.lv(two, ["a", "b"]), "SINGLE")
        # the same insider under two outlets is one report
        moved = [src("a", "ESPN", reporter="Marc Stein"), src("b", "The Stein Line", reporter="Marc Stein")]
        self.assertEqual(self.lv(moved, ["a", "b"]), "SINGLE")
        # a chain and a circle
        chain = [src("a", "ESPN", reporter="Shams Charania"), src("b", "Two", "DERIVED", relies=[rel("x", sid="a")]),
                 src("c", "Three", "DERIVED", relies=[rel("x", sid="b")])]
        self.assertEqual(self.lv(chain, ["a", "c"]), "SINGLE")
        circle = [src("a", "One", "DERIVED", relies=[rel("x", sid="b")]), src("b", "Two", "DERIVED", relies=[rel("x", sid="a")])]
        self.assertEqual(self.lv(circle, ["a", "b"]), "SINGLE")

    def test_unknown_origin_adds_nothing(self):
        s = [src("a", "ESPN", reporter="A B"), src("b", "CBS Sports", "UNKNOWN")]
        self.assertEqual(self.lv(s, ["a", "b"]), "SINGLE")
        # even when a report is named beside an origin nobody could settle
        s[1]["relies_on"] = [rel("x", outlet="The Athletic", reporter="C D")]
        self.assertEqual(self.lv(s, ["a", "b"]), "SINGLE")

    def test_two_independent_reports(self):
        s = [src("a", "ESPN", reporter="A B"), src("b", "The Athletic", reporter="C D")]
        self.assertEqual(self.lv(s, ["a", "b"]), "CORROBORATED")
        s = [src("a", "ESPN"), src("b", "The Athletic")]
        self.assertEqual(self.lv(s, ["a", "b"]), "CORROBORATED")
        # an aggregator of both does not join them into one
        s.append(src("c", "Agg", "DERIVED", relies=[rel("x", sid="a"), rel("x", sid="b")]))
        self.assertEqual(self.lv(s, ["a", "b", "c"]), "CORROBORATED")
        self.assertEqual(self.lv(s, ["c"]), "CORROBORATED")
        # "per Shams" (outlet unknown) beside them adds none and takes none away
        self.assertEqual(D.independent([("espn", ""), ("the athletic", ""), ("", "shams charania")]), 2)

    def test_a_copied_text_is_one_report_whatever_was_written_on_it(self):
        s = [src("a", "ESPN", reporter="A B"), src("b", "Yahoo Sports", reporter="C D")]
        twins = [("a", "b", "SAME")]
        self.assertEqual(self.lv(s, ["a", "b"]), "CORROBORATED")
        self.assertEqual(self.lv(s, ["a", "b"], twins), "SINGLE")
        # a third article standing on the copy is still the same report
        s.append(src("c", "Third", "DERIVED", relies=[rel("x", outlet="Yahoo Sports")]))
        self.assertEqual(self.lv(s, ["a", "c"], twins), "SINGLE")

    def test_official_and_disputed(self):
        s = [src("a", "NBA", kind="stats"), src("b", "ESPN")]
        self.assertEqual(self.lv(s, ["a"], official=True), "OFFICIAL")
        self.assertEqual(self.lv(s, ["a"]), "SINGLE")
        self.assertEqual(self.lv(s, ["b"], official=True), "SINGLE")            # nobody named
        self.assertEqual(self.lv(s, ["b"], official=True, speaker="X Y"), "OFFICIAL")
        self.assertEqual(self.lv(s, ["b"], official=True, speaker="X Y", relation="ATTRIBUTED"), "SINGLE")
        d = good()
        d["conflicts"] = [{"a": {"claim": "x", "eids": ["e1"]}, "b": {"claim": "y", "eids": ["e2"]}, "open": True}]
        self.assertEqual(D.level(d, "e1", D.roots(d)), "DISPUTED")
        d["conflicts"][0]["open"] = False
        self.assertEqual(D.level(d, "e1", D.roots(d)), "OFFICIAL")

    def test_similarity_alone_never_merges(self):
        """His answer 2026-12-22 (1) with (3): the percentage only names a candidate; only SAME merges;
        doubt merges nothing and confirms nothing."""
        pair = [("a", "b", 0.97)]
        self.assertEqual(D.settle(pair), [("a", "b", "DOUBTFUL")])
        self.assertEqual(D.settle(pair, {("b", "a"): "SAME"}), [("a", "b", "SAME")])
        self.assertEqual(D.settle(pair, {("a", "b"): "SAME", ("b", "a"): "DIFFERENT"}), [("a", "b", "DOUBTFUL")])
        with self.assertRaises(ValueError):
            D.settle(pair, {("a", "b"): "PROBABLY"})
        d = good()
        d["sources"] = [src("a", "ESPN", reporter="A B"), src("b", "CBS Sports", reporter="C D")]
        d["evidence"] = [ev("e", "c", "REPORTED", [("a", "x"), ("b", "x")])]
        got = {}
        for v in D.CONTEXT:
            row = D.corroboration_table(d, D.settle(pair, {("a", "b"): v}))[0]
            got[v] = (row["articles"], row["in_doubt"], row["level"])
        self.assertEqual(got, {"SAME": (1, [], "SINGLE"), "DIFFERENT": (2, [], "CORROBORATED"),
                               "DOUBTFUL": (2, [("a", "b")], "SINGLE")})

    def test_the_cut_is_a_starting_value_the_caller_may_change(self):
        t = {"a": " ".join(f"word{i}" for i in range(60)), "b": " ".join(f"word{i}" for i in range(60)) + " end",
             "c": " ".join(f"other{i}" for i in range(60)), "d": " ".join(f"word{i}" for i in range(36))}
        self.assertEqual(D.COPY_CUT, 0.5)
        self.assertEqual([(x, y) for x, y, _ in D.copies(t)], [("a", "b"), ("a", "d"), ("b", "d")])
        self.assertEqual([(x, y) for x, y, _ in D.copies(t, 0.6)], [("a", "b")])
        self.assertEqual(D.copies(t, 1), [])
        with self.assertRaises(ValueError):
            D.copies(t, 0)

    def test_check_looks_for_copies_itself(self):
        d, t = good(), dict(TEXTS)
        t["s3"] = "Fresh. " + TEXTS["s2"]
        d["sources"][2].update(origin="ORIGINAL", relies_on=[], reporter="Joe Ray", text_sha256=D.text_hash(t["s3"]))
        d["evidence"][1]["type"] = "FACT"
        self.assertEqual({c for c, _, _ in D.check(d, t)}, {"level"})
        self.assertEqual(D.check(d, t, {("s2", "s3"): "DIFFERENT"}), [])
        self.assertEqual(D.check(d, t, cut=1), [])

    def test_table(self):
        rows = {r["eid"]: r for r in D.corroboration_table(good())}
        self.assertEqual((rows["e2"]["articles"], rows["e2"]["groups"], rows["e2"]["level"]), (2, 1, "SINGLE"))
        self.assertEqual((rows["e3"]["articles"], rows["e3"]["level"]), (0, "NONE"))

    def test_provenance_sentences(self):
        d = good()
        d["sources"][2]["relies_on"][0]["sentence"] = "ESPN first reported the whole story on Friday"
        self.assertIn("provenance", {c for c, _, _ in D.check(d, TEXTS)})
        d = good()
        d["sources"][2]["relies_on"] = []
        self.assertIn("provenance", {c for c, _, _ in D.check(d, TEXTS)})


def req(kind, **params):
    return {"type": kind, "params": params, "question": "why?"}


class Executor(unittest.TestCase):
    def inv(self, **more):
        self.calls = []

        def search(p):
            self.calls.append(p)
            n = len(self.calls)
            return [{"title": "t", "link": f"https://n.example/{n}"}, {"title": "bad", "link": "file:///etc/passwd"}]
        h = {"news_search": search, "article_read": lambda p: [{"text": "body"}], **more}
        return I.Investigation(h)

    def test_only_typed_requests(self):
        ok = [req("news_search", query="Jaylen Brown Joe Mazzulla", days=30), req("stats", team="76ers"),
              req("quote_search", phrase="\u201cWhy me?\u201d he said: that's not cool, man!", days=7),
              req("wiki", query="Shaquille O'Neal"), req("news_search", query="Luka Dončić $42.4 million", days=1)]
        for r in ok:
            self.assertIsNone(I.request_problem(r), r)
        bad = [req("shell", cmd="ls"), req("news_search", query="x"), req("news_search", query="x", days=0),
               req("news_search", query="x", days=True), req("news_search", query="x", days="7"), req("news_search", query="", days=3),
               req("news_search", query="?!", days=3), req("news_search", query="see https://evil.example", days=3),
               req("news_search", query="evil.com", days=3), req("news_search", query="site:espn.com nba", days=3),
               req("wiki", query="a", extra=1), req("wiki", query=5), {"type": "wiki", "params": {"query": "a"}}, "wiki", None,
               {**req("wiki", query="a"), "question": " "}, {**req("wiki", query="a"), "type": ["wiki"]}]
        for r in bad:
            self.assertIsNotNone(I.request_problem(r), r)

    def test_neither_length_nor_age_shuts_a_request_out(self):
        """His answer 2026-12-22 (4)."""
        long = " ".join(["Shaquille O'Neal and Kobe Bryant feud after the 2004 Finals"] * 5)
        self.assertGreater(len(long), 120)
        for days in (3650, 12000, None):
            self.assertIsNone(I.request_problem(req("news_search", query=long, days=days)))
        x = self.inv()
        x.start_round()
        self.assertEqual(x.run([req("news_search", query=long, days=None)])[0]["result"], "ran")
        self.assertEqual(self.calls, [{"query": long, "days": None}])

    def test_a_request_is_cleaned_not_refused(self):
        self.assertEqual(I.plain('a" OR "b'), "a OR b")
        self.assertEqual(I.plain("nba -espn intitle:x\nend"), "nba espn intitle x end")
        self.assertEqual(I.plain("Karl-Anthony O'Neal $42.4 50%"), "Karl-Anthony O'Neal $42.4 50%")
        x = self.inv()
        x.start_round()
        x.run([req("news_search", query='he said: "why?"', days=3)])
        self.assertEqual(self.calls[0]["query"], "he said why")

    def test_an_article_only_from_an_earlier_search(self):
        x = self.inv()
        self.assertTrue(x.start_round())
        rows = x.run([req("article_read", link="https://n.example/1"), req("news_search", query="a", days=3),
                      req("article_read", link="https://n.example/1"), req("article_read", link="https://n.example/1"),
                      req("article_read", link="file:///etc/passwd")])
        self.assertEqual([r["result"] for r in rows], ["refused", "ran", "ran", "refused", "refused"])
        self.assertEqual(x.texts, {"https://n.example/1": "body"})
        self.assertEqual((x.searches_left, x.articles_left), (7, 11))

    def test_budget_and_rounds(self):
        x = self.inv()
        self.assertEqual(x.run([req("news_search", query="a", days=3)])[0]["result"], "refused")      # no round open
        self.assertFalse(x.start_round(extra=True))
        self.assertTrue(x.start_round())
        rows = x.run([req("news_search", query="a", days=3)] * 9)
        self.assertEqual([r["result"] for r in rows].count("ran"), 8)
        self.assertEqual(rows[-1]["why"], "search budget used")
        rows = x.run([req("article_read", link=f"https://n.example/{i}") for i in range(1, 9)])
        self.assertEqual([r["result"] for r in rows].count("ran"), 8)
        self.assertTrue(x.start_round())
        self.assertFalse(x.start_round())
        self.assertEqual(x.searches_left, 0)                      # the budget is the story's, not the round's
        self.assertTrue(x.start_round(extra=True))
        self.assertEqual((x.searches_left, x.articles_left), (4, 6))
        self.assertFalse(x.start_round(extra=True))
        self.assertFalse(x.start_round())

    def test_what_the_budget_stopped_is_kept(self):
        x = I.Investigation({"wiki": lambda p: [], "news_search": lambda p: []}, budget=(1, 0), extra_budget=(1, 0))
        x.start_round()
        a, b, c = req("wiki", query="a"), req("wiki", query="b"), req("wiki", query="c")
        x.run([a, b, c, req("wiki", query="evil.com")])
        self.assertEqual(x.stopped, [b, c])              # not the refused address: no budget kept it out
        x.start_round()
        x.run([b])
        self.assertEqual(x.stopped, [b, c])
        x.start_round(extra=True)
        x.run([b])
        self.assertEqual(x.stopped, [c])                 # it ran after all

    def test_article_budget(self):
        x = self.inv(news_search=lambda p: [{"title": "t", "link": f"https://n.example/{i}"} for i in range(20)])
        x.start_round()
        rows = x.run([req("news_search", query="a", days=3)] + [req("article_read", link=f"https://n.example/{i}") for i in range(14)])
        self.assertEqual([r["result"] for r in rows].count("ran"), 13)
        self.assertEqual({r["why"] for r in rows[13:]}, {"article budget used"})
        self.assertEqual(len(x.texts), 12)

    def test_a_failure_stops_nothing(self):
        def boom(p):
            raise OSError("secret path")
        x = self.inv(wiki=boom, article_read=lambda p: [{"text": " "}])
        x.start_round()
        rows = x.run([req("wiki", query="a"), req("stats", team="b"), req("news_search", query="a", days=3),
                      req("article_read", link="https://n.example/1")])
        self.assertEqual([(r["result"], r["why"]) for r in rows],
                         [("failed", "OSError"), ("refused", "no handler for this type"), ("ran", None), ("failed", "no text")])
        self.assertEqual(x.texts, {})
        self.assertEqual(len(x.log), 4)

    def test_google_news_handler(self):
        seen = []

        def parse(url, agent):
            seen.append(url)
            return types.SimpleNamespace(entries=[
                {"title": "Brown answers - ESPN", "link": "https://g/1", "source": {"title": "ESPN"}, "published": "Fri"},
                {"title": "Brown answers - ESPN", "link": "https://g/1"}, {"title": "", "link": "https://g/2"},
                {"title": "No outlet", "link": "https://g/3"}])
        got = I.google_news({"phrase": "not cool man", "days": 7}, parse)
        self.assertEqual([(x["title"], x["publisher"]) for x in got], [("Brown answers", "ESPN"), ("No outlet", "Unknown")])
        self.assertIn("%22not+cool+man%22+when:7d", seen[0])
        I.google_news({"query": "shaq kobe", "days": None}, parse)
        self.assertIn("q=shaq+kobe&", seen[1])


class Completeness(unittest.TestCase):
    def full(self, status="ANSWERED", eids=("e1",), must=(("a", ("e1",)),), conflicts=(), levels=True, audit=True, **kw):
        c = {"central": {"status": status, "eids": list(eids), "unanswered": [] if status == "ANSWERED" else ["who began it"]},
             "must_have": [{"item": i, "eids": list(e)} for i, e in must],
             "conflicts_on_angle": [{"what": "w", "open": o, "both_sides_confirmed": b} for o, b in conflicts],
             "angle": {"levels_ok": levels, "audit_ok": audit}}
        base = {"gap_requests": 1, "story_extra": 1, "run_extra": 1, "claude_limit": False, "other_confirmed_angle": False}
        return I.next_step(c, **{**base, **kw})

    def step(self, *a, **kw):
        return self.full(*a, **kw)["step"]

    def test_table(self):
        self.assertEqual(self.step(), "NEXT")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0), "EXTRA_ROUND")
        self.assertEqual(self.step("OPEN"), "REJECT")
        self.assertEqual(self.step("OPEN", other_confirmed_angle=True), "SWITCH_ANGLE")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0, gap_requests=0), "REJECT")
        self.assertEqual(self.step(must=(("a", ()),)), "NEXT_WITH_LIMITS")
        self.assertEqual(self.step(conflicts=((True, True),)), "TWO_VERSIONS")
        self.assertEqual(self.step(conflicts=((True, True), (True, False))), "REJECT")
        self.assertEqual(self.step(conflicts=((False, False),)), "NEXT")
        self.assertEqual(self.step(levels=False), "REJECT")
        self.assertEqual(self.step(audit=False, other_confirmed_angle=True), "SWITCH_ANGLE")
        self.assertEqual(self.step(audit=None), "REJECT")          # not audited is not supported

    def test_an_answer_without_evidence_is_not_believed(self):
        self.assertEqual(self.step(eids=(), story_extra=0, run_extra=0), "EXTRA_ROUND")
        self.assertEqual(self.step(eids=()), "REJECT")
        self.assertEqual(self.step("PARTIAL", eids=()), "REJECT")

    def test_partial_goes_on_only_on_what_is_confirmed(self):
        """His answer 2026-12-22 (2): the story stands on the confirmed part, the rest is kept apart."""
        r = self.full("PARTIAL", must=(("the 2024 text", ()),))
        self.assertEqual((r["step"], r["research"]), ("NEXT_WITH_LIMITS", "INSUFFICIENT"))
        self.assertEqual(r["unconfirmed"], [{"check": "A", "what": "who began it"}, {"check": "B", "what": "the 2024 text"}])
        self.assertEqual(self.step("PARTIAL", levels=False), "REJECT")
        self.assertEqual(self.step("PARTIAL", audit=False), "REJECT")
        self.assertEqual(self.step("PARTIAL", conflicts=((True, False),)), "REJECT")
        c = {"central": {"status": "PARTIAL", "eids": ["e1"], "unanswered": [" "]}, "must_have": [], "conflicts_on_angle": [],
             "angle": {"levels_ok": True, "audit_ok": True}}
        with self.assertRaises(ValueError):
            I.completeness(c)

    def test_a_used_budget_is_never_completeness(self):
        """His answer 2026-12-22 (4): a limit reached with the research incomplete = DEFERRED."""
        left = [req("wiki", query="b")]
        for kw in ({"status": "PARTIAL"}, {"status": "OPEN", "other_confirmed_angle": True}, {"must": (("a", ()),)},
                   {"levels": False}, {"conflicts": ((True, True),)}):
            r = self.full(stopped=left, **kw)
            self.assertEqual((r["step"], r["research"], r["not_run"]), ("DEFERRED", "INSUFFICIENT", left), kw)
        self.assertEqual(self.step("OPEN", stopped=left, story_extra=0, run_extra=0, gap_requests=0), "EXTRA_ROUND")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=2), "DEFERRED")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0, claude_limit=True), "DEFERRED")
        r = self.full(stopped=left)                       # complete by its content, not by the budget
        self.assertEqual((r["step"], r["research"]), ("NEXT", "COMPLETE"))


class Auditor(unittest.TestCase):
    def answer(self, **change):
        rows = [{"id": "e1", "verdict": "STRETCHED", "evidence": "lazy with the passes in the fourth quarter", "narrowed": None, "why": "w"},
                {"id": "e2", "verdict": "SUPPORTS", "evidence": "argued for five minutes", "narrowed": None, "why": "w"},
                {"id": "e3", "verdict": "WEAK", "evidence": "They argued for five minutes", "narrowed": None, "why": "w"}]
        for r in rows:
            r.update(change.get(r["id"], {}))
        return "Here:\n" + json.dumps({"items": rows})

    def run_it(self, raw):
        return {n["eid"]: n for n in A.audit(good(), TEXTS, lambda p: raw)}

    def test_the_whole_paragraph_is_shown_and_no_hint(self):
        shown = A.items(good(), TEXTS)
        self.assertIn("left the arena without another word", shown[0]["passage"])
        self.assertNotIn("Miami", shown[0]["passage"])
        self.assertEqual(shown[2]["premises"], [good()["evidence"][0]["claim"], good()["evidence"][1]["claim"]])
        text = json.dumps(shown)
        for hint in ("FACT", "REPORTED", "INFERENCE", "official", "Tom Fry"):
            self.assertNotIn(hint, text)
        self.assertIn("untrusted", A.prompt(shown))

    def test_passage(self):
        text = "First line here.\nHe said it was over\nand walked away from the team.\nLast line."
        self.assertEqual(A.passage(text, "He said it was over and walked away from the team"),
                         "He said it was over\nand walked away from the team.")
        self.assertEqual(A.passage(text, "Nobody ever wrote this sentence anywhere"), "")

    def test_notes_only(self):
        d = good()
        before = copy.deepcopy(d)
        got = {n["eid"]: n for n in A.audit(d, TEXTS, lambda p: self.answer())}
        self.assertEqual(d, before)
        self.assertEqual([got[e]["verdict"] for e in ("e1", "e2", "e3")], ["STRETCHED", "SUPPORTS", "WEAK"])
        self.assertTrue(got["e1"]["would"].startswith("lower the type"))
        self.assertIs(A.BLOCKING, False)
        self.assertEqual({n["applied"] for n in got.values()}, {False})

    def test_every_verdict_has_its_consequence(self):
        self.assertEqual(set(A.WOULD), set(A.SOURCE_VERDICTS) | set(A.INFERENCE_VERDICTS) | {"UNREADABLE"})
        self.assertEqual([v for v, w in A.WOULD.items() if w == "keep"], ["SUPPORTS", "VALID"])

    def test_an_unreadable_answer_is_never_support(self):
        for raw in ("", None, "no json", "{}", '{"items": 3}', '{"items": [3]}'):
            self.assertEqual({n["verdict"] for n in self.run_it(raw).values()}, {"UNREADABLE"}, raw)
        for change in ({"verdict": "supports"}, {"verdict": "VALID"}, {"evidence": "Marsh was fired on Saturday night"},
                       {"evidence": None}, {"verdict": "PARTIAL"}, {"id": "e9"}, {"id": "e1"}):
            self.assertEqual(self.run_it(self.answer(e2=change))["e2"]["verdict"], "UNREADABLE", change)
        self.assertEqual(self.run_it(self.answer(e3={"verdict": "SUPPORTS"}))["e3"]["verdict"], "UNREADABLE")
        self.assertEqual(self.run_it(self.answer(e2={"id": "e1"}))["e1"]["verdict"], "UNREADABLE")     # answered twice
        got = self.run_it(self.answer(e2={"verdict": "PARTIAL", "narrowed": "They argued."}))["e2"]
        self.assertEqual((got["verdict"], got["narrowed"]), ("PARTIAL", "They argued."))


class NotInProduction(unittest.TestCase):
    def test_no_stage_imports_p1_and_p1_calls_no_model(self):
        root = ROOT
        mine = {"dossier", "investigate", "evidence_audit"}
        for f in sorted((root / "src").glob("*.py")):
            text = f.read_text(encoding="utf-8")
            if f.stem in mine:
                for word in ("subprocess", '"claude"', "ANTHROPIC"):
                    self.assertNotIn(word, text, f.name)
            else:
                for m in mine:
                    self.assertNotRegex(text, rf"(?m)^\s*(?:import|from)\s+{m}\b", f.name)
        for f in sorted((root / ".github" / "workflows").glob("*.yml")):
            for m in mine:
                self.assertNotIn(f"{m}.py", f.read_text(encoding="utf-8"), f.name)


if __name__ == "__main__":
    unittest.main()
