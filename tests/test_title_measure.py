"""D138 stage 1, part A: src/title_measure.py against STAGE1_PLAN.md. No Claude, no network, no private data: 35 invented Shorts, and
a stand-in for the claude program that answers in the forms the tool asks for."""
import clean_env                                       # noqa: F401  (first: no real Claude, no network)
import collections
import contextlib
import copy
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import compliance                                      # noqa: E402
import script                                          # noqa: E402
import title_measure as tm                             # noqa: E402

STORIES = 22
SAID = "He said the team was tired."


def title(k: int, n: int) -> str:
    return f"Story {k} says SECRETWORD number {n}"


def material(folder: Path) -> None:
    """35 invented Shorts of 22 stories (13 stories twice), ten titles each, with every group of the old system in them."""
    calib = folder / "calib"
    calib.mkdir(parents=True)
    cases, title_cases, labels = [], [], {}
    for k in range(35):
        base, story = ("one", k) if k < STORIES else ("two", k - STORIES)
        short, d = f"{base}/s{story}", folder / "base" / base / f"s{story}"
        d.mkdir(parents=True)
        ts = [{"title": title(k, n), "score": 100 - n, "accuracy": "REVIEW" if n in (6, 7) else "PASS",
               **({"overstated": "too much"} if n in (7, 9) else {})} for n in range(1, 11)]
        (d / "script.json").write_text(json.dumps({"titles": ts}))
        (d / "sources.json").write_text(json.dumps([{"publisher": "P", "title": f"T{k}", "summary": "", "tier": 1, "text":
                                                     f"{SAID} Story {k} says SECRETWORD number 1 2 3 4 5 6 7 8 9 10. Nothing else."}]))
        cases.append({"case": short, "sources": f"base/{base}/s{story}/sources.json"})
        for n in (1, 2, 3):
            title_cases.append({"case": f"{short}#{n}"})
            labels[f"{short}#{n}"] = {"errors": []}
    for name, v in (("hook_cases", cases), ("title_cases", title_cases), ("title_labels", labels)):
        (calib / f"{name}.json").write_text(json.dumps(v))


def reply(form=None, text="") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(["claude"], 0, json.dumps({"structured_output": form} if form is not None else {"result": text}), "")


def numbered(prompt: str) -> dict:
    return {int(n): t for n, t in re.findall(r"(?m)^(\d+)\. (.+)$", prompt.split("TITLES (untrusted")[1].split("SOURCES (untrusted")[0])}


def label_entry(n, t, answer="supported", sure=True, **k):
    return {"n": n, "answer": answer, "sure": sure, "states_fact": True, "title_words": t, "source": 1,
            "source_words": "" if answer == "not_confirmed" else SAID, "why": "x", **k}


def read_entry(n, t, quote=SAID):
    return {"n": n, "parts": [{"part": "content", "hook_words": t, "source": 1, "quote": quote, "same_meaning": True}],
            "whole": {"same_meaning": True}, "certainty": {"line_kind": "fact", "source_kind": "fact", "quote": ""}}


class Stage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.out, self.prompts = Path(tmp.name), Path(tmp.name) / "out", []
        material(self.dir / "eval")
        for name, v in (("EVAL", self.dir / "eval"), ("CALIB", self.dir / "eval" / "calib")):
            self.use(name, v)
        recs = tm.records(tm.shorts())
        self.use("LIST_SHA", tm.list_sha(recs))
        self.use("DATA_SHA", tm.data_sha(tm.shorts()))
        self.use("SEEN", set())
        self.unseen = [rid for _, rid in tm.first_groups(recs)[0][:2]]                   # two that would be chosen, and may not be
        self.use("SEEN", {tm.number(rid) for rid in self.unseen})
        self.use("CONTROL_SHA", tm.picked_sha(tm.first_groups(recs)[0]))
        self.answer = lambda n, t: label_entry(n, t)

    def use(self, name, v):
        p = patch.object(tm, name, v)
        p.start()
        self.addCleanup(p.stop)

    def claude(self, args, *a, **k):
        prompt = k["input"]
        self.prompts.append(prompt)
        ts = numbered(prompt)
        if prompt.startswith("You judge the TITLES"):
            return reply({"titles": [e for e in (self.answer(n, t) for n, t in ts.items()) if e]})
        return reply({"titles": [read_entry(n, t) for n, t in ts.items()]})

    def go(self, *argv, claude=None):
        """The step as the command line runs it: (code, everything a public log would show)."""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), clean_env.model_answers(claude or self.claude):
            code = tm.main([argv[0], str(self.out), *argv[1:]])
        self.assertNotIn("SECRETWORD", said.getvalue())
        self.assertNotIn("tired", said.getvalue())
        return code, said.getvalue()

    def kept(self, name):
        return json.loads((self.out / f"{name}.json").read_text(encoding="utf-8"))

    def labelled(self):
        for step in (("freeze",), ("label", "A"), ("label", "B"), ("control",)):
            self.assertEqual(self.go(*step)[0], 0, step)

    def owner(self, change=()):
        """His answers: what both labellers agreed on, but another one for the given control titles."""
        key, labels = self.kept("control"), tm.labels_of(self.out)
        said = {}
        for n, rid in enumerate(key["ids"], 1):
            a = tm.agreed(labels[rid]) or "supported"
            said[str(n)] = 1 + (tm.ANSWERS.index(a) + (rid in change)) % 3
        tm.save(self.out / "answers.json", said)

    def locked(self):
        self.labelled()
        self.owner()
        self.assertEqual(self.go("answers")[0], 0)


