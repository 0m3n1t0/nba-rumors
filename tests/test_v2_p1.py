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
    import identity as W  # noqa: E402
    import investigate as I  # noqa: E402
    import quote_diff as Q  # noqa: E402
    import script as S  # noqa: E402

TEXTS = {
    "s1": "Boston lost again on Friday.\nJaylen Stone said the coach was lazy with the passes in the fourth quarter. "
          "He then left the arena without another word.\nThe team plays Miami next.",
    "s2": "Reporter Ann Lee saw the argument herself. Stone and coach Bill Marsh argued for five minutes near the bench.",
    "s3": "According to Ann Lee of the Daily Hoop, Stone and coach Bill Marsh argued for five minutes. Fans noticed.",
}


def src(sid, publisher, origin="ORIGINAL", reporter=None, relies=(), kind="article"):
    return {"sid": sid, "url": f"https://x.example/{sid}", "publisher": publisher, "tier": 1, "date": None,
            "kind": kind, "text_sha256": D.text_hash(TEXTS.get(sid, "")), "origin": origin, "reporter": reporter,
            "relies_on": list(relies), "publisher_id": None, "reporter_id": None}


def rel(sentence, sid=None, outlet=None, reporter=None):
    return {"sid": sid, "outlet": outlet, "reporter": reporter, "sentence": sentence, "outlet_id": None, "reporter_id": None}


def ev(eid, claim, type_, quotes=(), premises=(), **kw):
    base = {"eid": eid, "claim": claim, "type": type_, "relation": None if premises else "DIRECT", "speaker": None,
            "reporter": None, "motive_of": None, "official": False,
            "quotes": [{"sid": s, "text": t} for s, t in quotes], "premises": list(premises), "date": None,
            "qualifiers": [], "speaker_id": None, "reporter_id": None, "motive_of_id": None}
    return {**base, **kw}


def ided(d, same=None, open_=()):
    """The dossier with the ids an invented answer gives: one entity per name, the names in `same` ({name: id})
    put together, the names in open_ left open."""
    same, ents = same or {}, {}
    for _, rec, f, idf, kinds in D.mentions(d):
        name = rec[f]
        i = same.get(name) or "-".join(["x"] + [str(ord(c)) for c in name])
        rec[idf] = None if name in open_ else i
        if name not in open_:
            e = ents.setdefault(i, {"id": i, "kind": kinds[0], "names": [], "why": "w", "maybe": []})
            e["names"] = sorted({*e["names"], name})
    d["entities"] = list(ents.values())
    return d


def good():
    return ided({
        "story": {"title": "Stone vs Marsh", "kind": "beef", "formats": ["short"],
                  "people": [{"name": "Jaylen Stone", "role": "player", "name_id": None},
                             {"name": "Bill Marsh", "role": "coach", "name_id": None}]},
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
        "ethics": [], "signature": {"angle": "a", "structure": "b", "emotion": "c", "thesis": "d"}})


class DossierChecks(unittest.TestCase):
    def codes(self, d, texts=TEXTS, **kw):
        if isinstance(d, dict) and not D.schema_problems(d):
            ided(d)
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
    same, open_ = {}, ()

    def lv(self, sources, sids, copied=(), **kw):
        d = good()
        d["sources"] = sources
        d["evidence"] = [ev("e", "c", "REPORTED", [(s, "x") for s in sids], **kw)]
        ided(d, self.same, self.open_)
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
        self.assertEqual(D.independent([("espn", ""), ("the-athletic", ""), ("", "shams")]), 2)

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
        d["conflicts"] = [{"a": {"claim": "x", "eids": ["e1"]}, "b": {"claim": "y", "eids": ["e2"]}, "open": True, "resolved_by": None}]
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
        ided(d)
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
        ided(d)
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


def read_as(text, *reasons, marks=()):
    """The record source_reader.py would make of this text, invented: its status follows from the reasons."""
    status = next((s for s in D.READ if D.READ_CODES[s] & set(reasons)), "NO_CUT_FOUND")
    return {"status": status, "reasons": list(reasons), "marks": list(marks), "chars": len(text or ""), "text_sha256": D.text_hash(text) if text else None,
            "read_at": "2026-12-22T20:00:00+04:00", "revision": None}


