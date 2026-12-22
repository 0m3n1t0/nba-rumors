"""D124, the research AI, stage 1 (his decisions 2026-12-22): the code no longer takes on trust what it can check in
the dossier itself. T1-T17 of docs/P1_RESEARCH_AI.md (T6, the sealed plan, is in test_measure.py: it needs a series).
Invented answers only: they prove that the rules hold, never that an AI judges right."""
import contextlib
import copy
import io
import json
import sys
import unittest
from pathlib import Path

import clean_env  # noqa: F401  (before any module of src/)
import test_v2_p1 as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
with contextlib.redirect_stdout(io.StringIO()):
    import dossier as D  # noqa: E402
    import investigate as I  # noqa: E402
    import measure as M  # noqa: E402

PLAN = {"central_question": "Why did Stone turn on his coach?", "questions": [{"id": "q1", "question": "What did he say?", "why": "w"}],
        "must_have": [{"id": "m1", "item": "what was said", "why": "w"}], "requests": []}
REVIEW = {"central": {"status": "ANSWERED", "eids": ["e1"], "unanswered": []}, "must_have": [{"id": "m1", "eids": ["e1"], "note": ""}],
          "conflicts": [], "omitted": [], "angle": {"index": 0, "why": "w", "unsupported": []}, "requests": []}
SPENT = {"gap_requests": 0, "story_extra": 1, "run_extra": 1, "claude_limit": False, "stopped": []}
TEXTS = {**T.TEXTS, "s4": "Our own Joe Ray stood by the bench. He watched Stone and Marsh argue for five long minutes before the horn."}
FALSE = "Stone demanded a trade to Miami right after the game"


def readings(d, read=None):
    out = {}
    for s in d["sources"]:
        r = T.read_as(TEXTS.get(s["sid"], "-"), *(read or {}).get(s["sid"], ()))
        out[s["sid"]] = {**r, "text_sha256": s["text_sha256"]}              # the reader read what the dossier names
    return out


def review(central=None, must=None, angle=None, **kw):
    r = copy.deepcopy(REVIEW)
    r["central"].update(central or {})
    r["angle"].update(angle or {})
    if must is not None:
        r["must_have"] = must
    return {**r, **kw}


def plan(must=("m1",)):
    return {**copy.deepcopy(PLAN), "must_have": [{"id": m, "item": f"item {m}", "why": "w"} for m in must]}


def omitted(touches):
    return {"source": "s1", "sentence": "He then left the arena without another word.", "why": "it changes the end", "touches": touches}


def alone(d=None):
    """The same dossier with no second angle to go to: the other one stands on a sentence nobody wrote."""
    d = d or T.good()
    d["evidence"].append(T.ev("e9", "He wants out.", "REPORTED", [("s1", FALSE)]))
    d["angles"][1]["eids"] = ["e9"]
    return T.ided(d)


def conflict(a=("e1",), b=("e2",), open_=True, by=None):
    return {"a": {"claim": "x", "eids": list(a)}, "b": {"claim": "y", "eids": list(b)}, "open": open_, "resolved_by": by}


def disputed(second_report=False):
    """Two versions, e1 (his own words) against e2 (one report, or two independent ones)."""
    d = T.good()
    d["evidence"][0]["type"] = "REPORTED"
    if second_report:
        d["sources"].append({**T.src("s4", "Miami Times", reporter="Joe Ray"), "text_sha256": D.text_hash(TEXTS["s4"])})
        d["evidence"][1]["quotes"].append({"sid": "s4", "text": "He watched Stone and Marsh argue for five long minutes before the horn"})
    d["conflicts"] = [conflict()]
    return T.ided(d)