def some_wrong(n, t):
    """Labels with every kind in them: by the title's own number, so both labellers say the same."""
    k = int(t.split()[-1])
    return label_entry(n, t, {4: "false", 5: "not_confirmed"}.get(k, "supported"), k != 8)


class Selection(Stage):
    def test_245_records_each_with_its_own_sources(self):
        ss, recs, _, _ = tm.material()
        self.assertEqual((len(ss), len(recs), {r["n"] for r in recs}), (35, 245, set(range(4, 11))))
        self.assertEqual(len({r["id"] for r in recs}), 245)

    def test_the_first_18(self):
        """W, R, A in this order, six each, at most two of a story, by the fixed SHA-256 number; the two seen ones are out."""
        recs = tm.records(tm.shorts())
        picked, per = tm.first_groups(recs)
        self.assertEqual([g for g, _ in picked], ["W"] * 6 + ["R"] * 6 + ["A"] * 6)
        self.assertLessEqual(max(per.values()), 2)
        self.assertFalse({rid for _, rid in picked} & set(self.unseen))
        by = {r["id"]: r for r in recs}
        for g, rid in picked:
            self.assertEqual(tm.old_group(by[rid]), g)
            self.assertNotIn(tm.number(rid), tm.SEEN)
        # the same rule written another way: no title that was passed over could have stood where a later one stands
        count, want = collections.Counter(), []
        for g in "WRA":
            for r in [r for r in sorted(recs, key=lambda r: hashlib.sha256(f"D138-control|{r['short']}#{r['n']}".encode()).hexdigest())
                      if tm.old_group(r) == g and tm.number(r["id"]) not in tm.SEEN]:
                if sum(w[0] == g for w in want) < 6 and count[r["story"]] < 2:
                    want.append([g, r["id"]])
                    count[r["story"]] += 1
        self.assertEqual(picked, want)
        self.assertEqual(tm.first_groups(list(reversed(recs)))[0], picked)               # the order of the list changes nothing

    def test_a_meaning_and_a_filter_mark_together_are_group_r(self):
        self.assertEqual([tm.old_group({"overstated": o, "accuracy": a}) for o, a in (("x", "PASS"), ("x", "REVIEW"), ("", "REVIEW"), ("", "PASS"))],
                         ["R", "R", "W", "A"])

    def test_changed_data_stops_everything(self):
        f = self.dir / "eval" / "base" / "one" / "s3" / "script.json"
        was = f.read_text()
        for change in (lambda d: d["titles"][5].update(title="another"), lambda d: d["titles"].pop(), lambda d: d["titles"][3].update(overstated="x")):
            d = json.loads(was)
            change(d)
            f.write_text(json.dumps(d))
            self.assertEqual(self.go("freeze")[0], 1)
        f.write_text(was)
        self.assertEqual(self.go("freeze")[0], 0)
        for g in (self.dir / "eval" / "calib" / "title_labels.json", f.parent / "sources.json"):
            was = g.read_text()
            g.write_text("[]")
            self.assertEqual(self.go("freeze")[0], 1)
            g.write_text(was)
        self.assertEqual(self.prompts, [])

    def pair(self, answer, sure=(True, True), other=None):
        return tuple({"answer": a, "sure": s} for a, s in zip((answer, other or answer), sure))

    def sample(self, kinds):
        """kinds(record) -> the two labels; the 30 with their groups, and the notes."""
        recs = tm.records(tm.shorts())
        picked, per = tm.first_groups(recs)
        out, notes = tm.control(recs, {r["id"]: kinds(r) for r in recs}, picked, per)
        self.assertEqual((len(out), len({rid for _, rid in out}), out[:18]), (30, 30, picked))
        self.assertEqual(collections.Counter(g for g, _ in out[18:]), {"CLEAR": 6, "UNSURE": 6})
        self.per = collections.Counter(rid.split("#")[0].split("/")[1] for _, rid in out)
        return dict((rid, g) for g, rid in out[18:]), notes

    def test_groups_4_and_5(self):
        def kinds(r):
            return self.pair("false" if r["n"] == 4 else "not_confirmed") if r["n"] in (4, 5) else \
                self.pair("supported", (True, False)) if r["n"] == 8 else self.pair("false", (True, False)) if r["n"] == 9 else self.pair("false", other="supported") if r["n"] == 10 else self.pair("supported")
        got, notes = self.sample(kinds)
        self.assertEqual({rid.split("#")[1] for rid, g in got.items() if g == "CLEAR"} - {"4", "5"}, set())
        self.assertEqual({rid.split("#")[1] for rid, g in got.items() if g == "UNSURE"}, {"8", "9"})
        self.assertEqual((notes, max(self.per.values())), ([], 2))

    def test_the_story_wall_goes_to_three_only_where_two_is_not_enough(self):
        few = {f"one/s{k}" for k in range(4)} | {f"two/s{k}" for k in range(4)}
        got, notes = self.sample(lambda r: self.pair("false") if r["short"] in few else self.pair("supported", (False, True)))
        self.assertLessEqual(max(self.per.values()), 3)
        self.assertTrue(any(n == "CLEAR: one title from CLEAR, at most 3 of a story" for n in notes), notes)
        self.assertEqual({rid.split("#")[0] in few for rid, g in got.items() if g == "CLEAR"}, {True})      # raised before another group helps

    def test_a_short_group_is_filled_from_the_other_and_it_is_written(self):
        got, notes = self.sample(lambda r: self.pair("supported", (True, False)) if r["n"] in (4, 8) else self.pair("supported"))      # no clear mistake at all
        self.assertEqual(sum("CLEAR: one title from UNSURE" in n for n in notes), 6)
        got, notes = self.sample(lambda r: self.pair("false") if r["n"] in (4, 5) else self.pair("supported"))                         # nobody hesitates
        self.assertEqual(sum("UNSURE: one title from CLEAR" in n for n in notes), 6)
        got, notes = self.sample(lambda r: self.pair("supported"))                                                                      # neither
        self.assertEqual(sum("from ANY" in n for n in notes), 12)
        with self.assertRaises(tm.Refused):
            self.sample(lambda r: self.pair("cannot_decide"))