def req(kind, **params):
    return {"type": kind, "params": params, "question": "why?"}


class Executor(unittest.TestCase):
    def inv(self, **more):
        self.calls = []

        def search(p):
            self.calls.append(p)
            n = len(self.calls)
            return [{"title": "t", "link": f"https://n.example/{n}"}, {"title": "bad", "link": "file:///etc/passwd"}]
        h = {"news_search": search, "article_read": lambda p: [{"text": "body", "reading": read_as("body")}], **more}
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
        x = self.inv(wiki=boom, article_read=lambda p: [{"reading": read_as(None, "NO_TEXT")}])
        x.start_round()
        rows = x.run([req("wiki", query="a"), req("stats", team="b"), req("news_search", query="a", days=3),
                      req("article_read", link="https://n.example/1")])
        self.assertEqual([(r["result"], r["why"]) for r in rows],
                         [("failed", "OSError"), ("refused", "no handler for this type"), ("ran", None), ("failed", "NO_TEXT")])
        self.assertEqual(x.texts, {})
        self.assertEqual(len(x.log), 4)

    def test_no_text_without_the_readers_own_record(self):
        """W17: a text alone, a record of another text or a status its reasons do not give is no reading."""
        for got in ([{"text": "body"}], [{"text": "body", "reading": read_as("other")}], [{"text": "body", "reading": {**read_as("body"), "status": "UNPROVEN"}}],
                    [{"text": "body", "reading": read_as(None, "NO_ANSWER")}], [{"text": "body", "reading": read_as("body")}] * 2, [], None):
            x = self.inv(article_read=lambda p, got=got: got)
            x.start_round()
            row = x.run([req("news_search", query="a", days=3), req("article_read", link="https://n.example/1")])[1]
            self.assertEqual((row["result"], row["why"], x.texts, x.readings), ("failed", "no reading record", {}, {}))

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
    """The outcome table. Since stage 1 (2026-12-22) each row is a real dossier, read by completeness() itself; before,
    a row only told the table that a level or a conflict was so."""

    def full(self, status="ANSWERED", eids=("e1",), must=(("a", ("e1",)),), d=None, unsupported=False, **kw):
        import test_completeness as C       # it imports this module
        d = d or C.alone()
        plan = {**C.PLAN, "must_have": [{"id": i, "item": i, "why": "w"} for i, _ in must]}
        review = C.review({"status": status, "eids": list(eids), "unanswered": [] if status == "ANSWERED" else ["who began it"]},
                          must=[{"id": i, "eids": list(e), "note": ""} for i, e in must],
                          angle={"unsupported": [{"eid": "e1", "why": "less"}] if unsupported else []})
        self.assertIsNone(I.plan_problem(plan) or I.review_problem(review, plan, d))
        c = I.completeness(d, D.check(d, C.TEXTS), D.roots(d, D.settle(D.copies(C.TEXTS))), plan, review)
        return I.next_step(c, **{"gap_requests": 1, "story_extra": 1, "run_extra": 1, "claude_limit": False, **kw})

    def step(self, *a, **kw):
        return self.full(*a, **kw)["provisional_step"]

    def test_table(self):
        import test_completeness as C
        self.assertEqual(self.step(), "NEXT")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0), "EXTRA_ROUND")
        self.assertEqual(self.step("OPEN"), "REJECT")
        self.assertEqual(self.step("OPEN", d=good()), "SWITCH_ANGLE")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0, gap_requests=0), "REJECT")
        self.assertEqual(self.step(must=(("a", ()),)), "NEXT_WITH_LIMITS")
        both, mixed, settled = C.disputed(True), C.disputed(True), C.disputed()
        mixed["conflicts"].append(C.conflict(("e1",), ("e3",)))
        settled["conflicts"] = [C.conflict(open_=False, by={"eid": "e2", "why": "w"})]
        self.assertEqual(self.step(d=both), "TWO_VERSIONS")
        self.assertEqual(self.step(d=mixed), "REJECT")
        self.assertEqual(self.step(d=settled), "NEXT")
        self.assertEqual(self.step(unsupported=True), "REJECT")
        self.assertEqual(self.step(unsupported=True, d=good()), "SWITCH_ANGLE")

    def test_never_complete_without_a_validated_auditor(self):
        """P1_MEASUREMENT (2026-12-22): all four mechanical checks met is still INSUFFICIENT, and nobody executes the step."""
        r = self.full()
        self.assertEqual((r["missing"], r["semantic"], r["research"], r["reasons"], r["executable"]),
                         ([], "NOT_VALIDATED", "INSUFFICIENT", ["AUDIT_NOT_VALIDATED"], False))
        self.assertNotIn("step", r)
        self.assertEqual(self.full("PARTIAL")["reasons"], ["A", "AUDIT_NOT_VALIDATED"])

    def test_the_auditor_has_no_field_here(self):
        import test_completeness as C
        self.assertIsNone(I.review_problem(C.REVIEW, C.PLAN, good()))
        for bad in ({**C.REVIEW, "audit": "SUPPORTS"}, C.review(angle={"levels_ok": True}), C.review(angle={"audit_ok": True})):
            self.assertEqual(I.review_problem(bad, C.PLAN, good()), "UNKNOWN_FIELD")

    def test_an_answer_without_evidence_is_not_believed(self):
        self.assertEqual(self.step(eids=(), story_extra=0, run_extra=0), "EXTRA_ROUND")
        self.assertEqual(self.step(eids=()), "REJECT")
        self.assertEqual(self.step("PARTIAL", eids=()), "REJECT")

    def test_partial_goes_on_only_on_what_is_confirmed(self):
        """His answer 2026-12-22 (2): the story stands on the confirmed part, the rest is kept apart."""
        import test_completeness as C
        r = self.full("PARTIAL", must=(("the 2024 text", ()),))
        self.assertEqual((r["provisional_step"], r["research"]), ("NEXT_WITH_LIMITS", "INSUFFICIENT"))
        self.assertEqual(r["unconfirmed"], [{"check": "A", "what": "who began it"}, {"check": "B", "what": "the 2024 text"}])
        self.assertEqual(self.step("PARTIAL", unsupported=True), "REJECT")
        self.assertEqual(self.step("PARTIAL", d=C.disputed()), "REJECT")
        self.assertEqual(I.review_problem(C.review({"status": "PARTIAL", "unanswered": [" "]}), C.PLAN, good()), "BAD_ANSWER")

    def test_a_used_budget_is_never_completeness(self):
        """His answer 2026-12-22 (4): a limit reached with the research incomplete = DEFERRED."""
        import test_completeness as C
        left = [req("wiki", query="b")]
        for kw in ({"status": "PARTIAL"}, {"status": "OPEN", "d": good()}, {"must": (("a", ()),)},
                   {"unsupported": True}, {"d": C.disputed(True)}):
            r = self.full(stopped=left, **kw)
            self.assertEqual((r["provisional_step"], r["research"], r["not_run"]), ("DEFERRED", "INSUFFICIENT", left), kw)
        self.assertEqual(self.step("OPEN", stopped=left, story_extra=0, run_extra=0, gap_requests=0), "EXTRA_ROUND")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=2), "DEFERRED")
        self.assertEqual(self.step("OPEN", story_extra=0, run_extra=0, claude_limit=True), "DEFERRED")
        r = self.full(stopped=left)                       # met by its content, not by the budget
        self.assertEqual((r["provisional_step"], r["missing"]), ("NEXT", []))