class Trust(unittest.TestCase):
    maxDiff = None

    def run_(self, d=None, r=None, p=None, read=None, **spent):
        """read = {sid: reasons}: how a source was read; without it no sign of a cut was found."""
        d = d or T.good()
        return M.core_result(d, TEXTS, readings(d, read), p or PLAN, r or REVIEW, {**SPENT, **spent})

    def met(self, *a, **kw):
        return "".join(k for k, ok in self.run_(*a, **kw)["completeness"].items() if ok)

    def test_the_sound_story_meets_all_four(self):
        """The neighbour of every case below: without it a check that refuses everything would pass them all."""
        r = self.run_()
        self.assertEqual((self.met(), r["provisional_step"], r["unmet"], r["mechanical"]), ("ABCD", "NEXT", {}, []))

    def test_t1_an_answer_on_a_claim_that_does_not_exist(self):
        for eids in (["zzz"], ["e1", "zzz"]):
            r = self.run_(r=review({"eids": eids}))
            self.assertFalse(r["completeness"]["A"], eids)
            self.assertEqual(r["unmet"], {"A": ["UNKNOWN_CLAIM"]})
        self.assertFalse(self.run_(r=review({"eids": []}))["completeness"]["A"])
        self.assertEqual(self.run_(r=review({"status": "OPEN"}))["unmet"], {"A": ["NOT_ANSWERED"]})        # a real claim, no answer

    def test_t2_a_partial_answer_on_nothing_is_no_answer(self):
        some = {"status": "PARTIAL", "unanswered": ["who began it"]}
        self.assertEqual(self.run_(alone(), review({**some, "eids": ["zzz"]}))["provisional_step"], "REJECT")
        self.assertEqual(self.run_(alone(), review({**some, "eids": ["e9"]}))["provisional_step"], "REJECT")       # it exists, broken
        self.assertEqual(self.run_(alone(), review({**some, "eids": ["e1"]}))["provisional_step"], "NEXT_WITH_LIMITS")

    def test_t3_context_on_a_claim_that_does_not_exist(self):
        for eids in (["nope"], ["e1", "nope"]):
            r = self.run_(r=review(must=[{"id": "m1", "eids": eids, "note": ""}]))
            self.assertEqual((r["completeness"]["B"], r["unmet"]), (False, {"B": ["UNKNOWN_CLAIM"]}))
        r = self.run_(r=review(must=[{"id": "m1", "eids": [], "note": ""}]))
        self.assertEqual((r["completeness"]["B"], r["unconfirmed"]), (False, [{"check": "B", "what": "what was said"}]))

    def test_t4_an_empty_list_of_context_meets_nothing(self):
        r = self.run_(p=plan(()), r=review(must=[]))
        self.assertEqual((r["completeness"]["B"], r["unmet"]), (False, {"B": ["MUST_HAVE_EMPTY"]}))

    def test_t5_the_review_cannot_drop_or_invent_a_sealed_point(self):
        r = self.run_(p=plan(("m1", "m2")))
        self.assertEqual((r["completeness"]["B"], r["unmet"], r["unconfirmed"]),
                         (False, {"B": ["MUST_HAVE_UNMET"]}, [{"check": "B", "what": "item m2"}]))
        one = {"id": "m1", "eids": ["e1"], "note": ""}
        for must in ([one, {**one, "id": "m7"}], [one, one]):
            with self.assertRaises(M.Stop) as got:
                self.run_(r=review(must=must))
            self.assertEqual(got.exception.args, ("BAD_ANSWER",))

    def test_t7_an_open_conflict_of_the_dossier_counts_though_the_review_is_silent(self):
        d = T.good()
        d["evidence"][0]["type"] = d["evidence"][1]["type"] = "REPORTED"
        direct, by_premise, beside = (copy.deepcopy(d) for _ in range(3))
        direct["conflicts"] = [conflict()]
        by_premise["conflicts"], by_premise["angles"][0]["eids"] = [conflict(("e2",), ("e2",))], ["e3"]      # e3 stands on e2
        beside["conflicts"] = [conflict(("e2",), ("e2",))]
        for x in (direct, by_premise):
            r = self.run_(x)
            self.assertEqual((r["completeness"]["C"], r["unmet"]), (False, {"C": ["CONFLICT_OPEN"]}))
        self.assertEqual(self.met(beside), "ABCD")

    def test_t7_a_conflict_that_names_no_real_claim_is_not_waved_through(self):
        d = T.good()
        d["conflicts"] = [conflict(("zzz",), ("e2",))]
        self.assertFalse(self.run_(d)["completeness"]["C"])

    def test_t8_two_versions_only_when_the_code_finds_both_confirmed(self):
        self.assertEqual(self.run_(disputed())["provisional_step"], "REJECT")                     # e2: one report told twice
        r = self.run_(disputed(True))
        self.assertEqual((r["provisional_step"], r["completeness"]["C"], r["completeness"]["D"]), ("TWO_VERSIONS", False, True))
        self.assertEqual({c["eid"]: c["level"] for c in r["claims"]}["e1"], "DISPUTED")           # the level itself stays as it was
        d = disputed(True)
        d["conflicts"].append(conflict(("e1",), ("e3",)))                                         # a second one, not confirmed
        self.assertEqual(self.run_(d)["provisional_step"], "REJECT")
        d = disputed(True)
        d["conflicts"][0]["b"]["eids"] = []
        self.assertEqual(self.run_(d)["provisional_step"], "REJECT")

    def test_t8_without_a_conflict_there_are_no_two_versions(self):
        d = T.good()
        c = I.completeness(d, D.check(d, TEXTS), D.roots(d), PLAN, REVIEW)
        self.assertEqual((c["met"]["C"], c["two_versions"]), (True, False))

    def test_t8_a_broken_claim_confirms_no_side(self):
        d = disputed(True)
        d["evidence"][1]["quotes"].append({"sid": "s2", "text": FALSE})
        self.assertEqual(self.run_(d)["provisional_step"], "REJECT")

    def test_t9_what_only_the_review_found_makes_no_two_versions(self):
        found = {"what": "who began it", "a": "s1", "b": "s2", "why": "w"}
        for r, why in ((review(omitted=[omitted("C")]), "OMITTED_FACT"), (review(conflicts=[found]), "CONFLICT_NOT_IN_DOSSIER")):
            got = self.run_(r=r)
            self.assertEqual((got["completeness"]["C"], got["unmet"], got["provisional_step"]), (False, {"C": [why]}, "REJECT"))
            self.assertEqual(self.run_(disputed(True), r)["provisional_step"], "REJECT")          # nor does it hide behind a real one

    def test_t10_a_settled_conflict_names_what_settled_it(self):
        d = T.good()
        d["evidence"][0]["type"] = "REPORTED"
        for by in (None, {"eid": "zzz", "why": "w"}, {"eid": "e2", "why": " "}):
            d["conflicts"] = [conflict(open_=False, by=by)]
            r = self.run_(d)
            self.assertEqual((r["completeness"]["C"], r["unmet"]), (False, {"C": ["CONFLICT_UNEXPLAINED"]}), by)
            self.assertTrue(r["mechanical"])
        d["conflicts"] = [conflict(open_=False, by={"eid": "e2", "why": "the later report corrects it"})]
        self.assertEqual((self.met(d), self.run_(d)["mechanical"]), ("ABCD", []))
        d["conflicts"] = [conflict(open_=True, by={"eid": "e2", "why": "w"})]
        r = self.run_(d)
        self.assertEqual((r["completeness"]["C"], [x[0] for x in r["mechanical"]]), (False, ["conflict"]))

    def test_t10_a_broken_claim_settles_nothing(self):
        d = alone()
        d["conflicts"] = [conflict(open_=False, by={"eid": "e9", "why": "w"})]
        self.assertFalse(self.run_(d)["completeness"]["C"])

    def test_t11_a_sentence_nobody_wrote_supports_nothing(self):
        d = T.good()
        d["evidence"][0]["quotes"][0]["text"] = FALSE
        r = self.run_(d)
        self.assertEqual({k: r["completeness"][k] for k in "ABD"}, dict.fromkeys("ABD", False))
        self.assertEqual(r["unmet"], {k: ["BROKEN_CLAIM"] for k in "ABD"})
        self.assertNotIn(r["provisional_step"], ("NEXT", "NEXT_WITH_LIMITS"))
        d = T.good()                                                                              # the neighbour: one word differs
        d["evidence"][0]["quotes"][0]["text"] = "Jaylen Stone said the coach was lazy with the ball in the fourth quarter"
        r = self.run_(d)
        self.assertEqual((self.met(d), r["mechanical"]), ("ABCD", []))
        self.assertIn("ball", [x["quote"] for x in r["open_questions"]])
        self.assertIn(("passes", "ball"), [(x["source"], x["quote"]) for x in D.quote_differences(d, TEXTS)])
        self.assertNotIn("passes", json.dumps(r["open_questions"]))                               # the source's words stay out of git

    def test_t12_a_broken_premise_or_source_takes_all_that_stands_on_it(self):
        d = T.good()
        d["evidence"][1]["quotes"][0]["text"] = FALSE
        r = self.run_(d, review({"eids": ["e3"]}))                                                # e3 stands on e1 and e2
        self.assertEqual(r["unmet"], {"A": ["BROKEN_CLAIM"]})
        d = T.good()
        d["sources"][0]["text_sha256"] = "0" * 64
        self.assertEqual(D.usable(d, D.check(d, TEXTS)), {"e2"})
        self.assertEqual(self.run_(d)["unmet"], {k: ["BROKEN_CLAIM"] for k in "ABD"})
        d = T.good()                                       # s3 only repeats s2: a changed s2 leaves nothing under s3 either
        d["evidence"][1]["quotes"] = [d["evidence"][1]["quotes"][1]]
        d["sources"][2]["relies_on"][0].update(sid="s2")
        self.assertEqual(D.usable(d, D.check(d, TEXTS)), {"e1", "e2", "e3"})
        d["sources"][1]["text_sha256"] = "0" * 64
        self.assertEqual(D.usable(d, D.check(d, TEXTS)), {"e1"})

    def test_t12_a_claim_of_two_faces_or_a_level_it_has_not(self):
        d = T.good()
        d["evidence"].append(copy.deepcopy(d["evidence"][0]))                                     # two claims with one id
        self.assertNotIn("e1", D.usable(d, D.check(d, TEXTS)))
        d = T.good()
        d["sources"].append(copy.deepcopy(d["sources"][0]))                                       # two sources with one id
        self.assertEqual(D.usable(d, D.check(d, TEXTS)), {"e2"})
        d = T.good()
        d["evidence"][1]["type"] = "FACT"                                                         # one report told as a fact
        self.assertEqual(D.usable(d, D.check(d, TEXTS)), {"e1"})

    def test_t13_another_angle_is_found_never_told(self):
        lost = review({"status": "OPEN", "eids": [], "unanswered": ["why"]})
        with self.assertRaises(M.Stop) as got:
            self.run_(alone(), lost, other_confirmed_angle=True)
        self.assertEqual(got.exception.args, ("UNKNOWN_FIELD",))
        self.assertEqual(self.run_(alone(), lost)["provisional_step"], "REJECT")
        self.assertEqual(self.run_(r=lost)["provisional_step"], "SWITCH_ANGLE")
        d = T.good()                                                                              # the other one is in an open conflict
        d["evidence"][1]["type"], d["conflicts"] = "REPORTED", [conflict(("e2",), ("e2",))]
        self.assertEqual(self.run_(d, lost)["provisional_step"], "REJECT")
        d = T.good()
        d["evidence"][1]["type"] = "FACT"                                                         # or a fact without its level
        self.assertEqual(self.run_(d, lost)["provisional_step"], "REJECT")

    def test_t13_a_claim_the_review_took_down_carries_no_other_angle(self):
        """His rule 3: the gap found stays open for every angle that stands on the same claim."""
        d = T.good()
        d["angles"][1]["eids"] = ["e3"]                                                           # e3 stands on e1
        self.assertEqual(self.run_(d, review(angle={"unsupported": [{"eid": "e1", "why": "w"}]}))["provisional_step"], "REJECT")

    def test_t14_every_gap_the_review_finds_keeps_its_check_open(self):
        r = self.run_(alone(), review(angle={"unsupported": [{"eid": "e1", "why": "the source says less"}]}))
        self.assertEqual((r["completeness"]["D"], r["unmet"], r["provisional_step"]), (False, {"D": ["UNSUPPORTED"]}, "REJECT"))
        self.assertIn({"check": "D", "what": "the source says less"}, r["unconfirmed"])
        for k in "ABCD":
            r = self.run_(r=review(omitted=[omitted(k)]))
            self.assertEqual((r["missing"], r["unmet"]), ([k], {k: ["OMITTED_FACT"]}))
            self.assertNotEqual(r["provisional_step"], "NEXT")
            self.assertIn({"check": k, "what": "it changes the end"}, r["unconfirmed"])

    def test_t14_answered_with_a_part_left_open_is_not_answered(self):
        r = self.run_(r=review({"unanswered": ["who began it"]}))
        self.assertEqual((r["unmet"], r["provisional_step"]), ({"A": ["NOT_ANSWERED"]}, "NEXT_WITH_LIMITS"))

    def test_t14_none_is_only_listed_and_proves_nothing(self):
        r = self.run_(r=review(omitted=[omitted("NONE")]))
        self.assertEqual((r["missing"], r["unconfirmed"]), ([], [{"check": "NONE", "what": "it changes the end"}]))
        self.assertEqual((r["research"], r["semantic"], r["reasons"]), ("INSUFFICIENT", "NOT_VALIDATED", ["AUDIT_NOT_VALIDATED"]))
        broken = review({"eids": ["zzz"]}, must=[{"id": "m1", "eids": [], "note": ""}], omitted=[omitted("NONE")])
        self.assertEqual(self.run_(r=broken)["missing"], ["A", "B"])

    def test_t15_a_good_word_of_the_review_changes_nothing(self):
        d = T.good()
        d["evidence"][0]["quotes"][0]["text"] = FALSE
        kind = review(must=[{"id": "m1", "eids": ["e1"], "note": "complete, confirmed, verified"}], angle={"why": "fully supported"})
        self.assertEqual(self.run_(d, kind)["completeness"], self.run_(d)["completeness"])
        self.assertEqual(self.run_(d, kind)["missing"], ["A", "B", "D"])
        for r in ({**REVIEW, "complete": True}, review(angle={"supported": True}), review({"confirmed": True})):
            with self.assertRaises(M.Stop) as got:
                self.run_(d, r)
            self.assertEqual(got.exception.args, ("UNKNOWN_FIELD",))

    def test_t16_all_met_is_still_insufficient(self):
        r = self.run_()
        self.assertEqual((r["missing"], r["research"], r["reasons"], r["executable"]), ([], "INSUFFICIENT", ["AUDIT_NOT_VALIDATED"], False))

    def test_t17_the_reported_cases_as_they_were(self):
        """The inputs that showed the gaps on 827a31d, each with what it must give now."""
        reported = [T.good() for _ in range(3)]
        reported[0]["conflicts"] = [conflict()]
        reported[1]["evidence"][0]["quotes"][0]["text"] = FALSE
        reported[2]["evidence"][0]["type"], reported[2]["conflicts"] = "REPORTED", [conflict(open_=False)]
        lost = {"status": "OPEN", "eids": [], "unanswered": ["why"]}
        for name, d, p, r, missing, step in (
                ("an unknown claim, no context", None, plan(()), review({"eids": ["zzz"]}, must=[]), "AB", "SWITCH_ANGLE"),
                ("context on an unknown claim", None, None, review(must=[{"id": "m1", "eids": ["nope"], "note": ""}]), "B", "NEXT_WITH_LIMITS"),
                ("an open conflict nobody named", reported[0], None, None, "ABCD", "REJECT"),     # a disputed FACT is broken too
                ("both sides only told", disputed(), None, None, "C", "REJECT"),
                ("a sentence nobody wrote", reported[1], None, None, "ABD", "SWITCH_ANGLE"),
                ("partial on an unknown claim", alone(), None, review({**lost, "status": "PARTIAL", "eids": ["zzz"]}), "A", "REJECT"),
                ("another angle only told", alone(), None, review(lost), "A", "REJECT"),
                ("closed without a reason", reported[2], None, None, "C", "REJECT")):
            got = self.run_(d, r, p)
            self.assertEqual(("".join(got["missing"]), got["provisional_step"]), (missing, step), name)