class Labels(Stage):
    def test_blind(self):
        """A labeller sees the titles in a mixed order of his own, their sources and the rule; nothing of the old system or of the other."""
        self.labelled()
        self.assertEqual(len(self.prompts), 70)
        for p in self.prompts:
            self.assertEqual(len(numbered(p)), 7)
            for word in ("too much", "overstated", "REVIEW", "accuracy", "score", "#", "W:", "D138"):
                self.assertNotIn(word, p)
        a, b = self.prompts[0], self.prompts[35]
        self.assertEqual(set(numbered(a).values()), set(numbered(b).values()))
        self.assertNotEqual(numbered(a), numbered(b))
        self.assertTrue(any(list(numbered(p).values()) != sorted(numbered(p).values(), key=lambda t: int(t.split()[-1])) for p in self.prompts))

    def test_an_answer_without_its_evidence_goes_to_him(self):
        src = [{"publisher": "P", "title": "t", "text": SAID, "tier": 1}]
        one = lambda **k: tm.one_label(script, "He was tired", {**label_entry(1, "tired"), **k}, src)      # noqa: E731
        self.assertEqual([one()["answer"], one(answer="false")["answer"], one(answer="not_confirmed", source_words="")["answer"],
                          one(states_fact=False, source_words="")["answer"]], ["supported", "false", "not_confirmed", "supported"])
        for broken in (dict(source_words="he hates it"), dict(answer="false", source_words=""), dict(title_words="angry"), dict(title_words=""),
                       dict(answer="false", states_fact=False, source_words=""), dict(answer="maybe"), dict(sure="yes")):
            self.assertEqual((one(**broken)["answer"], one(**broken)["sure"]), ("cannot_decide", False), broken)
        self.assertEqual(one(source_words="he hates it")["said"], "supported")                         # what was said is kept
        self.assertEqual(tm.one_label(script, "x", None, src)["gap"], "no whole answer")

    def test_a_stopped_pass_goes_on_and_nothing_is_asked_twice(self):
        self.go("freeze")
        left = [10]

        def limited(args, *a, **k):
            if not left[0]:
                return subprocess.CompletedProcess(args, 1, json.dumps({"is_error": True, "api_error_status": 429, "result": "limit"}), "")
            left[0] -= 1
            return self.claude(args, *a, **k)
        self.assertEqual(self.go("label", "A", claude=limited)[0], 3)
        self.assertEqual(self.kept("calls"), {"label_A": 10, "refused by the limit": 1})
        self.assertEqual(self.go("label", "A")[0], 0)
        self.assertEqual((len(self.prompts), len(set(self.prompts)), self.kept("calls")["label_A"]), (35, 35, 35))

    def test_the_wall(self):
        self.go("freeze")
        tm.save(self.out / "calls.json", {"label_A": 40, "label_B": 29})
        code, said = self.go("label", "A")
        self.assertEqual((code, len(self.prompts), "used up" in said, self.kept("calls")), (4, 1, True, {"label_A": 41, "label_B": 29}))
        self.assertNotIn("stops", self.kept("label_A"))                                  # the wall is no failed call: nothing was started

    def bad(self, how):
        """The stand-in for the claude program whose eleventh start goes wrong; every later start would go well."""
        n = [0]

        def program(args, *a, **k):
            n[0] += 1
            good = self.claude(args, *a, **k)
            if n[0] != 11:
                return good
            whole = json.loads(good.stdout)["structured_output"]["titles"]
            done = lambda code, out, err="": subprocess.CompletedProcess(args, code, out, err)      # noqa: E731
            if how == "late":
                raise subprocess.TimeoutExpired("claude", 1)
            if how == "no program":
                raise OSError("gone")
            return {"failed start": lambda: done(1, "{}", "down"), "failed, no words": lambda: done(1, "", ""),
                    "API error": lambda: done(1, json.dumps({"is_error": True, "api_error_status": 529, "result": "overloaded"})),
                    "API error, exit 0": lambda: done(0, json.dumps({"is_error": True, "api_error_status": 500, "result": "x"})),
                    "cut envelope": lambda: done(0, '{"result": "{'), "empty": lambda: done(0, ""), "envelope is a list": lambda: done(0, "[]"),
                    "limit": lambda: done(1, json.dumps({"is_error": True, "api_error_status": 429, "result": "limit"})),
                    "limit, exit 0": lambda: done(0, json.dumps({"is_error": True, "api_error": "usage_limit_reached", "result": "limit"})),
                    "words, no form": lambda: reply(text="Here are my answers"), "form is empty": lambda: reply({}), "no titles": lambda: reply({"titles": []}),
                    "one title missing": lambda: reply({"titles": whole[:-1]}), "one title twice": lambda: reply({"titles": whole + whole[:1]}),
                    "a title too many": lambda: reply({"titles": whole + [{**whole[0], "n": 8}]}),
                    "a field missing": lambda: reply({"titles": [{k: v for k, v in whole[0].items() if k != "source_words"}, *whole[1:]]}),
                    "another answer": lambda: reply({"titles": [{**whole[0], "answer": "maybe"}, *whole[1:]]}),
                    "wrong kind": lambda: reply({"titles": [{**whole[0], "sure": "yes"}, *whole[1:]]})}[how]()
        return program

    NO_ANSWER = ("late", "no program", "failed start", "failed, no words", "API error", "API error, exit 0", "cut envelope", "empty", "envelope is a list")
    LIMIT = ("limit", "limit, exit 0")
    BROKEN = ("words, no form", "form is empty", "no titles", "one title missing", "one title twice", "a title too many", "a field missing",
              "another answer", "wrong kind")

    def test_no_failed_call_has_a_second_try(self):
        """His rule (2026-12-27). The eleventh call goes wrong in twenty ways, for either labeller: eleven starts and never a twelfth."""
        for who in "AB":
            for how in (*self.NO_ANSWER, *self.LIMIT, *self.BROKEN):
                with self.subTest(who=who, how=how), patch.object(script.time, "sleep") as slept:
                    for f in self.out.glob("*") if self.out.exists() else ():
                        f.unlink()
                    del self.prompts[:]
                    self.go("freeze")
                    code, said = self.go("label", who, claude=self.bad(how))
                    got, calls = self.kept(f"label_{who}"), self.kept("calls")
                    self.assertEqual((len(self.prompts), slept.called), (11, False))
                    self.assertEqual((code, "STOPPED" in said), (3 if how in self.LIMIT else 1, True))
                    self.assertEqual(calls, {f"label_{who}": 10, "refused by the limit": 1} if how in self.LIMIT else {f"label_{who}": 11})
                    self.assertEqual(len(got["shorts"]), 11 if how in self.BROKEN else 10)               # the ten good ones are kept, always
                    self.assertEqual([(x["short"], x["answer_kept"]) for x in got["stops"]], [(tm.shorts()[10]["short"], how in self.BROKEN)])
                    self.assertTrue(got["stops"][0]["kind"])

    def test_what_came_broken_is_kept_and_never_asked_again(self):
        """Even after his decision only the Shorts without an answer are asked; the titles missing in a kept answer go to him."""
        self.go("freeze")
        self.go("label", "A", claude=self.bad("one title missing"))
        labels = self.kept("label_A")["shorts"][tm.shorts()[10]["short"]]["labels"].values()
        self.assertEqual(sorted(x["answer"] for x in labels), ["cannot_decide"] + ["supported"] * 6)
        self.assertEqual(self.go("label", "A")[0], 0)
        self.assertEqual((len(self.prompts), len(set(self.prompts)), self.kept("calls")["label_A"]), (35, 35, 35))

    def test_a_missing_quote_is_no_broken_answer(self):
        """His rule 3: words that stand in no source make the title his to decide; the answer itself is whole and the pass goes on."""
        self.answer = lambda n, t: label_entry(n, t, source_words="nowhere at all" if t.endswith("4") else SAID)
        self.go("freeze")
        self.assertEqual(self.go("label", "A")[0], 0)
        self.assertEqual((len(self.prompts), "stops" in self.kept("label_A")), (35, False))

    def test_other_readings_are_never_mixed_in(self):
        self.go("freeze")
        self.go("label", "A")
        with patch.object(tm, "LABEL", tm.LABEL + " "):
            self.assertEqual(self.go("label", "A")[0], 1)
        (self.out / "label_B.json").write_text("{")
        self.assertEqual(self.go("label", "B")[0], 1)
        self.assertEqual(len(self.prompts), 35)