def none(eid, d=None, **change):
    """The auditor's "NONE" to every difference of one claim; change: {difference id with _ for .: fields}."""
    return [{"id": x["id"], "effect": "NONE", "kinds": ["OTHER"], "why": "w", **change.get(x["id"].replace(".", "_"), {})}
            for x in D.quote_differences(d or good(), TEXTS) if x["eid"] == eid]


class Auditor(unittest.TestCase):
    def answer(self, **change):
        rows = [{"id": "e1", "verdict": "STRETCHED", "evidence": "lazy with the passes in the fourth quarter", "narrowed": None, "why": "w"},
                {"id": "e2", "verdict": "SUPPORTS", "evidence": "argued for five minutes", "narrowed": None, "why": "w",
                 "differences": none("e2")},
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
        for hint in ("FACT", "REPORTED", "INFERENCE", "official", "Tom Fry", "ATTRIBUTION", "hints"):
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
        for gone in ("BLOCKING", "settled"):
            self.assertFalse(hasattr(A, gone), gone)

    def test_every_verdict_has_its_consequence(self):
        self.assertEqual(set(A.WOULD), set(A.SOURCE_VERDICTS) | set(A.INFERENCE_VERDICTS) | {"UNREADABLE", "UNRESOLVED_DIFFERENCE"})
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


class WhoIsWho(unittest.TestCase):
    """His answer 2026-12-22, question 2: the AI says who is who, the code compares ids, doubt confirms nothing."""

    def level(self, a, b, same=None, open_=(), maybe=None):
        d = good()
        d["sources"] = [src("a", *a[:1], reporter=a[1]), src("b", *b[:1], reporter=b[1])]
        d["evidence"] = [ev("e", "c", "REPORTED", [("a", "x"), ("b", "x")])]
        ided(d, same, open_)
        for e in d["entities"]:
            if maybe and maybe[0] in e["names"]:
                e["maybe"] = [next(x["id"] for x in d["entities"] if maybe[1] in x["names"])]
        return D.level(d, "e", D.roots(d))

    def test_one_reporter_or_outlet_under_two_names_is_one_report(self):
        for a, b, same in ((("ESPN", "Shams"), ("The Pat McAfee Show", "Shams Charania"), {"Shams": "shams", "Shams Charania": "shams"}),
                           (("ESPN", None), ("ESPN.com", None), {"ESPN": "espn", "ESPN.com": "espn"}),
                           (("One", "Luka Dončić"), ("Two", "Luka Doncic"), {"Luka Dončić": "luka", "Luka Doncic": "luka"})):
            self.assertEqual(self.level(a, b, same), "SINGLE")
            self.assertEqual(self.level(a, b), "CORROBORATED")       # only the ids say so, never the letters

    def test_an_open_identity_never_confirms(self):
        a, b = ("ESPN", "Shams"), ("CBS Sports", "S. Charania")
        self.assertEqual(self.level(a, b, open_=("S. Charania",)), "SINGLE")
        self.assertEqual(self.level(("ESPN", None), ("Hoop Hub", None), open_=("Hoop Hub",)), "SINGLE")
        # two reporters for certain, but the outlet may be one and the same: still one report
        self.assertEqual(self.level(("ESPN", "Shams"), ("Hoop Hub", "Tom Fry"), open_=("Hoop Hub",)), "SINGLE")
        self.assertEqual(self.level(a, b, maybe=("Shams", "S. Charania")), "SINGLE")
        self.assertEqual(self.level(a, b, maybe=("S. Charania", "Shams")), "SINGLE")
        self.assertEqual(self.level(("ESPN", None), ("Hoop Hub", None), maybe=("ESPN", "Hoop Hub")), "SINGLE")
        self.assertEqual(self.level(a, b), "CORROBORATED")

    def test_two_ids_with_one_name_are_in_doubt(self):
        d = good()
        d["sources"] = [src("a", "One", reporter="Jalen Williams"), src("b", "Two", reporter="Jalen Williams")]
        d["evidence"] = [ev("e", "c", "REPORTED", [("a", "x"), ("b", "x")])]
        ided(d)
        twin = {**next(e for e in d["entities"] if e["names"] == ["Jalen Williams"]), "id": "other"}
        d["entities"].append(twin)
        d["sources"][1]["reporter_id"] = "other"
        self.assertEqual(D.level(d, "e", D.roots(d)), "SINGLE")

    def test_an_id_that_does_not_hold_the_name_is_open(self):
        d = good()
        d["sources"] = [src("a", "One", reporter="A B"), src("b", "Two", reporter="C D")]
        d["evidence"] = [ev("e", "c", "REPORTED", [("a", "x"), ("b", "x")])]
        ided(d)
        self.assertEqual(D.level(d, "e", D.roots(d)), "CORROBORATED")
        for wrong in ("nobody", d["sources"][0]["publisher_id"]):
            d["sources"][1]["reporter_id"] = wrong
            self.assertEqual(D.level(d, "e", D.roots(d)), "SINGLE")

    def test_check_reports_a_broken_identity(self):
        for change in (lambda d: d["sources"][0].update(reporter_id="nobody"),
                       lambda d: d["sources"][0].update(reporter_id=d["sources"][0]["publisher_id"]),
                       lambda d: next(e for e in d["entities"] if "Tom Fry" in e["names"]).update(kind="OUTLET"),
                       lambda d: next(e for e in d["entities"] if "Tom Fry" in e["names"]).update(names=["Tom F."]),
                       lambda d: d["entities"][0].update(names=[]), lambda d: d["entities"][0].update(why=" "),
                       lambda d: d["entities"][0].update(maybe=["nobody"])):
            d = good()
            change(d)
            self.assertIn("identity", {c for c, _, _ in D.check(d, TEXTS)})
        d = good()
        d["entities"].append(copy.deepcopy(d["entities"][0]))
        self.assertIn("id", {c for c, _, _ in D.check(d, TEXTS)})

    def test_a_motive_by_id(self):
        d = good()
        d["evidence"][0].update(motive_of="Stone")
        same = {"Stone": "stone", "Jaylen Stone": "stone"}
        self.assertNotIn("motive", {c for c, _, _ in D.check(ided(d, same), TEXTS)})
        self.assertIn("motive", {c for c, _, _ in D.check(ided(d), TEXTS)})
        self.assertIn("motive", {c for c, _, _ in D.check(ided(d, open_=("Stone", "Jaylen Stone")), TEXTS)})


class IdentityAnswer(unittest.TestCase):
    def ask(self, rows, known=()):
        d = good()
        before = copy.deepcopy(d)
        seen = []
        new = W.resolve(d, TEXTS, lambda p: seen.append(p) or json.dumps({"entities": rows}), known)
        self.assertEqual(d, before)
        return new, seen[0]

    def m(self, name):
        return [r["m"] for r in W.shown(good(), TEXTS) if r["name"] == name]

    def row(self, i="ann-lee", names=("Ann Lee",), **change):
        return {"id": i, "known": False, "kind": "PERSON", "mentions": [m for n in names for m in self.m(n)], "maybe": [],
                "why": "the Daily Hoop reporter", **change}

    def test_every_mention_is_asked_with_its_context(self):
        rows = W.shown(good(), TEXTS)
        self.assertEqual(len(rows), len(D.mentions(good())))
        lee = [r for r in rows if r["name"] == "Ann Lee"]
        self.assertEqual({r["stands_as"] for r in lee}, {"reporter"})
        self.assertTrue(any("saw the argument herself" in " ".join(r["near"]) for r in lee))
        self.assertIn("untrusted", W.prompt(rows))

    def test_ids_are_written_and_the_rest_stays_open(self):
        d, _ = self.ask([self.row()])
        self.assertEqual({s["reporter"]: s["reporter_id"] for s in d["sources"] if s["reporter"]}, {"Tom Fry": None, "Ann Lee": "ann-lee"})
        self.assertEqual(d["evidence"][1]["reporter_id"], "ann-lee")
        self.assertEqual(d["entities"], [{"id": "ann-lee", "kind": "PERSON", "why": "the Daily Hoop reporter", "maybe": [], "names": ["Ann Lee"]}])
        self.assertFalse({"schema", "identity", "id"} & {c for c, _, _ in D.check(d, TEXTS)})

    def test_a_wrong_answer_leaves_it_open(self):
        fry = self.row("tom-fry", ("Tom Fry",))
        for rows in ([], [self.row(kind="OUTLET")], [self.row(kind="TEAM")], [self.row(i="Ann Lee")], [self.row(why="")],
                     [self.row(known=True)], [self.row(known="no")], [self.row(mentions=["m99"])], [self.row(mentions=[])],
                     [self.row(), self.row()], [{**fry, "id": "ann-lee"}, self.row()], [self.row(), self.row("lee", mentions=self.m("Ann Lee"))],
                     [self.row(maybe=["nobody"])], [self.row(maybe=["ann-lee"])],
                     [self.row(maybe=["tom-fry"]), {**fry, "why": ""}], [3], "x"):
            d, _ = self.ask(rows)
            self.assertEqual([e for e in d["entities"] if "Ann Lee" in e["names"]], [], rows)
            self.assertIsNone(d["evidence"][1]["reporter_id"], rows)
        for raw in ("", None, "no json", "{}", '{"entities": {}}'):
            self.assertEqual(W.parse(raw, good()), ([], {}), raw)

    def test_maybe_is_kept(self):
        d, _ = self.ask([self.row(maybe=["tom-fry"]), self.row("tom-fry", ("Tom Fry",))])
        self.assertIn(frozenset(("ann-lee", "tom-fry")), D.alike(d))

    def test_a_known_person_keeps_his_id(self):
        known = [{"id": "lee-1", "kind": "PERSON", "names": ["A. Lee"]}]
        d, asked = self.ask([self.row("lee-1", known=True)], known)
        self.assertEqual(d["evidence"][1]["reporter_id"], "lee-1")
        self.assertIn("A. Lee", asked)
        for rows in ([self.row("lee-1")], [self.row("lee-2", known=True)]):         # a known id taken for a new one, and back
            self.assertIsNone(self.ask(rows, known)[0]["evidence"][1]["reporter_id"])
        self.assertIsNone(self.ask([self.row("lee-1", known=True)], [{**known[0], "kind": "OUTLET"}])[0]["evidence"][1]["reporter_id"])


LINE = "Head coach Dan Reed said on Friday that Boston will not trade Leo Park before the 2026 deadline, according to ESPN."


class QuoteDifferences(unittest.TestCase):
    """His answer 2026-12-22, question 3: every difference is shown; a high match proves nothing."""

    def diff(self, quote, text=LINE):
        return Q.compare(quote, text)["differences"]

    def test_marked_changes(self):
        for old, new, hint in (("will not trade", "will trade", "NEGATION"), ("Leo Park", "Leo Parks", "NAME"), ("Boston", "Miami", "NAME"),
                               ("2026", "2027", "DATE"), ("2026", "2027", "NUMBER"), ("Friday", "Monday", "DATE"), ("before", "after", "TIME"),
                               (", according to ESPN", "", "ATTRIBUTION"), ("said on", "joked on", "ATTRIBUTION"), ("will not", "might not", "MODALITY"),
                               ("ESPN", "CBS", "NAME")):
            quote = LINE.replace(old, new)
            got = self.diff(quote)
            self.assertEqual(len(got), 1 if new else 2, (new, got))       # a cut end: the full stop, and what was cut
            self.assertIn(hint, got[-1]["hints"], new)
            self.assertGreaterEqual(S.quote_match(quote, S._toks(LINE)), 0.85, new)      # 0.85 lets every one of them through

    def test_a_dropped_not_scores_a_full_match(self):
        quote = LINE.replace("not ", "")
        self.assertEqual(S.quote_match(quote, S._toks(LINE)), 1.0)
        self.assertEqual([(d["op"], d["source"]) for d in self.diff(quote)], [("MISSING", "not")])

    def test_unmarked_changes_are_shown_as_well(self):
        text = "The guard denied the report and the club demoted only one assistant for the row with the star in the locker room."
        for old, new in (("denied", "confirmed"), ("demoted", "promoted"), ("only ", ""), ("with", "against"), ("star", "fan")):
            quote = text.replace(old, new)
            got = self.diff(quote, text)
            self.assertEqual(len(got), 1, new)
            self.assertGreaterEqual(S.quote_match(quote, S._toks(text)), 0.85, new)
        self.assertEqual(self.diff(text.replace("denied", "confirmed"), text)[0]["hints"], [])

    def test_the_same_words_another_meaning(self):
        text = "Stone blamed Marsh for the loss and the long flight home after the game in Denver on a cold night."
        self.assertTrue(self.diff(text.replace("Stone blamed Marsh", "Marsh blamed Stone"), text))
        self.assertEqual([d["op"] for d in self.diff("Is Stone leaving Boston?", "Stone is leaving Boston.")].count("CHANGED") > 0, True)
        self.assertTrue(self.diff("He is leaving Boston.", "He is leaving Boston?"))              # a question told as a fact
        two = "Marsh said the group is fine. A fan in the third row said the coach must go now."
        self.assertTrue(self.diff("Marsh said the coach must go now.", two))                      # two sentences glued into one
        self.assertTrue(self.diff("He loves May.", "He loves may."))

    def test_a_word_for_word_piece_of_a_sentence(self):
        for text, quote, op, left in (("I never said he should be traded.", "he should be traded.", "CUT_BEFORE", "I never said"),
                                      ("If they lose again, he will ask for a trade.", "he will ask for a trade.", "CUT_BEFORE", "If they lose again,"),
                                      ("He will leave, one rival scout guessed.", "He will leave", "CUT_AFTER", "one rival scout guessed"),
                                      ("He is a star. When he plays.", "He is a star.", None, None)):
            got = self.diff(quote, "Before it.\n" + text + "\nAfter it.")
            self.assertEqual([d["op"] for d in got], [op] if op else [], text)
            if op:
                self.assertIn(left, got[0]["source"])
            self.assertTrue(Q.exact(quote, text))

    def test_nothing_differs(self):
        for quote, text in ((LINE, LINE), ("He said: \u201cthat\u2019s it.\u201d", "He said:  \"that's it.\""),
                            ("One here. Two there.", "Zero.  One here.\nTwo there. Three.")):
            self.assertEqual(self.diff(quote, text), [], quote)

    def test_several_places_and_nowhere(self):
        got = Q.compare("He is out.", "He is out. Then a doctor came. He is out.")
        self.assertEqual((got["places"], [d["op"] for d in got["differences"]]), (2, ["SEVERAL_PLACES"]))
        self.assertEqual(self.diff("May is out.", "It may is out. May is out."), [])      # the place that fits best
        self.assertEqual(self.diff("He is out.", "He isn't out.")[0]["hints"], ["NEGATION"])
        self.assertTrue(self.diff("He is out.", ""))
        self.assertFalse(Q.exact("", LINE))
        self.assertFalse(Q.exact(LINE.replace("not ", ""), LINE))

    def test_every_single_dropped_or_changed_word_is_found(self):
        words = LINE.split(" ")
        for i, w in enumerate(words):
            self.assertTrue(self.diff(" ".join(words[:i] + words[i + 1:])), w)
            self.assertTrue(self.diff(" ".join(words[:i] + ["zzz"] + words[i + 1:])), w)

    def test_a_difference_stays_an_open_question(self):
        """Nobody's answer takes it off the list (P1_MEASUREMENT): check() has no way to be told one."""
        d = good()
        d["evidence"][0]["quotes"][0]["text"] = "Jaylen Stone said the coach was not lazy with the passes in the fourth quarter"
        self.assertNotIn("quote", {c for c, _, _ in D.check(d, TEXTS)})          # 0.85 finds the place
        self.assertIn("e1.1.1", [x["id"] for x in D.quote_differences(d, TEXTS)])   # and proves nothing
        with self.assertRaises(TypeError):
            D.check(d, TEXTS, settled={"e1.1.1"})

    def test_a_provenance_sentence_is_word_for_word(self):
        d = good()
        d["sources"][2]["relies_on"][0]["sentence"] = "Not according to Ann Lee of the Daily Hoop"
        self.assertIn("provenance", {c for c, _, _ in D.check(d, TEXTS)})


class DifferencesInTheAudit(unittest.TestCase):
    TEXT = {**TEXTS, "s2": "Reporter Ann Lee was there. Stone did not argue with coach Bill Marsh for five minutes near the bench."}

    def dossier(self):
        d = good()
        d["sources"][1]["text_sha256"] = D.text_hash(self.TEXT["s2"])
        d["evidence"][1].update(claim="Stone argued with Marsh.", quotes=[
            {"sid": "s2", "text": "Stone did argue with coach Bill Marsh for five minutes near the bench."}])
        return d

    def verdict(self, differences, verdict="SUPPORTS", evidence="Stone did not argue with coach Bill Marsh"):
        raw = json.dumps({"items": [{"id": "e2", "verdict": verdict, "evidence": evidence, "narrowed": None, "why": "w",
                                     "differences": differences}]})
        return {n["eid"]: n for n in A.audit(self.dossier(), self.TEXT, lambda p: raw)}["e2"]

    def test_supports_only_when_every_difference_is_settled(self):
        ok = {"id": "e2.1.1", "effect": "NONE", "kinds": ["NEGATION"], "why": "w"}
        self.assertEqual(self.verdict([ok])["verdict"], "SUPPORTS")
        for bad in (None, [], [{**ok, "effect": "CHANGES"}], [{**ok, "effect": "UNCLEAR"}], [ok, ok], [ok, {**ok, "effect": "CHANGES"}],
                    [{**ok, "id": "e2.1.2"}], [{**ok, "kinds": []}], [{**ok, "kinds": ["SMALL"]}], [{**ok, "why": " "}], [3], "x"):
            n = self.verdict(bad)
            self.assertEqual(n["verdict"], "UNRESOLVED_DIFFERENCE", bad)
            self.assertIn("not counted as SUPPORTS", n["would"])

    def test_another_verdict_stays_what_it_is(self):
        self.assertEqual(self.verdict([], "NOT_SUPPORTED")["verdict"], "NOT_SUPPORTED")

    def test_supports_needs_its_own_evidence_word_for_word(self):
        ok = [{"id": "e2.1.1", "effect": "NONE", "kinds": ["NEGATION"], "why": "w"}]
        self.assertEqual(self.verdict(ok, evidence="Stone did argue with coach Bill Marsh")["verdict"], "UNRESOLVED_DIFFERENCE")
        self.assertEqual(self.verdict(ok, "NOT_SUPPORTED", "Stone did argue with coach Bill Marsh")["verdict"], "NOT_SUPPORTED")

    def test_the_auditor_sees_the_difference_and_no_hint(self):
        row = next(x for x in A.items(self.dossier(), self.TEXT) if x["id"] == "e2")
        self.assertEqual(row["differences"], [{"id": "e2.1.1", "op": "MISSING", "quote": "", "source": "not"}])
        self.assertIn("did not argue", row["passage"])

    def test_a_harmless_word_the_code_marked_is_shown_to_the_reader(self):
        n = self.verdict([{"id": "e2.1.1", "effect": "NONE", "kinds": ["OTHER"], "why": "w"}])
        self.assertEqual([(x["hints"], x["look"]) for x in n["differences"]], [(["NEGATION"], True)])


class NotInProduction(unittest.TestCase):
    def test_no_stage_imports_p1_and_p1_calls_no_model(self):
        root = ROOT
        mine = {"dossier", "investigate", "evidence_audit", "identity", "quote_diff", "measure", "audit_worker", "source_reader", "page_worker", "robots"}
        for f in sorted((root / "src").glob("*.py")):
            text = f.read_text(encoding="utf-8")
            if f.stem in mine:
                # measure.py names the paid keys it refuses, and starts git and the auditor's process: test_measure.py
                # page_worker.py starts one process: itself, with the same Python and without a key
                for word in ('"claude"',) if f.stem == "measure" else ('"claude"', "ANTHROPIC") if f.stem == "page_worker" else ("subprocess", '"claude"', "ANTHROPIC"):
                    self.assertNotIn(word, text, f.name)
                if f.stem == "page_worker":
                    import ast
                    starts = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Call) and ast.unparse(n.func).startswith(("subprocess.", "os.system", "os.exec", "os.spawn", "os.popen", "os.posix_spawn"))]
                    self.assertEqual([ast.unparse(n.args[0]) for n in starts],
                                     ["[sys.executable, '-X', 'utf8', os.path.abspath(__file__), str(self.room + 2 * 2 ** 30)]"])
            else:
                for m in mine:
                    self.assertNotRegex(text, rf"(?m)^\s*(?:import|from)\s+{m}\b", f.name)
        for f in sorted((root / ".github" / "workflows").glob("*.yml")):
            for m in mine:
                self.assertNotIn(f"{m}.py", f.read_text(encoding="utf-8"), f.name)


if __name__ == "__main__":
    unittest.main()