class Forms(unittest.TestCase):
    def test_the_plan(self):
        self.assertIsNone(I.plan_problem(PLAN))
        self.assertIsNone(I.plan_problem(plan(())))                                               # allowed, and B is then unmet
        q = PLAN["questions"][0]
        for bad in (None, [], {**PLAN, "extra": 1}, {k: v for k, v in PLAN.items() if k != "requests"}, {**PLAN, "central_question": " "},
                    {**PLAN, "questions": []}, {**PLAN, "questions": [q, q]}, {**PLAN, "questions": [{**q, "why": ""}]},
                    {**PLAN, "must_have": [{"id": "m1", "item": "a"}]}, {**PLAN, "must_have": PLAN["must_have"] * 2},
                    {**PLAN, "must_have": [{"id": " ", "item": "a", "why": "w"}]}, {**PLAN, "must_have": "m1"}, {**PLAN, "requests": {}}):
            self.assertIsNotNone(I.plan_problem(bad), bad)

    def test_the_review(self):
        d = T.good()
        self.assertIsNone(I.review_problem(REVIEW, PLAN, d))
        gap = omitted("A")
        for bad, why in ((None, "BAD_ANSWER"), ({**REVIEW, "extra": 1}, "UNKNOWN_FIELD"), ({k: v for k, v in REVIEW.items() if k != "omitted"}, "BAD_ANSWER"),
                         (review({"status": "DONE"}), "BAD_ANSWER"), (review({"status": "PARTIAL", "unanswered": [" "]}), "BAD_ANSWER"),
                         (review({"eids": "e1"}), "BAD_ANSWER"), (review({"eids": [1]}), "BAD_ANSWER"), (review(angle={"index": 2}), "BAD_ANSWER"),
                         (review(angle={"index": True}), "BAD_ANSWER"), (review(angle={"index": -1}), "BAD_ANSWER"),
                         (review(angle={"unsupported": [{"eid": "e1"}]}), "BAD_ANSWER"), (review(angle={"unsupported": [{"eid": "e1", "why": "w", "x": 1}]}), "UNKNOWN_FIELD"),
                         (review(omitted=[{**gap, "touches": "E"}]), "BAD_ANSWER"), (review(omitted=[{**gap, "touches": None}]), "BAD_ANSWER"),
                         (review(omitted=[{**gap, "why": " "}]), "BAD_ANSWER"), (review(omitted=[{**gap, "level": "x"}]), "UNKNOWN_FIELD"),
                         (review(conflicts=[{"what": "x"}]), "BAD_ANSWER"), (review(requests=None), "BAD_ANSWER"), (review(must="m1"), "BAD_ANSWER")):
            self.assertEqual(I.review_problem(bad, PLAN, d), why, bad)

    def test_the_dossier_keeps_what_settled_a_conflict(self):
        d = T.good()
        for by in ("e2", {"eid": "e2"}, {"eid": "e2", "why": "w", "x": 1}, {"eid": None, "why": "w"}):
            d["conflicts"] = [conflict(open_=False, by=by)]
            self.assertEqual({c for c, _, _ in D.check(d, TEXTS)}, {"schema"}, by)
        d["conflicts"] = [{k: v for k, v in conflict().items() if k != "resolved_by"}]
        self.assertEqual({c for c, _, _ in D.check(d, TEXTS)}, {"schema"})