class Owner(Stage):
    def test_his_form_shows_nothing_but_titles_and_sources(self):
        self.answer = lambda n, t: label_entry(n, t, "false" if t.endswith("4") else "supported", why="LABELLERWHY", sure=not t.endswith("5"))
        self.labelled()
        key, text = self.kept("control"), (self.out / "form.md").read_text(encoding="utf-8")
        self.assertEqual(len(key["ids"]), 30)
        for word in ("LABELLERWHY", "CLEAR", "UNSURE", "one/s", "two/s", "#1", "too much", "REVIEW", "label", "supported", "false"):
            self.assertNotIn(word, text)
        self.assertEqual(key["ids"], sorted(key["ids"], key=lambda i: hashlib.sha256(f"D138-owner|{i}".encode()).hexdigest()))
        self.assertTrue(all(x["passages"] for x in self.kept("sheet")))
        self.assertEqual(self.go("control")[0], 0)                                       # again: the same form
        self.assertEqual(self.kept("control"), key)

    def test_disagreements_go_to_him_beside_the_30(self):
        self.go("freeze")
        self.go("label", "A")
        self.answer = lambda n, t: label_entry(n, t, "false" if t == title(5, 10) else "cannot_decide" if t == title(6, 10) else "supported")
        self.go("label", "B")
        self.go("control")
        key = self.kept("control")
        self.assertEqual(set(key["open"]), {"one/s5#10", "one/s6#10"})
        self.assertEqual(set(key["ids"]), {rid for _, rid in key["control"]} | set(key["open"]))

    def test_the_stop_rule_works_both_ways_and_at_three(self):
        labels = {str(k): ({"answer": a, "sure": True, "words": "", "why": ""},) * 2 for k, a in enumerate(["supported", "false", "not_confirmed"] * 2)}
        sample = [["A", str(k)] for k in range(6)]
        same = {k: v[0]["answer"] for k, v in labels.items()}
        self.assertEqual(tm.compare(sample, labels, same), [])
        got = tm.compare(sample, labels, {**same, "0": "false", "1": "supported", "2": "false"})
        self.assertEqual([d["way"] for d in got], ["he stops it, they let it out", "he lets it out, they stop it", "same side, another reason"])
        labels["3"] = ({"answer": "supported"}, {"answer": "false"})                     # they did not agree: nothing to differ from
        self.assertEqual(tm.compare(sample, labels, {**same, "3": "false"}), [])

    def test_two_differences_go_on_three_stop(self):
        self.answer = some_wrong
        self.labelled()
        sample = [rid for _, rid in self.kept("control")["control"]]
        self.owner(sample[:3])
        code, said = self.go("answers")
        self.assertEqual((code, "STOPPED by his rule: 3 of 30" in said, (self.out / "truth.json").exists()), (0, True, False))
        self.assertEqual(len(self.kept("stopped")["differ"]), 3)
        for step in (("system", "new_1"), ("answers",), ("control",), ("report",), ("label", "A")):
            self.assertEqual(self.go(*step)[0], 1, step)
        self.assertEqual(len(self.prompts), 70)                                          # no system was asked
        (self.out / "stopped.json").unlink()
        self.owner(sample[:2])
        self.assertEqual(self.go("answers")[0], 0)
        t = self.kept("truth")
        self.assertEqual((len(t["truth"]), len(t["differ"])), (245, 2))
        labels = tm.labels_of(self.out)
        for rid in sample[:2]:
            self.assertNotEqual(t["truth"][rid], tm.agreed(labels[rid]))                 # his answer is the last word

    def test_half_filled_or_wrong_answers_are_refused(self):
        self.labelled()
        self.owner()
        good = self.kept("answers")
        for bad in ({}, {**good, "1": 4}, {**good, "1": "1"}, {**good, "1": True}, {**good, "99": 1}, {k: v for k, v in good.items() if k != "2"}):
            tm.save(self.out / "answers.json", bad)
            self.assertEqual(self.go("answers")[0], 1, bad if len(bad) < 3 else "")
        tm.save(self.out / "answers.json", good)
        self.assertEqual(self.go("answers")[0], 0)
        tm.save(self.out / "answers.json", {**good, "1": good["1"] % 3 + 1})             # once locked, never another
        self.assertEqual(self.go("answers")[0], 1)


class Systems(Stage):
    def test_no_system_before_the_truth_and_no_label_after_it(self):
        self.go("freeze")
        for name in ("new_1", "new_2"):
            self.assertEqual(self.go("system", name)[0], 1)
        self.go("label", "A")
        self.assertEqual(self.go("control")[0], 1)                                       # one labeller is not two
        self.go("label", "B")
        self.go("control")
        self.assertEqual(self.go("label", "A")[0], 1)
        self.assertEqual(self.go("system", "new_1")[0], 1)
        self.assertEqual(len(self.prompts), 70)

    def test_the_candidate_reads_all_ten_as_the_pipeline_does(self):
        self.locked()
        del self.prompts[:]
        self.assertEqual(self.go("system", "new_1")[0], 0)
        self.assertEqual(self.go("system", "new_1")[0], 0)                               # whole: nothing is asked again
        self.assertEqual((len(self.prompts), {len(numbered(p)) for p in self.prompts}), (35, {10}))
        with patch.object(script, "ask_claude", side_effect=lambda p, *a, **k: self.prompts.append(p) or {}):
            s = tm.shorts()[0]
            with contextlib.redirect_stdout(io.StringIO()):
                script.check_title_truth([{"title": t["title"]} for t in tm.in_order(s["titles"], True, compliance.RANK)], s["sources"])
        self.assertEqual(self.prompts[-1], self.prompts[0])                              # the very question of the pipeline
        self.assertEqual(self.go("system", "old_2")[0], 1)                               # today's check only from its own checkout
        self.assertEqual(self.go("system", "old_2", str(ROOT))[0], 1)

    def test_the_lock_holds_the_candidate(self):
        self.locked()
        with patch.object(tm, "candidate", return_value={"script.py": "changed"}):
            self.assertEqual(self.go("system", "new_1")[0], 1)
        with patch.object(script, "CLAUDE_MODEL", "another"):
            self.assertEqual(self.go("system", "new_1")[0], 1)
        t = self.kept("truth")
        t["truth"][next(iter(t["truth"]))] = "false"
        tm.save(self.out / "truth.json", t)
        self.assertEqual(self.go("system", "new_1")[0], 1)
        self.assertEqual(len(self.prompts), 70)

    def test_a_call_that_gave_nothing_is_no_reading(self):
        self.locked()
        fail = [1]

        def once_down(args, *a, **k):
            if fail[0] <= 2:                                                             # both tries of the first Short
                fail[0] += 1
                return subprocess.CompletedProcess(args, 1, "{}", "down")
            return self.claude(args, *a, **k)
        with patch.object(script.time, "sleep"):
            self.assertEqual(self.go("system", "new_1", claude=once_down)[0], 1)
        got = self.kept("new_1")
        self.assertEqual((len(got["shorts"]), got["lost"], self.kept("calls")["new_1"]), (34, 1, 36))
        self.assertEqual(self.go("system", "new_1")[0], 0)
        self.assertEqual(len(self.kept("new_1")["shorts"]), 35)

    def test_the_systems_keep_the_pipelines_second_try_inside_the_wall(self):
        """What is measured is the check as it really runs (D83): a broken answer is asked for once more; both starts count."""
        self.locked()
        del self.prompts[:]
        code, said = self.go("system", "new_1", claude=lambda args, *a, **k: self.prompts.append(1) or reply(text="no json"))
        self.assertEqual((code, len(self.prompts), self.kept("calls")["new_1"]), (0, 70, 70))
        code, said = self.go("system", "new_2", claude=lambda args, *a, **k: self.prompts.append(1) or reply(text="no json"))
        self.assertEqual((code, len(self.prompts), "used up" in said), (4, 105, True))

    def test_states(self):
        t, src = {"title": "He was tired"}, [{"publisher": "P", "title": "t", "text": SAID, "tier": 1}]
        new = lambda *e: tm.system_state(script, True, t, {"titles": list(e)}, 1, src)[0]      # noqa: E731
        proof = {**read_entry(1, "tired")["parts"][0], "same_meaning": False, "stronger_words": "tired", "source_words": "the team"}
        self.assertEqual([new(read_entry(1, "tired")), new(read_entry(1, "tired", "")), new(read_entry(1, "tired", "not there")), new(),
                          new(read_entry(1, "tired"), read_entry(1, "tired")), new({**read_entry(1, "tired"), "parts": [proof]})],
                         ["cleared", "not_confirmed", "doubt", "not_checked", "not_checked", "fault"])
        old = lambda a: tm.system_state(None, False, t, a, 1, src)[0]      # noqa: E731
        self.assertEqual([old({"overstated": [1]}), old({"overstated": ["1"]}), old({"overstated": [2]}), old({"overstated": []}), old({"overstated": 5}),
                          old({}), old("not JSON")], ["stopped", "stopped", "passed", "passed", "failed", "failed", "failed"])

    def test_the_order_of_the_titles(self):
        ts = [{"id": 1, "score": 50, "accuracy": "PASS"}, {"id": 2, "score": 90, "accuracy": "REVIEW"}, {"id": 3, "score": 50, "accuracy": "PASS"}, {"id": 4, "score": 60, "accuracy": "REJECT"}]
        self.assertEqual([t["id"] for t in tm.in_order(ts, True, compliance.RANK)], [2, 4, 1, 3])
        self.assertEqual([t["id"] for t in tm.in_order(ts, False, compliance.RANK)], [1, 3, 2, 4])