class HowItWasRead(unittest.TestCase):
    """Stage 2, W30-W32: a PARTIAL source carries nothing, an UNPROVEN one counts with its mark and proves no wholeness."""
    run_ = Trust.run_
    LOCK, OPEN_END = ("PUBLISHER_SAYS_LOCKED",), ("TRANSFER_END_UNPROVEN",)

    def levels(self, r):
        return {c["eid"]: c["level"] for c in r["claims"]}

    def two(self):
        """e2 stands on two independent reports, s2 and s4, and is told as a FACT."""
        d = disputed(True)
        d["conflicts"] = []
        d["evidence"][1]["type"] = "FACT"
        return T.ided(d)

    def test_w30_a_partial_source_is_no_second_confirmation(self):
        r = self.run_(self.two(), review({"eids": ["e2"]}))
        self.assertEqual((self.levels(r)["e2"], r["mechanical"], r["completeness"]["A"], r["source_limits"]), ("CORROBORATED", [], True, []))
        for sid in ("s2", "s4"):                                                   # s2's report stays in s3, which repeats it
            r = self.run_(self.two(), review({"eids": ["e2"]}), read={sid: self.LOCK})
            self.assertEqual((self.levels(r)["e2"], r["completeness"]["A"]), ("SINGLE" if sid == "s4" else "CORROBORATED", sid == "s2"), sid)
            self.assertEqual(r["source_limits"], [{"sid": sid, "code": "SOURCE_PARTIAL"}])
        r = self.run_(self.two(), review({"eids": ["e2"]}), read={"s2": self.LOCK, "s3": ("BODY_END_MISSING",)})
        self.assertEqual((self.levels(r)["e2"], r["unmet"]["A"]), ("SINGLE", ["BROKEN_CLAIM"]))       # told as a FACT, one report left

    def test_w30_a_claim_with_a_partial_source_alone_stands_on_nothing(self):
        r = self.run_(read={"s1": self.LOCK})                                      # even his own words, even OFFICIAL
        self.assertEqual((self.levels(r)["e1"], r["unmet"]["A"], r["unmet"]["B"], r["unmet"]["D"]), ("NONE", ["BROKEN_CLAIM"], ["BROKEN_CLAIM"], ["BROKEN_CLAIM"]))
        self.assertEqual(r["provisional_step"], "SWITCH_ANGLE")                     # e2 is untouched
        d = T.good()
        d["evidence"][1]["quotes"] = [{"sid": "s2", "text": "Stone and coach Bill Marsh argued for five minutes near the bench"}]
        r = self.run_(d, review(angle={"index": 1}), read={"s2": self.LOCK})
        self.assertEqual((self.levels(r)["e2"], r["completeness"]["D"]), ("NONE", False))
        d["angles"][1]["eids"] = ["e3"]                                            # and what is concluded from it falls too
        self.assertFalse(self.run_(d, review(angle={"index": 1}), read={"s2": self.LOCK})["completeness"]["D"])

    def test_w30_a_false_quote_stays_false_beside_a_partial_source(self):
        d = T.good()
        d["evidence"][0]["quotes"].append({"sid": "s2", "text": FALSE})
        r = self.run_(d, read={"s2": self.LOCK})
        self.assertIn(["quote", "evidence e1", "the sentence is not in s2"], r["mechanical"])
        self.assertFalse(r["completeness"]["A"])

    def test_w31_a_partial_source_is_no_side_of_two_versions(self):
        about = review(angle={"index": 1})
        self.assertEqual(self.run_(disputed(True), about)["provisional_step"], "TWO_VERSIONS")
        self.assertEqual(self.run_(disputed(True), about, read={"s2": self.OPEN_END, "s4": self.OPEN_END})["provisional_step"], "TWO_VERSIONS")
        for read in ({"s4": self.LOCK}, {"s1": self.LOCK}):
            self.assertNotEqual(self.run_(disputed(True), about, read=read)["provisional_step"], "TWO_VERSIONS", read)

    def test_w31_a_partial_source_raises_a_doubt_and_settles_none(self):
        d = T.good()
        d["sources"].append({**T.src("s4", "Miami Times", reporter="Joe Ray"), "text_sha256": D.text_hash(TEXTS["s4"])})
        d["evidence"].append(T.ev("e4", "He stood by the bench.", "REPORTED", [("s4", "Our own Joe Ray stood by the bench")], reporter="Joe Ray"))
        T.ided(d)
        settled, open_ = copy.deepcopy(d), copy.deepcopy(d)
        settled["conflicts"] = [conflict(("e1",), ("e2",), False, {"eid": "e4", "why": "he saw it"})]
        self.assertTrue(self.run_(settled)["completeness"]["C"])
        self.assertEqual(self.run_(settled, read={"s4": self.LOCK})["unmet"]["C"], ["CONFLICT_UNEXPLAINED"])
        open_["evidence"][0]["type"] = "REPORTED"
        open_["conflicts"] = [conflict(("e1",), ("e4",))]
        self.assertEqual(self.run_(open_, read={"s4": self.LOCK})["unmet"]["C"], ["CONFLICT_OPEN"])       # its doubt is still there

    def test_w32_an_unproven_end_is_marked_and_proves_nothing(self):
        r = self.run_(read=dict.fromkeys(("s1", "s2", "s3"), self.OPEN_END))
        self.assertEqual(r["source_limits"], [{"sid": s, "code": "SOURCE_END_UNPROVEN"} for s in ("s1", "s2", "s3")])
        self.assertEqual((r["research"], r["executable"], r["provisional_step"], r["reasons"]), ("INSUFFICIENT", False, "NEXT", ["AUDIT_NOT_VALIDATED"]))
        same = self.run_()
        self.assertEqual({k: v for k, v in r.items() if k != "source_limits"}, {k: v for k, v in same.items() if k != "source_limits"})
        self.assertFalse({k for k in r if any(w in k for w in ("whole", "full", "proven"))} | {w for w in ("WHOLE", "COMPLETE") if f'"{w}"' in M.canon(r)})
        self.assertEqual([s for s in D.READ if any(w in s for w in ("WHOLE", "FULL", "COMPLETE"))], [])


if __name__ == "__main__":
    unittest.main()