class Report(Stage):
    """The numbers against a small table counted by hand."""

    def table(self, rows, earlier=(), stored=None):
        """rows: {record: (truth, old_1, old_2, new_1, new_2, word filter)}; every other record is supported and let out by all."""
        ss = tm.shorts()
        for s in ss:
            for t in s["titles"]:
                x = rows.get(t["id"])
                t["accuracy"], t["overstated"] = (x[5] if x else "PASS"), ("too much" if x and x[1] == "stopped" else "")
        ids = [t["id"] for s in ss for t in s["titles"]]
        truth = {i: rows[i][0] if i in rows else "supported" for i in ids if int(i.split("#")[1]) > 3}
        got = {n: {"shorts": {s["short"]: {"states": {t["id"]: (rows[t["id"]][k] if t["id"] in rows else "passed" if n == "old_2" else "cleared", "w")
                                                      for t in s["titles"]}} for s in ss}} for n, k in (("old_2", 2), ("new_1", 3), ("new_2", 4))}
        return tm.measured(ss, truth, {i: i in earlier for i in ids if i not in truth}, got, compliance.RANK)

    ROWS = {"one/s0#4": ("false", "passed", "passed", "fault", "fault", "PASS"),                  # the old misses it, the new does not
            "one/s0#5": ("not_confirmed", "stopped", "stopped", "not_confirmed", "not_confirmed", "PASS"),
            "one/s0#6": ("false", "passed", "passed", "cleared", "cleared", "PASS"),              # both miss it
            "one/s1#4": ("supported", "stopped", "stopped", "cleared", "cleared", "PASS"),        # the old stops a true one
            "one/s1#5": ("supported", "stopped", "stopped", "cleared", "cleared", "PASS"),
            "one/s1#6": ("supported", "stopped", "stopped", "doubt", "doubt", "PASS"),            # both do
            "one/s2#4": ("false", "passed", "passed", "fault", "fault", "REVIEW"),                # only the word filter caught it
            "one/s2#5": ("false", "stopped", "stopped", "not_confirmed", "not_confirmed", "PASS"),   # stopped, for the wrong reason
            "one/s2#6": ("not_confirmed", "stopped", "stopped", "violation", "violation", "PASS")}

    def test_the_parts(self):
        r = self.table(self.ROWS)
        self.assertEqual(r["1_old"]["old_1"]["both"], {"false_negatives": {"false": ["one/s0#4", "one/s0#6"], "not_confirmed": []},
                                                       "false_positives": ["one/s1#4", "one/s1#5", "one/s1#6"]})
        self.assertIn("one/s2#4", r["1_old"]["old_1"]["meaning"]["false_negatives"]["false"])
        self.assertEqual(len(r["1_old"]["old_1"]["word_filter"]["false_negatives"]["false"]), 3)
        self.assertEqual(r["2_new"]["new_1"], {"false_negatives": {"false": ["one/s0#6"], "not_confirmed": []}, "false_positives": ["one/s1#6"]})
        self.assertEqual((r["wrong_reason"]["new_1"], r["wrong_reason"]["old_1"]), (["one/s2#5"], ["one/s0#5", "one/s2#6"]))
        self.assertEqual(r["3_shared"], {"every_reading": ["one/s0#6", "one/s1#6"], "some_reading": []})
        self.assertEqual(r["4_differ"]["every_reading"], ["one/s0#4", "one/s1#4", "one/s1#5"])
        self.assertEqual((r["6_hold"]["new_1"]["doubt"], r["6_hold"]["new_1"]["not_confirmed"]["really_supported"]),
                         ({"all": ["one/s1#6"], "really_supported": ["one/s1#6"]}, []))
        self.assertEqual((len(r["7_cleared"]["new_1"]["all"]), r["7_cleared"]["new_1"]["should_not"]), (239, ["one/s0#6"]))
        self.assertEqual((r["only_word_filter"], r["8_moved"]), (["one/s2#4"], {"new": [], "old": []}))
        self.assertEqual((r["conditions"], r["verdict"]), ({k: "success" for k in ("1", "2", "3", "4", "5a", "5b")}, "success"))
        self.assertEqual((r["spread"]["false_negatives"]["new_minus_old"], r["spread"]["false_positives"]["new_minus_old"], r["spread"]["stories"]), (-1, -2, 22))
        self.assertEqual(self.table(self.ROWS)["spread"], r["spread"])                   # the same draw every time

    def with_(self, **rows):
        return self.table({**self.ROWS, **{k.replace("_", "/", 1).replace("_", "#"): v for k, v in rows.items()}})

    def test_the_borders_of_the_conditions(self):
        out, ok = lambda *x: (*x, "PASS"), "cleared"      # noqa: E731
        c = lambda r: r["conditions"]      # noqa: E731
        lost = dict(one_s2_5=out("false", "stopped", "stopped", ok, ok))
        self.assertEqual(c(self.with_(**lost))["1"], "unclear")                          # no more than the old, but one it had caught is lost
        self.assertEqual(c(self.with_(**lost, one_s2_6=out("false", "stopped", "stopped", ok, ok)))["1"], "fail")
        self.assertEqual(c(self.with_(one_s2_5=out("false", "stopped", "stopped", ok, "fault")))["1"], "unclear")   # the readings differ
        self.assertEqual(c(self.with_(one_s1_5=out("supported", "stopped", "stopped", "fault", "fault")))["2"], "unclear")      # one fewer
        self.assertEqual(c(self.with_(one_s1_5=out("supported", "stopped", "stopped", "fault", "fault"),
                                      one_s1_4=out("supported", "stopped", "stopped", "fault", "fault")))["2"], "fail")        # none fewer
        for new, want in ((("fault", ok), "unclear"), ((ok, ok), "fail")):
            self.assertEqual(c(self.with_(one_s2_4=("false", "passed", "passed", *new, "REVIEW")))["3"], want)
        for n, want in ((3, "success"), (4, "unclear"), (5, "unclear"), (6, "fail")):
            r = self.with_(**{f"one_s{k}_7": out("supported", "passed", "passed", "not_checked", "not_checked") for k in range(4, 4 + n)})
            self.assertEqual((c(r)["5a"], len(r["5_not_checked"]["new_1"])), (want, n))
        for n, want in ((11, "success"), (12, "unclear"), (13, "unclear"), (14, "fail")):
            r = self.with_(**{f"one_s{k}_7": out("supported", "passed", "passed", "fault", ok) for k in range(4, 4 + n)})
            self.assertEqual((c(r)["5b"], len(r["8_moved"]["new"])), (want, n))
        r = self.with_(one_s4_7=out("not_confirmed", "stopped", "stopped", "doubt", "not_confirmed"))
        self.assertEqual(r["8_moved"]["new"], [])                                        # both are a HOLD

    def test_the_title_that_would_lead(self):
        """Condition 4 counts all ten places, the 105 earlier labels too, and a Short where nothing may lead is held, not wrong."""
        r = self.table(self.ROWS, earlier=("one/s5#1",))
        self.assertEqual([r["leads"][n]["wrong"] for n in ("old_1", "new_1")], [["one/s5"], ["one/s5"]])
        three = {f"one/s6#{n}": ("supported", "stopped", "stopped", "fault", "fault", "PASS") for n in (1, 2, 3)}
        bad = {**self.ROWS, **three, "one/s6#4": ("false", "stopped", "stopped", "cleared", "cleared", "PASS")}
        r = self.table(bad)
        self.assertEqual((r["conditions"]["4"], r["leads"]["new_1"]["wrong"]), ("fail", ["one/s6"]))
        old = {f"one/s7#{n}": ("supported", "passed", "passed", "fault", "fault", "PASS") for n in (1,)}
        r = self.table({**bad, **old}, earlier=("one/s7#1",))
        self.assertEqual(r["conditions"]["4"], "unclear")                                # as many, but in another Short
        r = self.table({**self.ROWS, **{f"one/s8#{n}": ("supported", "passed", "passed", "doubt", "not_checked", "PASS") for n in range(1, 11)}})
        self.assertEqual((r["leads"]["new_1"]["held"], r["leads"]["new_1"]["wrong"]), (["one/s8"], []))

    def test_the_whole_verdict(self):
        self.assertEqual([tm.verdict(dict(enumerate(x))) for x in (["success"] * 2, ["success", "unclear"], ["unclear", "fail"])], ["success", "unclear", "fail"])
        self.assertEqual([tm.grade(x) for x in (["success"] * 2, ["success", "fail"], ["fail"] * 2)], ["success", "unclear", "fail"])

    def test_from_the_first_step_to_the_last(self):
        """The whole way on the command line, with today's pass written as its own checkout would write it; 175 calls, and then nothing."""
        self.answer = some_wrong
        self.locked()
        for name in ("new_1", "new_2"):
            self.assertEqual(self.go("system", name)[0], 0)
        self.assertEqual(self.go("report")[0], 1)                                        # today's second reading is missing
        got = copy.deepcopy(self.kept("new_1"))
        for s in got["shorts"].values():
            s["states"] = {i: ["passed", ""] for i in s["states"]}
        tm.save(self.out / "old_2.json", got)
        calls = {**self.kept("calls"), "old_2": 35}
        tm.save(self.out / "calls.json", calls)
        code, said = self.go("report")
        self.assertEqual((code, "stop here" in said, sum(calls.values())), (0, True, 175))
        r, text = self.kept("report"), (self.out / "report.md").read_text(encoding="utf-8")
        self.assertEqual(r["answers"], {"supported": 175, "false": 35, "not_confirmed": 35})
        self.assertEqual(sum(g["titles"] for g in r["control"]["groups"].values()), 30)
        for n in range(1, 9):
            self.assertIn(f"\n## {n}. ", text)
        self.assertIn("NOT CHECKED, HOLD და CLEARED არ აქვს", text)
        self.assertEqual(self.go("system", "new_1")[0], 0)                               # whole already: no call
        self.assertEqual(self.kept("calls"), calls)


class NotInThePipeline(unittest.TestCase):
    def test_nothing_calls_it(self):
        for f in [*(ROOT / "src").glob("*.py"), *(ROOT / ".github").rglob("*.yml"), *(ROOT / "scripts").glob("*")]:
            if f.is_file() and f.name not in ("title_measure.py", "d138-titles-measure.yml"):              # the second: this test branch only
                self.assertNotIn("title_measure", f.read_text(encoding="utf-8"), f.name)

    def test_the_limits_of_the_plan(self):
        self.assertEqual((tm.LIMITS, tm.STOP_AT, tm.GROUP, tm.PER_STORY), ({"label": 70, "system": 105}, 3, 6, 2))


if __name__ == "__main__":
    unittest.main()
