"""D124 P1_MEASUREMENT (his decision 2026-12-22): the five protections, on invented answers. Offline: no model,
no network; every series lives in a temporary git repository. Plan: docs/P1_MEASUREMENT.md (Z, S, C, V, B, K, N)."""
import ast
import contextlib
import copy
import io
import json
import multiprocessing
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import clean_env  # noqa: F401  (before any module of src/)
import test_completeness as C
import test_v2_p1 as T

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
with contextlib.redirect_stdout(io.StringIO()):
    import dossier as D  # noqa: E402
    import evidence_audit as A  # noqa: E402
    import identity as W  # noqa: E402
    import investigate as I  # noqa: E402
    import measure as M  # noqa: E402

REAL_VERSION, REAL_GIT = M.code_version, M._git
KNOWN: dict = {}


def cached_git(where, *args):
    """measure's own git questions, asked once until git() below changes a repository (a process costs 30 ms)."""
    if (where, args) not in KNOWN:
        KNOWN[where, args] = REAL_GIT(where, *args)
    return KNOWN[where, args]


VERSION = {"commit": "c" * 40, "files": {"dossier.py": "1"}, "prompts": {"identity.py": "2"}, "thresholds": "3"}
MODEL, CLI, DAY = "model-x-1", "9.9.9", "2026-12-22"
PLAN, REVIEW, SPENT = C.PLAN, C.REVIEW, C.SPENT
OPPOSITE = {"SUPPORTS": "NOT_SUPPORTED", "NOT_SUPPORTED": "SUPPORTS", "PARTIAL": "SUPPORTS", "STRETCHED": "SUPPORTS",
            "CONTEXT_CHANGED": "SUPPORTS", "ATTRIBUTION_ONLY": "SUPPORTS", "VALID": "INVALID", "INVALID": "VALID", "WEAK": "VALID",
            "NONE": "CHANGES", "CHANGES": "NONE", "UNCLEAR": "NONE"}
CANARY = "zxqcanary"


def git(where, *args):
    KNOWN.clear()
    subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)


def cli_answer(text="ok", models=(MODEL,), **kw):
    return json.dumps({"result": text, "modelUsage": {m: {} for m in models}, "total_cost_usd": 0.5, **kw})


def said(e1="SUPPORTS", e2="SUPPORTS", e3="VALID", effect="NONE"):
    """The auditor's whole answer: the verdicts of the three claims, one effect for every difference."""
    rows = []
    for eid, v, words in (("e1", e1, "lazy with the passes"), ("e2", e2, "argued for five minutes"), ("e3", e3, "They argued for five minutes")):
        diffs = [{**x, "effect": effect} for x in T.none(eid)]
        rows.append({"id": eid, "verdict": v, "evidence": words, "narrowed": "They argued." if v == "PARTIAL" else None, "why": "w",
                     "differences": diffs})
    return json.dumps({"items": rows})


def stories(n=M.LIMIT):
    return [{"title": f"New story number {i}", "links": [f"https://new.example/{i}"]} for i in range(n)]


def new(n=M.LIMIT):
    return {i: {"verdict": "NEW", "by": "test", "why": "invented"} for i in range(n)}


def right(eids=("e1", "e2", "e3")):
    return {"claims": {e: {"supported": "YES", "type": "REPORTED"} for e in eids}, "important_background_missing": "NO", "note": ""}


class Memory:
    """A store that lives as long as the test: only invented texts, and src/ has none (stage 3 builds it)."""

    def __init__(self):
        self.kept = {}

    def put(self, story, texts):
        self.kept[story] = dict(texts)

    def get(self, story):
        return self.kept.get(story)


def readings(d, texts):
    return {s["sid"]: T.read_as(texts[s["sid"]]) for s in d["sources"]}


class Base(unittest.TestCase):
    def setUp(self):
        self.store = Memory()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "private"
        (self.repo / "nba").mkdir(parents=True)
        (self.repo / "nba" / "x.txt").write_text("x")
        git(self.tmp, "init", "-q", str(self.repo))
        git(self.repo, "remote", "add", "origin", f"https://github.com/{M.PRIVATE}")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "x")
        self.version = copy.deepcopy(VERSION)
        for p in (mock.patch.dict(os.environ, {"PATH": os.environ["PATH"], "HOME": str(self.tmp)}, clear=True),
                  mock.patch.object(M, "code_version", lambda: copy.deepcopy(self.version)),
                  mock.patch.object(M, "_git", cached_git),
                  mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network"))):
            p.start()
            self.addCleanup(p.stop)
        self.s = M.Series(self.repo, self.store)

    def refused(self, code, f, *a, **kw):
        with self.assertRaises(M.Stop) as got:
            f(*a, **kw)
        self.assertEqual(got.exception.args, (code,))

    def paused(self, reason, f, *a, **kw):
        self.refused(reason, f, *a, **kw)
        self.assertEqual(self.s.status(), "PAUSED")
        self.assertEqual([e["data"]["reason"] for e in self.s.events() if e["event"] == "PAUSED"][-1], reason)

    def opened(self, n=M.LIMIT, consents=M.CONSENTS):
        self.picked = self.s.open(stories(n), new(n), MODEL, CLI)
        for k in consents:
            self.s.consent(k, "yes, test", DAY)
        return self.s

    def started(self, sid, texts=None, read=None):
        """Its first call, its sealed plan and its articles read."""
        self.s.call("RESEARCH", sid, "p", lambda p: cli_answer(), CLI)
        self.s.plan(sid, PLAN)
        self.read(sid, texts, read)

    def read(self, sid, texts=None, read=None):
        """Through the series' own door, as the research does it. read = {sid: reasons}."""
        texts = texts or T.TEXTS
        door = self.s.handlers(sid, {"article_read": lambda p: [{"text": texts[p["link"]], "reading": T.read_as(texts[p["link"]], *(read or {}).get(p["link"], ()))}]})
        for k in texts:
            door["article_read"]({"link": k})

    def research(self, sid, d=None, texts=None, review=None, spent=None, read=None):
        self.started(sid, texts, read)
        return self.s.freeze(sid, d or T.good(), texts or T.TEXTS, review or REVIEW, spent or SPENT)

    def ready_to_audit(self, n=M.PICKED):
        """n stories researched (all of them the same invented dossier), every picked one assessed."""
        self.opened(n)
        for sid in self.s.stories():
            self.research(sid)
        for sid in self.picked:
            self.s.assess(sid, right())

    def core(self):
        return {str(f.relative_to(self.s.root)): f.read_bytes() for f in sorted(self.s.root.glob("stories/*/core/*"))}

    def audit(self, sid, answer):
        self.s.audit(sid, lambda p: cli_answer(answer), CLI)
        return {n["eid"]: n for n in json.loads((self.s.root / "stories" / sid / "audit/notes.json").read_text())}


class ZeroInfluence(Base):
    """Protection 1 and his added condition."""

    def test_z1_no_way_from_the_auditor_to_the_core(self):
        src = ROOT / "src"
        for f in ("dossier", "identity", "investigate", "quote_diff", "measure"):
            tree = ast.parse((src / f"{f}.py").read_text(encoding="utf-8"))
            names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertFalse(names & {"evidence_audit", "audit_worker", "importlib"}, f)
        for f in ("dossier", "identity", "investigate", "quote_diff"):
            self.assertNotIn("audit_ok", (src / f"{f}.py").read_text(encoding="utf-8"))
        self.assertEqual(M.core_result.__code__.co_varnames[:M.core_result.__code__.co_argcount], ("d", "texts", "readings", "plan", "review", "spent"))
        self.assertEqual(D.check.__code__.co_varnames[:D.check.__code__.co_argcount], ("d", "texts", "context", "cut"))

    def six(self, sid):
        """The six fields he named: dossier, claim types, levels, research state, angle, next step."""
        c = self.s._core(sid)
        r = c["result"]
        return (M.canon(c["dossier"]), [(x["eid"], x["type"]) for x in r["claims"]], [(x["eid"], x["level"]) for x in r["claims"]],
                r["research"], M.canon(r["angle"]), r["provisional_step"])

    def test_z2_z3_z4_every_verdict_its_opposite_and_garbage_change_nothing(self):
        real = json.loads(said())
        extra = {**real, "level": "CORROBORATED", "items": [{**r, "level": "CORROBORATED", "type": "FACT", "research": "COMPLETE"} for r in real["items"]]}
        answers = [dict(e1=v, e2=v) for v in A.SOURCE_VERDICTS] + [dict(e3=v) for v in A.INFERENCE_VERDICTS]
        plain = [said(**a) for a in answers]
        opposite = [said(**{**{k: OPPOSITE[a.get(k, "VALID" if k == "e3" else "SUPPORTS")] for k in ("e1", "e2", "e3")}, "effect": "CHANGES"}) for a in answers]
        garbage = ["", "{}", "{", json.dumps({"items": real["items"] * 2}), json.dumps(extra)]
        self.assertLessEqual(len(plain) + len(garbage), M.LIMIT)
        runs = []
        for batch in (plain + garbage, opposite + garbage):
            self.s = M.Series(self.repo, self.store)
            shutil.rmtree(self.s.root, ignore_errors=True)
            self.ready_to_audit(len(batch))
            before, six = self.core(), {i: self.six(i) for i in self.s.stories()}
            seen = {sid: {e: n["verdict"] for e, n in self.audit(sid, a).items()} for sid, a in zip(sorted(self.s.stories()), batch)}
            self.assertEqual(self.core(), before)                                  # to the byte
            self.assertEqual({i: self.six(i) for i in self.s.stories()}, six)
            self.assertEqual(set(self.s.stories().values()), {"AUDITED"})          # nobody blocked, nobody deferred
            self.assertEqual(self.s.status(), "COMPLETED")
            runs.append((six, seen))
        self.assertEqual(runs[0][0], runs[1][0])
        first, second = runs[0][1], runs[1][1]
        self.assertEqual({v for x in first.values() for v in x.values()} - {"UNREADABLE"}, set(A.SOURCE_VERDICTS + A.INFERENCE_VERDICTS))
        self.assertTrue(all(first[f"{i:02d}"] != second[f"{i:02d}"] for i in range(1, len(plain) + 1)))      # the notes did change

    def test_z5_a_touched_core_file_stops_the_series(self):
        self.ready_to_audit()
        victim = self.s.root / "stories" / "03" / "core" / "result.json"

        def evil(prompt):
            victim.write_text(victim.read_text().replace("INSUFFICIENT", "COMPLETE"))
            return cli_answer(said())
        self.paused("CORE_CHANGED", self.s.audit, "01", evil, CLI)
        self.assertFalse((self.s.root / "stories/01/audit").exists())

    def test_z5_every_kind_of_change_is_seen(self):
        self.ready_to_audit()
        folder, change = self.s.root / "stories/02", None
        for change in (lambda: (folder / "core/dossier.json").write_text("{}"), lambda: (folder / "core/readings.json").unlink(),
                       lambda: (folder / "core/auditor.json").write_text("{}"), lambda: next((folder / "core").glob("stamp.json")).write_text("{}")):
            keep = {f: f.read_bytes() for f in (folder / "core").iterdir()}
            change()
            self.paused("CORE_CHANGED", self.s.audit, "01", lambda p: self.fail("called"), CLI)
            for f in (folder / "core").iterdir():
                f.unlink()
            for f, b in keep.items():
                f.write_bytes(b)
            self.s.resume(self.s.pause_id(), "yes", DAY)

    def test_z6_a_deliberate_leak_is_caught(self):
        """The test of the test: the core is made to read the auditor's notes; the check must see it."""
        self.ready_to_audit()
        clean = M.core_result

        def leaking(d, texts, readings, plan, review, spent):
            r = clean(d, texts, readings, plan, review, spent)
            for f in self.s.root.glob("stories/*/audit/notes.json"):
                if any(n["verdict"] == "NOT_SUPPORTED" for n in json.loads(f.read_text())):
                    r["provisional_step"] = "REJECT"
            return r
        with mock.patch.object(M, "core_result", leaking):
            self.audit("01", said())                                              # nothing to leak yet
            self.paused("CORE_CHANGED", self.s.audit, "02", lambda p: cli_answer(said(e1="NOT_SUPPORTED")), CLI)

    def test_an_auditors_field_in_the_research_answer_stops_the_series(self):
        self.opened()
        self.started("01")
        self.paused("UNKNOWN_FIELD", self.s.freeze, "01", T.good(), T.TEXTS, C.review(angle={"audit_ok": True}), SPENT)

    def test_nothing_changes_a_frozen_story(self):
        """The way an automatic block would take: refused, and the series stops."""
        self.opened()
        self.research("01")
        self.paused("AFTER_FREEZE", self.s.defer, "01", "TECHNICAL")
        self.s.resume(self.s.pause_id(), "yes", DAY)
        self.paused("AFTER_FREEZE", self.s.freeze, "01", T.good(), T.TEXTS, REVIEW, SPENT)


class Separation(Base):
    """Protection 2."""

    def test_s1_every_writer_stays_in_its_folder(self):
        for bad in ("../core/x.json", "../../02/audit/x.json", "core/result.json", "/tmp/x.json"):
            self.refused("OUTSIDE", self.s._save, "01", "audit", {bad: "x"})
        self.refused("OUTSIDE", self.s._write, self.repo / "nba/history/made.json", "x")
        self.opened()
        self.research("01")
        self.refused("EXISTS", self.s._save, "01", "core", {"core/result.json": "x"})

    def test_s1_a_whole_series_touches_nothing_else_in_the_repository(self):
        self.ready_to_audit()
        self.audit("01", said())
        out = subprocess.run(["git", "-C", str(self.repo), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
        self.assertTrue(out)
        self.assertEqual([x for x in out.splitlines() if not x[3:].startswith(M.PLACE.as_posix() + "/")], [])

    def test_s1_the_auditors_process_gets_a_copy_and_no_way_back(self):
        self.ready_to_audit()
        real, seen = subprocess.run, []

        def spy(args, *a, **kw):
            if args[0] == sys.executable:
                seen.append((args, kw))
            return real(args, *a, **kw)
        with mock.patch.object(subprocess, "run", spy):
            self.audit("01", said())
        self.assertEqual([a[3] for a, _ in seen], ["prompt", "notes"])
        for args, kw in seen:
            self.assertNotIn(str(self.repo), " ".join(args) + json.dumps(kw["env"]) + str(kw["cwd"]))
            self.assertEqual(set(kw["env"]), {"PATH", "PYTHONIOENCODING"})
            self.assertEqual(str(kw["cwd"]), args[4])                          # it works in the copy's folder, now gone
            self.assertFalse(Path(args[4]).exists())

    def test_s2_no_audit_before_every_story_is_closed(self):
        self.opened(10)
        for sid in list(self.s.stories())[:9]:
            self.research(sid)
        self.refused("STORIES_OPEN", self.s.audit, "01", lambda p: self.fail("called"), CLI)
        self.refused("STORIES_OPEN", self.s.call, "AUDIT", "01", "p", lambda p: self.fail("called"), CLI)

    def test_s3_the_core_comes_out_the_same_without_the_audit_folder(self):
        self.ready_to_audit()
        self.audit("01", said(e1="NOT_SUPPORTED"))
        shutil.rmtree(self.s.root / "stories/01/audit")
        c = self.s._core("01")
        self.assertEqual(M.canon(M.core_result(c["dossier"], self.s._texts("01"), c["readings"], **c["judged"])), M.canon(c["result"]))

    def test_s4_the_only_processes_are_git_and_the_auditor(self):
        tree = ast.parse((ROOT / "src/measure.py").read_text(encoding="utf-8"))
        runs = [n.args[0].elts[0] for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and getattr(n.func.value, "id", "") == "subprocess"]
        self.assertEqual(sorted(getattr(x, "value", None) if isinstance(x, ast.Constant) else ast.unparse(x) for x in runs), ["git", "sys.executable"])
        self.assertEqual({a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names},
                         {"ast", "contextlib", "datetime", "fcntl", "hashlib", "json", "os", "re", "subprocess", "sys", "tarfile",
                          "tempfile", "dossier", "final_read", "investigate"})
        # git only reads: nothing is committed or pushed from here
        git_words = [ast.literal_eval(n.args[1]) for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_git"]
        self.assertEqual(set(git_words), {"rev-parse", "status", "show", "log", "remote"})


class States(Base):
    """Protection 3."""

    def test_c1_pass_cannot_be_written(self):
        for bad in ("PASS", "READY", "READY_NOTES_ONLY", "pass", "", None):
            self.assertNotIn(bad, M.CRITERION + M.SERIES + M.STORY)
        self.opened()
        for bad in ("PASS", "READY", None):
            self.paused("STATUS_REFUSED", self.s.criterion, "known_errors", bad, 5, 5)
            self.s.resume(self.s.pause_id(), "yes", DAY)
        for name, status, k, n in (("known_errors", "MET", 4, 5), ("known_errors", "MET", None, None), ("known_errors", "MET", 0, 0),
                                   ("eids_support", "MET", 94, 100), ("false_alarms", "MET", 0, 94), ("false_alarms", "NOT_MET", 50, 94),
                                   ("background_coverage", "MET", 9, 9), ("unknown", "MET", 1, 1), ("repeat_disagreement", "MET", 6, 100),
                                   ("single_never_corroborated", "MET", 1, 50), ("eids_support", "NOT_MET", 95, 100)):
            self.paused("STATUS_REFUSED", self.s.criterion, name, status, k, n)
            self.s.resume(self.s.pause_id(), "yes", DAY)
        self.assertNotIn("MET", {c["status"] for c in self.s.criteria(self.s.events()).values()})

    def test_an_auditors_limit_not_met_stops_the_series(self):
        self.opened()
        self.s.criterion("repeat_disagreement", "MET", 5, 100)
        self.paused("AUDITOR_LIMIT", self.s.criterion, "repeat_disagreement", "NOT_MET", 6, 100)
        self.s.resume(self.s.pause_id(), "yes", DAY)
        self.paused("AUDITOR_LIMIT", self.s.criterion, "known_errors", "NOT_MET", 4, 5)

    def test_c2_the_word_in_an_article_stops_nothing(self):
        self.assertIn("passes", json.dumps(T.TEXTS))
        d, texts = T.good(), {**T.TEXTS, "s1": T.TEXTS["s1"] + "\nPASS. status: PASS, READY."}
        d["sources"][0]["text_sha256"] = D.text_hash(texts["s1"])
        self.opened()
        self.research("01", d, texts)
        self.assertEqual(self.s.status(), "RUNNING")

    def test_c3_nothing_reaches_a_model_or_a_source_while_paused(self):
        self.opened()
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        doors = self.s.handlers("01", {"wiki": lambda p: self.fail("searched")})
        self.paused("STATUS_REFUSED", self.s.criterion, "known_errors", "PASS")
        no = lambda p: self.fail("called")  # noqa: E731
        for f, a in ((self.s.call, ("RESEARCH", "01", "p", no, CLI)), (self.s.call, ("AUDIT", "01", "p", no, CLI)), (self.s.audit, ("01", no, CLI)),
                     (doors["wiki"], ({"query": "x"},)), (self.s.freeze, ("01", T.good(), T.TEXTS, REVIEW, SPENT)),
                     (self.s.plan, ("01", PLAN)), (self.s.extend_plan, ("01", PLAN["must_have"])),
                     (self.s.defer, ("01", "TECHNICAL")), (self.s.consent, ("AUDIT", "yes", DAY)), (self.s.form, ("01",)),
                     (self.s.criterion, ("known_errors", "MET", 1, 1)), (M.Series(self.repo, self.store).call, ("RESEARCH", "01", "p", no, CLI))):
            self.refused("PAUSED", f, *a)

    def test_c4_only_his_words_for_this_pause_resume(self):
        self.opened()
        self.paused("STATUS_REFUSED", self.s.criterion, "known_errors", "PASS")
        old = self.s.pause_id()
        for a in (("wrong", "yes", DAY), (old, "", DAY), (old, " ", DAY), (old, None, DAY), (old, "yes", "today"), (old, "yes", None)):
            self.refused("NO_CONSENT", self.s.resume, *a)
        self.s.resume(old, "yes, go on", DAY)
        self.assertEqual(self.s.status(), "RUNNING")
        self.paused("STATUS_REFUSED", self.s.criterion, "known_errors", "PASS")
        self.refused("NO_CONSENT", self.s.resume, old, "yes", DAY)          # an old yes does not open a new pause

    def test_c5_one_insufficient_is_shown(self):
        self.opened()
        self.s.criterion("known_errors", "MET", 5, 5)
        self.s.criterion("eids_support", "INSUFFICIENT")
        r = self.s.report()
        for x in ("eids_support", "false_alarms", "background_coverage", "semantic half of check D"):
            self.assertIn(x, r["insufficient"])
        self.assertEqual(r["auditor"]["criteria"]["false_alarms"]["status"], "INSUFFICIENT")
        self.assertNotIn("known_errors", r["insufficient"])

    def test_c6_never_a_21st_story_and_none_skipped_or_replaced(self):
        self.refused("STORY_COUNT", self.s.open, stories(21), new(21), MODEL, CLI)
        self.refused("STORY_COUNT", self.s.open, stories(9), new(9), MODEL, CLI)
        self.opened()
        self.assertEqual(len(self.s.stories()), 20)
        for bad in ("02", "21", "", "00"):
            self.refused("OUT_OF_ORDER", self.s.call, "RESEARCH", bad, "p", lambda p: self.fail("called"), CLI)
        for i, sid in enumerate(self.s.stories()):
            s = M.Series(self.repo, self.store)                                    # as after a restart
            s.call("RESEARCH", sid, "p", lambda p: cli_answer(), CLI)
            s.defer(sid, "BAD_ANSWER")
            self.assertEqual(self.s.report()["technical"]["started"], i + 1)
        self.assertEqual(self.s.status(), "COMPLETED")                 # ends by itself; every place is used
        for sid in ("20", "21"):
            self.refused("OUT_OF_ORDER", self.s.call, "RESEARCH", sid, "p", lambda p: self.fail("called"), CLI)
        self.refused("ALREADY_OPENED", self.s.open, stories(), new(), MODEL, CLI)

    def test_c6_a_story_counts_from_its_first_call_even_when_it_dies(self):
        self.opened()

        def dies(prompt):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.s.call("RESEARCH", "01", "p", dies, CLI)
        self.assertEqual(M.Series(self.repo, self.store).stories()["01"], "STARTED")
        self.refused("OUT_OF_ORDER", self.s.call, "RESEARCH", "02", "p", lambda p: self.fail("called"), CLI)

    def test_c6_two_runs_at_once(self):
        self.opened()

        def work():
            for _ in range(5):
                with contextlib.suppress(M.Stop):
                    M.Series(self.repo, self.store).call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
                with contextlib.suppress(M.Stop):
                    M.Series(self.repo, self.store).call("RESEARCH", "02", "p", lambda p: cli_answer(), CLI)
        ctx = multiprocessing.get_context("fork")
        jobs = [ctx.Process(target=work) for _ in range(4)]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join()
        self.assertEqual([j.exitcode for j in jobs], [0] * 4)
        ev = self.s.events()                                           # the chain is whole
        self.assertEqual(sum(e["event"] == "CALL" for e in ev), 20)
        self.assertEqual([k for k, v in self.s.stories().items() if v != "WAITING"], ["01"])

    def test_c7_a_changed_journal_is_seen(self):
        self.opened()
        self.research("01")
        j, h = self.s.journal, self.s.head
        keep, head = j.read_text(), h.read_text()
        lines = keep.splitlines(keepends=True)

        def chain(rows):
            """The lines chained again from the start: what a careful forger would write."""
            out, prev = [], ""
            for i, x in enumerate(rows):
                e = {k: v for k, v in json.loads(x).items() if k != "hash"}
                e.update(n=i, prev=prev)
                e["hash"] = prev = M.sha(M.canon(e))
                out.append(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
            return "".join(out), M.canon({"n": len(out), "hash": prev})
        for text in (keep.replace("yes, test", "yes, sure", 1), "".join(lines[:2] + lines[3:]), "".join(lines[:-1]), "", keep + "x\n",
                     "".join([lines[1], lines[0], *lines[2:]])):
            j.write_text(text)
            self.assertEqual(self.s.status(), "PAUSED")
            self.refused("JOURNAL_CHANGED", self.s.call, "RESEARCH", "02", "p", lambda p: self.fail("called"), CLI)
            self.refused("JOURNAL_CHANGED", self.s.resume, "x", "yes", DAY)
        j.write_text(keep)
        self.assertEqual(self.s.status(), "RUNNING")
        # rewritten together with head.json: only what git keeps shows it
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "x")
        for rows in (lines[:-2], lines[:2] + lines[3:]):
            text, new_head = chain(rows)
            j.write_text(text)
            h.write_text(new_head)
            self.assertEqual(self.s.status(), "PAUSED")
        shutil.rmtree(self.s.root)
        self.assertEqual(self.s.status(), "PAUSED")
        git(self.repo, "rm", "-rq", "--cached", ".")
        git(self.repo, "commit", "-qm", "y", "--allow-empty")
        self.refused("ALREADY_OPENED", self.s.open, stories(), new(), MODEL, CLI)       # git's history remembers it

    def test_a_run_that_died_between_the_two_writes_goes_on(self):
        self.opened()
        head = self.s.head.read_text()
        self.s.consent("AUDIT", "yes", DAY)
        self.s.head.write_text(head)
        self.assertEqual(self.s.status(), "RUNNING")
        self.s.consent("AUDIT", "yes", DAY)
        self.assertEqual(json.loads(self.s.head.read_text())["n"], len(self.s.events()))


class Versions(Base):
    """Protection 4."""

    def test_v1_no_result_without_a_whole_stamp(self):
        self.opened()
        self.research("01")
        stamp = json.loads((self.s.root / "stories/01/core/stamp.json").read_text())
        self.assertIsNone(M.stamp_problem(stamp))
        self.assertEqual((stamp["mode"], stamp["label"], stamp["model"], stamp["returned_models"], stamp["cli"]),
                         ("P1_MEASUREMENT", "UNVALIDATED", MODEL, [MODEL], CLI))
        self.assertTrue(stamp["made"].endswith("+04:00"))
        for k in M.STAMP:
            self.assertEqual(M.stamp_problem({x: v for x, v in stamp.items() if x != k}), "STAMP_INCOMPLETE")
            self.assertEqual(M.stamp_problem({**stamp, k: None}), "STAMP_INCOMPLETE")
        self.started("02")
        with mock.patch.object(M, "stamp_problem", lambda s: "STAMP_INCOMPLETE"):
            self.refused("STAMP_INCOMPLETE", self.s.freeze, "02", T.good(), T.TEXTS, REVIEW, SPENT)
        self.assertFalse((self.s.root / "stories/02").exists())

    def test_v2_a_change_in_the_middle_stops_before_the_call(self):
        self.opened()
        no = lambda p: self.fail("called")  # noqa: E731
        for k in VERSION:
            self.version = {**VERSION, k: "other"}
            self.paused("VERSION_CHANGED", self.s.call, "RESEARCH", "01", "p", no, CLI)
            self.s.resume(self.s.pause_id(), "yes", DAY)
            self.paused("VERSION_CHANGED", self.s.call, "RESEARCH", "01", "p", no, CLI)      # a plain yes accepts no new version
            self.version = dict(VERSION)
            self.s.resume(self.s.pause_id(), "yes", DAY)
        self.paused("VERSION_CHANGED", self.s.call, "RESEARCH", "01", "p", no, "9.9.10")
        self.version = {**VERSION, "commit": "d" * 40}
        self.s.resume(self.s.pause_id(), "yes, the new version", DAY, new_version=True)
        self.research("01")
        self.assertEqual(json.loads((self.s.root / "stories/01/core/stamp.json").read_text())["version"]["commit"], "d" * 40)

    def test_v2_v3_the_real_version_of_a_real_repository(self):
        code = self.tmp / "code"
        shutil.copytree(ROOT / "src", code / "src", ignore=shutil.ignore_patterns("__pycache__"))
        git(self.tmp, "init", "-q", str(code))
        with mock.patch.object(M, "SRC", code / "src"), mock.patch.object(M, "_git", REAL_GIT):
            self.refused("CODE_NOT_COMMITTED", REAL_VERSION)
            git(code, "add", ".")
            git(code, "commit", "-qm", "x")
            v = REAL_VERSION()
            self.assertEqual(set(v), set(VERSION))
            self.assertEqual(v["prompts"], {"identity.py": M.sha(W.PROMPT), "evidence_audit.py": M.sha(A.PROMPT)})
            self.assertEqual(set(v["files"]), set(M.PARTS))
            f = code / "src/evidence_audit.py"
            f.write_text(f.read_text().replace("You check evidence", "You check all evidence"))
            self.refused("CODE_NOT_COMMITTED", REAL_VERSION)
            git(code, "commit", "-qam", "y")
            w = REAL_VERSION()
            self.assertNotEqual(w["prompts"]["evidence_audit.py"], v["prompts"]["evidence_audit.py"])
            (code / "src/new.py").write_text("x = 1\n")
            self.refused("CODE_NOT_COMMITTED", REAL_VERSION)
            (code / "src/new.py").unlink()
            with mock.patch.object(I, "SEARCHES", 9):
                self.assertNotEqual(REAL_VERSION()["thresholds"], w["thresholds"])

    def test_v4_no_later_stage_gets_a_result(self):
        self.opened()
        self.research("01")
        folder = self.s.root / "stories/01/core"
        self.refused("UNVALIDATED", M.for_next_stage, folder)
        self.refused("STAMP_INCOMPLETE", M.for_next_stage, folder.parent)
        stamp = json.loads((folder / "stamp.json").read_text())
        for change in ({"label": "VALIDATED"}, {"mode": "OTHER"}):
            (folder / "stamp.json").write_text(M.canon({**stamp, **change}))
            self.refused("UNVALIDATED", M.for_next_stage, folder)
        self.assertEqual(json.loads((folder / "result.json").read_text())["executable"], False)

    def test_v5_another_model_answered(self):
        for models in (("other",), (MODEL, "other")):
            self.s = M.Series(self.repo, self.store)
            shutil.rmtree(self.s.root, ignore_errors=True)
            self.opened()
            self.paused("MODEL_CHANGED", self.s.call, "RESEARCH", "01", "p", lambda p, m=models: cli_answer(models=m), CLI)

    def test_an_answer_without_its_model_is_a_failed_call(self):
        self.opened()
        for raw in ("", "x", "{}", cli_answer(models=()), cli_answer(is_error=True), json.dumps({"result": 3, "modelUsage": {MODEL: {}}})):
            self.refused("CALL_FAILED", self.s.call, "RESEARCH", "01", "p", lambda p, r=raw: r, CLI)
        self.assertEqual(self.s.status(), "RUNNING")


class Blind(Base):
    """Protection 5."""

    def test_b1_no_audit_while_one_assessment_is_missing(self):
        self.opened(20)
        for sid in self.s.stories():
            self.research(sid)
        for sid in self.picked:
            self.refused("NOT_ASSESSED", self.s.audit, "01", lambda p: self.fail("called"), CLI)
            self.refused("NOT_ASSESSED", self.s.call, "AUDIT", sid, "p", lambda p: self.fail("called"), CLI)
            self.s.assess(sid, right())
        self.audit("01", said())

    def test_b2_b5_the_form_shows_no_verdict(self):
        d = T.good()
        d["evidence"][0]["qualifiers"], d["angles"][0]["risk"] = ["qualmark"], "riskmark"
        self.opened()
        for sid in self.s.stories():
            self.research(sid, d)
            if sid == self.picked[0]:
                break
        form = self.s.form(self.picked[0])
        body = json.dumps({k: v for k, v in form.items() if k != "answer"})
        r = self.s._core(self.picked[0])["result"]
        for word in (*D.TYPES, *D.LEVELS, *A.SOURCE_VERDICTS, *A.INFERENCE_VERDICTS, *A.CHANGE_KINDS, "INSUFFICIENT", "qualmark", "riskmark",
                     "official", "level", "verdict", "provisional", r["provisional_step"], r["reasons"][0]):
            self.assertNotIn(f'"{word}"', body)
            self.assertNotIn("mark", body)
        self.assertEqual({k for c in form["claims"] for k in c}, {"id", "claim", "sentences", "stands_on"})
        self.assertIn("left the arena without another word", body)              # the whole source is there
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as reads:
            self.s.form(self.picked[0])
        self.assertFalse([c for c in reads.call_args_list if "audit" in str(c.args[0])])

    def test_only_the_picked_and_only_whole_answers(self):
        self.opened(20)
        for sid in self.s.stories():
            self.research(sid)
        other = next(s for s in self.s.stories() if s not in self.picked)
        self.refused("NOT_TO_ASSESS", self.s.form, other)
        self.refused("NOT_TO_ASSESS", self.s.assess, other, right())
        sid = self.picked[0]
        for bad in (None, {}, right(("e1", "e2")), {**right(), "important_background_missing": "MAYBE"}, {**right(), "extra": 1},
                    {**right(), "claims": {**right()["claims"], "e1": {"supported": "PASS", "type": "FACT"}}},
                    {**right(), "claims": {**right()["claims"], "e1": {"supported": "YES", "type": None}}}):
            self.refused("ANSWER_INCOMPLETE", self.s.assess, sid, bad)
        self.assertEqual(self.s.assess(sid, right()), 1)

    def test_b3_a_later_answer_never_replaces_the_first(self):
        self.ready_to_audit()
        sid, later = self.picked[0], {**right(), "important_background_missing": "YES"}
        first = (self.s.root / f"stories/{sid}/assessment/1.json").read_bytes()
        self.audit("01", said())
        self.assertEqual(self.s.assess(sid, later), 2)
        folder = self.s.root / f"stories/{sid}/assessment"
        self.assertEqual((folder / "1.json").read_bytes(), first)
        self.assertEqual([json.loads((folder / f"{n}.json").read_text())["after_audit"] for n in (1, 2)], [False, True])
        self.assertEqual(self.s.report()["research"]["owner_background_missing"], {"NO": 10})
        (folder / "1.json").write_text("{}")
        self.paused("CORE_CHANGED", self.s.assess, sid, later)

    def test_b4_the_ten_are_picked_and_sealed_before_any_result(self):
        picked = self.s.open(stories(), new(), MODEL, CLI)
        ev = self.s.events()
        self.assertEqual([e["event"] for e in ev], ["OPENED"])
        self.assertEqual((ev[0]["data"]["picked"], ev[0]["data"]["rule"], len(set(picked))), (picked, M.RULE, 10))
        rows = ev[0]["data"]["stories"]
        self.assertEqual(M.pick(rows, "c" * 40), picked)                       # anybody can compute it again
        self.assertNotEqual(M.pick(rows, "d" * 40), picked)
        self.assertNotEqual(M.pick(rows[:-1] + [{**rows[-1], "title": "other"}], "c" * 40), picked)
        hits = [0] * 20
        for i in range(400):
            for sid in M.pick(rows, str(i)):
                hits[int(sid) - 1] += 1
        self.assertTrue(all(140 < h < 260 for h in hits), hits)                 # every place about half of the time

    def test_a_picked_story_without_a_dossier_is_not_replaced(self):
        self.opened(20)
        for sid in self.s.stories():
            if sid == self.picked[0]:
                self.s.call("RESEARCH", sid, "p", lambda p: cli_answer(), CLI)
                self.s.defer(sid, "SOURCES_UNREADABLE")
            else:
                self.research(sid)
        for sid in self.picked[1:]:
            self.s.assess(sid, right())
        sid = next(s for s, v in self.s.stories().items() if v != "DEFERRED")
        self.audit(sid, said())
        r = self.s.report()
        self.assertEqual(r["research"]["picked_without_dossier"], [self.picked[0]])
        self.assertEqual(r["technical"]["deferred"], {self.picked[0]: "SOURCES_UNREADABLE"})


class PlaceCostAndLog(Base):
    """His conditions 1, 2 and 5, and his answer 1 on the network."""

    def test_k1_no_model_without_each_consent(self):
        for given in ((), ("RESEARCH",), ("NO_EXTRA_COST",), ("NO_EXTRA_COST", "AUDIT")):
            self.s = M.Series(self.repo, self.store)
            shutil.rmtree(self.s.root, ignore_errors=True)
            self.opened(consents=given)
            self.refused("NO_CONSENT", self.s.call, "RESEARCH", "01", "p", lambda p: self.fail("called"), CLI)
        self.refused("NO_CONSENT", self.s.consent, "P2", "yes", DAY)
        self.refused("NO_CONSENT", self.s.consent, "RESEARCH", "", DAY)

    def test_k1_research_consent_gives_no_audit(self):
        self.opened(10, ("NO_EXTRA_COST", "RESEARCH"))
        for sid in self.s.stories():
            self.research(sid)
        for sid in self.picked:
            self.s.assess(sid, right())
        self.refused("NO_CONSENT", self.s.audit, "01", lambda p: self.fail("called"), CLI)

    def test_k2_paid_access_stops_the_series(self):
        self.opened()
        no = lambda p: self.fail("called")  # noqa: E731
        for name in M.PAID:
            with mock.patch.dict(os.environ, {name: "x"}):
                self.paused("PAID_ACCESS", self.s.call, "RESEARCH", "01", "p", no, CLI)
            self.s.resume(self.s.pause_id(), "yes", DAY)
        f = self.tmp / ".claude/settings.json"
        f.parent.mkdir()
        for text in ('{"apiKeyHelper": "x"}', '{"env": {"ANTHROPIC_API_KEY": "x"}}'):
            f.write_text(text)
            self.paused("PAID_ACCESS", self.s.call, "RESEARCH", "01", "p", no, CLI)
            f.write_text("{}")
            self.s.resume(self.s.pause_id(), "yes", DAY)
        self.assertIsNone(M.paid_access({"HOME": str(self.tmp), "CLAUDE_CODE_OAUTH_TOKEN": "x"}))      # the subscription's own token

    def test_k3_only_in_the_private_repository(self):
        self.opened()
        no = lambda p: self.fail("called")  # noqa: E731
        event = self.tmp / "event.json"
        for private, want in ((True, None), (False, "PUBLIC_RUN"), ("true", "PUBLIC_RUN"), (None, "PUBLIC_RUN")):
            event.write_text(json.dumps({"repository": {"private": private}}))
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GITHUB_EVENT_PATH": str(event)}):
                self.assertEqual(M.not_private(self.repo), want)
                if want:
                    self.refused(want, self.s.call, "RESEARCH", "01", "p", no, CLI)
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            self.assertEqual(M.not_private(self.repo), "PUBLIC_RUN")
        for url in ("https://github.com/0m3n1t0/nba-rumors", f"https://github.com/{M.PRIVATE}-copy", f"https://evil.example/x-{M.PRIVATE}"):
            git(self.repo, "remote", "set-url", "origin", url)
            self.refused("NOT_PRIVATE", self.s.call, "RESEARCH", "01", "p", no, CLI)
        self.assertEqual(M.not_private(self.repo / "nba"), "NOT_PRIVATE")
        self.assertEqual(M.not_private(self.tmp), "NOT_PRIVATE")

    def test_k4_never_beside_the_upload_rights(self):
        self.opened()
        for name in M.PRODUCTION:
            with mock.patch.dict(os.environ, {name: "x"}):
                self.refused("PRODUCTION_ACCESS", self.s.call, "RESEARCH", "01", "p", lambda p: self.fail("called"), CLI)
        flows = "".join(f.read_text(encoding="utf-8") for f in (ROOT / ".github/workflows").glob("*.yml"))
        used = {w for w in M.re.findall(r"secrets\.([A-Z_]+)", flows) if w.startswith(("YT_", "YOUTUBE"))}
        self.assertEqual(used, set(M.PRODUCTION))                              # a new upload secret must be named here too

    def test_k5_sources_are_read_only_while_the_story_is_researched(self):
        self.opened()
        got = []
        doors = self.s.handlers("01", {"wiki": lambda p: got.append(p) or []})
        self.refused("RESEARCH_CLOSED", doors["wiki"], {"query": "x"})          # before its first call
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        self.refused("NO_PLAN", doors["wiki"], {"query": "x"})                  # and before its plan is sealed
        self.s.plan("01", PLAN)
        inv = I.Investigation(doors)
        inv.start_round()
        self.assertEqual(inv.run([T.req("wiki", query="x")])[0]["result"], "ran")
        self.assertEqual(len(got), 1)
        self.read("01")
        self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)
        self.refused("RESEARCH_CLOSED", doors["wiki"], {"query": "x"})
        self.refused("UNKNOWN_FIELD", self.s.handlers, "01", {"upload": print})

    def test_k6_no_text_of_a_story_in_an_error_or_the_log(self):
        d = json.loads(json.dumps(T.good()).replace("Stone vs Marsh", CANARY))
        self.opened()
        out = io.StringIO()

        def bad(prompt):
            raise RuntimeError(f"{CANARY} {prompt}")
        import traceback
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for f, a in ((self.s.call, ("RESEARCH", "01", CANARY, bad, CLI)), (self.s.plan, ("01", {**PLAN, "questions": CANARY})),
                         (self.s.plan, ("01", PLAN)), (self.s.plan, ("01", {**PLAN, "central_question": CANARY})),
                         (self.s.extend_plan, ("01", [{"id": CANARY}])), (self.s.freeze, ("01", {**d, CANARY: 1}, T.TEXTS, REVIEW, SPENT)),
                         (self.s.freeze, ("01", d, T.TEXTS, {**REVIEW, "must_have": CANARY}, SPENT)),
                         (self.s.freeze, ("01", d, T.TEXTS, {**REVIEW, CANARY: 1}, SPENT))):
                try:
                    f(*a)
                except M.Stop:
                    traceback.print_exc()
                else:
                    self.assertEqual(a, ("01", PLAN), "not refused")          # the one good plan among them
                    self.read("01")
        self.assertIn("Stop:", out.getvalue())
        self.assertNotIn(CANARY, out.getvalue())
        self.s.resume(self.s.pause_id(), "yes", DAY)
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.s.log("P1_MEASUREMENT story 1 STARTED 1 20"), "P1_MEASUREMENT story 1 STARTED 1 20")
            self.paused("PRIVATE_IN_LOG", self.s.log, f"story 1 {CANARY}")
        self.assertNotIn(CANARY, out.getvalue())

    def test_k6_the_auditors_error_text_stays_inside(self):
        self.ready_to_audit()
        real = subprocess.run

        def broken(args, *a, **kw):
            if args[0] == sys.executable:
                return subprocess.CompletedProcess(args, 1, "", CANARY)
            return real(args, *a, **kw)
        with mock.patch.object(subprocess, "run", broken):
            self.refused("AUDIT_FAILED", self.s.audit, "01", lambda p: self.fail("called"), CLI)

    def test_n1_an_old_story_is_not_new(self):
        nba = self.repo / "nba"
        (nba / "history").mkdir()
        (nba / "runs").mkdir()
        (nba / "history/made.json").write_text(json.dumps([{"headline": "Old  Headline Here", "x": {"url": "https://old.example/1"}}]))
        (nba / "history/l.jsonl").write_text('{"title": "Ledger title"}\nnot json\n')
        with tarfile.open(nba / "runs/r.tar.gz", "w:gz") as tar:
            data = json.dumps({"items": [{"link": "https://old.example/2"}]}).encode()
            info = tarfile.TarInfo("sources/short_1.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for title, link in (("old headline here", "https://a.example/1"), ("Ledger title", "https://a.example/1"), ("fresh", "https://old.example/1"),
                            ("fresh", "https://old.example/2"), ("New story number 0", "https://a.example/1"), ("fresh", "https://new.example/3")):
            rows = stories()
            rows[7] = {"title": title, "links": [link]}
            self.refused("ALREADY_SEEN", self.s.open, rows, new(), MODEL, CLI)
        self.assertEqual(self.s.status(), "NOT_STARTED")

    def test_n2_no_series_without_a_check_by_meaning(self):
        for v in (None, {}, {"verdict": "NEW"}, {"verdict": "DOUBTFUL", "by": "x", "why": "y"}, {"verdict": "NEW", "by": "x", "why": " "}):
            self.refused("NOVELTY_NOT_CHECKED", self.s.open, stories(), {**new(), 4: v}, MODEL, CLI)
        self.assertEqual(self.s.status(), "NOT_STARTED")


class SealedPlan(Base):
    """T6 of docs/P1_RESEARCH_AI.md: what the research must find is written down before it looks."""

    def test_t6_sealed_once_before_the_first_search(self):
        self.opened()
        doors = self.s.handlers("01", {"wiki": lambda p: ["found"]})
        self.refused("OUT_OF_ORDER", self.s.plan, "01", PLAN)                   # not before its first call
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        for f, a in ((doors["wiki"], ({"query": "x"},)), (self.s.freeze, ("01", T.good(), T.TEXTS, REVIEW, SPENT)),
                     (self.s.extend_plan, ("01", [{"id": "m2", "item": "a", "why": "w"}]))):
            self.refused("NO_PLAN", f, *a)
        self.refused("BAD_ANSWER", self.s.plan, "01", {**PLAN, "questions": []})
        self.s.plan("01", PLAN)
        self.assertEqual(doors["wiki"]({"query": "x"}), ["found"])
        self.refused("ALREADY_PLANNED", self.s.plan, "01", C.plan(()))
        self.refused("OUT_OF_ORDER", self.s.plan, "02", PLAN)
        self.assertEqual(self.s._plan(self.s.events(), "01"), PLAN)

    def test_t6_points_are_only_added(self):
        self.opened()
        self.started("01")
        more = {"id": "m2", "item": "the 2024 quarrel", "why": "w"}
        for bad in ([], "m2", [{**more, "id": "m1"}], [more, more], [{"id": "m2"}]):
            self.refused("BAD_ANSWER", self.s.extend_plan, "01", bad)
        self.s.extend_plan("01", [more])
        self.refused("BAD_ANSWER", self.s.extend_plan, "01", [more])
        r = self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)               # a review that forgets the new point
        self.assertEqual((r["unmet"], r["provisional_step"]), ({"B": ["MUST_HAVE_UNMET"]}, "NEXT_WITH_LIMITS"))
        kept = self.s._core("01")["judged"]
        self.assertEqual([m["id"] for m in kept["plan"]["must_have"]], ["m1", "m2"])
        self.assertEqual(M.core_result(T.good(), T.TEXTS, readings(T.good(), T.TEXTS), **kept), r)
        self.paused("AFTER_FREEZE", self.s.extend_plan, "01", [{**more, "id": "m3"}])

    def test_t6_a_field_nobody_knows_stops_the_series(self):
        self.opened()
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        self.paused("UNKNOWN_FIELD", self.s.plan, "01", {**PLAN, "audit": "SUPPORTS"})


class TextsStayOut(Base):
    """Stage 2, W14, W17 and W22-W27 of docs/P1_RESEARCH_AI.md, part III: no article's text is written anywhere, and how it was read is the
    journal's word, not the dossier's."""

    def test_w22_no_series_without_a_store(self):
        bare = M.Series(self.repo)
        self.refused("NO_TEXT_STORE", bare.open, stories(), new(), MODEL, CLI)
        self.assertFalse(self.s.root.exists())
        self.opened()
        self.started("01")
        before = sorted(str(f) for f in self.s.root.rglob("*"))
        for f, a in ((bare.freeze, ("01", T.good(), T.TEXTS, REVIEW, SPENT)),):
            self.refused("NO_TEXT_STORE", f, *a)
        self.assertEqual((sorted(str(f) for f in self.s.root.rglob("*")), self.s.stories()["01"]), (before, "STARTED"))
        self.research_rest()
        for f, a in ((bare.form, (self.picked[0],)), (bare.assess, (self.picked[0], right()))):
            self.refused("NO_TEXT_STORE", f, *a)

    def research_rest(self):
        self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)
        for sid in list(self.s.stories())[1:]:
            self.research(sid)

    def test_w23_w24_the_whole_way_leaves_no_text_behind(self):
        """The rest of a quoted sentence, its neighbour and a paragraph nobody quotes: in no file, no git object, no line of the journal, no log."""
        marks = [f"{CANARY}{x}" for x in ("rest", "beside", "alone")]
        texts = {**T.TEXTS, "s1": T.TEXTS["s1"].replace("in the fourth quarter. ", f"in the fourth quarter and {marks[0]} too. {marks[1]} was there. ") + f"\n{marks[2]} closed it."}
        d = T.good()
        d["sources"][0]["text_sha256"] = D.text_hash(texts["s1"])
        self.opened(10)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            for sid in self.s.stories():
                self.research(sid, d, texts)
            self.assertTrue(all(m in json.dumps(self.s.form(self.picked[0])) for m in marks))        # the owner still sees it all
            for sid in self.picked:
                self.s.assess(sid, right())
            real, asked = self.s.call, []
            with mock.patch.object(self.s, "call", lambda k, s, p, ask, cli: asked.append(p) or real(k, s, p, ask, cli)):
                self.s.audit("01", lambda p: cli_answer(said()), CLI)
            self.s.report()
        self.assertIn(marks[1], asked[0])                                          # and so does the auditor
        folder = self.s.root / "stories/01"
        self.assertEqual({f.name for f in (folder / "core").iterdir()}, {"dossier.json", "readings.json", "judged.json", "result.json", "stamp.json"})
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x")
        objects = subprocess.run("git cat-file --batch-all-objects --batch", shell=True, cwd=self.repo, capture_output=True).stdout
        self.assertIn(b"lazy with the passes in the fourth quarter", objects)       # the citation is there
        files = b"".join(f.read_bytes() for f in self.tmp.rglob("*") if f.is_file())
        for m in marks:
            self.assertFalse(m.encode() in objects + files + out.getvalue().encode(), m)
        stamp = json.loads((folder / "core/stamp.json").read_text())
        self.assertEqual(stamp["texts"], {k: M.sha(v) for k, v in texts.items()})

    def test_w25_gone_or_changed_texts_stop_it_and_are_not_fetched_again(self):
        self.opened(10)
        for sid in self.s.stories():
            self.research(sid)
        sid, keep = self.picked[0], copy.deepcopy(self.store.kept)
        no = lambda p: self.fail("called")  # noqa: E731

        def boom(story):
            raise OSError(CANARY)
        for spoil in (lambda s: self.store.kept.pop(s), lambda s: self.store.kept[s].pop("s3"), lambda s: self.store.kept[s].update(s1=T.TEXTS["s1"] + " "),
                      lambda s: self.store.kept[s].update(s9="x"), lambda s: self.store.kept.update({s: "x"}), lambda s: self.store.kept[s].update(s1=None)):
            self.store.kept = copy.deepcopy(keep)
            spoil(sid)
            self.refused("TEXTS_GONE", self.s.form, sid)
            self.refused("TEXTS_GONE", self.s.assess, sid, right())
        self.store.kept = copy.deepcopy(keep)
        with mock.patch.object(self.store, "get", boom):
            self.refused("TEXTS_GONE", self.s.form, sid)
        for s in self.picked:
            self.s.assess(s, right())
        self.store.kept.pop("07")                                                  # another story's texts stop the audit too, before any call
        self.refused("TEXTS_GONE", self.s.audit, "01", no, CLI)
        self.assertEqual([e for e in self.s.events() if e["event"] == "CALL" and e["data"]["kind"] == "AUDIT"], [])
        self.store.kept = keep
        self.audit("01", said())

    def test_w25_what_cannot_be_read_back_is_not_frozen(self):
        self.opened()
        self.started("01")

        def boom(*a):
            raise OSError(CANARY)
        for name, f in (("put", lambda *a: None), ("put", boom), ("get", boom)):
            with mock.patch.object(self.store, name, f):
                self.refused("TEXTS_GONE", self.s.freeze, "01", T.good(), T.TEXTS, REVIEW, SPENT)
        self.assertEqual((self.s.stories()["01"], (self.s.root / "stories").exists()), ("STARTED", False))
        self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)

    def test_w26_the_code_has_no_store_and_no_writer_of_a_text(self):
        """Changes only with stage 3: until then nothing in src/ can be given to Series as a store."""
        mine = ("dossier", "identity", "investigate", "quote_diff", "measure", "source_reader", "robots", "evidence_audit", "audit_worker", "page_worker")
        for f in mine:
            tree = ast.parse((ROOT / "src" / f"{f}.py").read_text(encoding="utf-8"))
            for c in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
                self.assertFalse({"put", "get"} <= {n.name for n in c.body if isinstance(n, ast.FunctionDef)}, f"{f}.{c.name}")
            if f != "measure":
                calls = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(tree) if isinstance(n, ast.Call)}
                self.assertFalse(calls & {"open", "write_text", "write_bytes", "dump", "mkdir"} - ({"open"} if f == "page_worker" else set()), f)
        opened = [ast.unparse(n) for n in ast.walk(ast.parse((ROOT / "src/page_worker.py").read_text(encoding="utf-8"))) if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) == "open"]
        self.assertEqual(sorted(opened), ["open(f'/proc/{self.run.pid}/statm')", "os.open(os.devnull, os.O_WRONLY)"])        # how much memory it takes; and nowhere
        self.assertNotIn("core/texts", (ROOT / "src/measure.py").read_text(encoding="utf-8"))
        self.assertLessEqual({"source_reader.py", "page_worker.py", "robots.py"}, set(M.PARTS))

    def test_w14_a_text_changed_after_it_was_read(self):
        self.opened()
        self.started("01")
        changed = {**T.TEXTS, "s1": T.TEXTS["s1"].replace("Boston", "boston", 1)}
        d = T.good()
        d["sources"][0]["text_sha256"] = D.text_hash(changed["s1"])
        self.refused("NO_READING", self.s.freeze, "01", d, changed, REVIEW, SPENT)   # nobody ever read this text
        r = self.s.freeze("01", T.good(), changed, REVIEW, SPENT)                   # the dossier names the read one, the text is another
        self.assertEqual((r["unmet"]["A"], r["unmet"]["D"], [x[1] for x in r["mechanical"]]), (["BROKEN_CLAIM"], ["BROKEN_CLAIM"], ["source s1"]))
        other = readings(T.good(), T.TEXTS)
        other["s1"] = {**other["s1"], "text_sha256": D.text_hash("x")}
        r = M.core_result(T.good(), T.TEXTS, other, PLAN, REVIEW, SPENT)            # the record alone names another text
        self.assertEqual((r["completeness"]["A"], [x[1] for x in r["mechanical"]]), (False, ["source s1"]))

    def test_w17_a_source_nobody_read_or_with_another_status(self):
        self.opened()
        self.s.call("RESEARCH", "01", "p", lambda p: cli_answer(), CLI)
        self.s.plan("01", PLAN)
        self.read("01", {k: v for k, v in T.TEXTS.items() if k != "s3"})
        self.refused("NO_READING", self.s.freeze, "01", T.good(), T.TEXTS, REVIEW, SPENT)
        told = T.good()
        told["sources"][0]["status"] = "NO_CUT_FOUND"                              # the author's word has no place in the dossier
        self.refused("BAD_DOSSIER", self.s.freeze, "01", told, T.TEXTS, REVIEW, SPENT)
        door = self.s.handlers("01", {"article_read": lambda p: p["got"]})["article_read"]
        good = T.read_as(T.TEXTS["s3"], "TRANSFER_END_UNPROVEN")
        for got in ([{"text": T.TEXTS["s3"]}], [{"text": T.TEXTS["s3"], "reading": {**good, "status": "NO_CUT_FOUND"}}],
                    [{"text": T.TEXTS["s1"], "reading": good}], None, [], ["x"]):
            self.refused("NO_READING", door, {"link": "s3", "got": got})
        self.read("01", {"s3": T.TEXTS["s3"]}, {"s3": ["TRANSFER_END_UNPROVEN"]})
        self.read("01", {"s3": T.TEXTS["s3"]})                                     # read again without a sign: the stricter record stays
        r = self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)
        self.assertEqual((r["source_limits"], r["provisional_step"]), ([{"sid": "s3", "code": "SOURCE_END_UNPROVEN"}], "NEXT"))
        good_ones = readings(T.good(), T.TEXTS)
        for bad in (None, {}, {k: v for k, v in good_ones.items() if k != "s3"}, {**good_ones, "s9": good_ones["s1"]},
                    {**good_ones, "s1": {**good_ones["s1"], "status": "WHOLE"}}, {**good_ones, "s1": T.read_as(None, "NO_TEXT")}):
            self.refused("NO_READING", M.core_result, T.good(), T.TEXTS, bad, PLAN, REVIEW, SPENT)

    def test_w17_a_failed_link_stays_in_the_journal(self):
        self.opened()
        self.started("01")
        door = self.s.handlers("01", {"article_read": lambda p: [{"reading": T.read_as(None, "BODY_UNFINISHED")}]})["article_read"]
        door({"link": "https://n.example/1"})
        last = self.s.events()[-1]
        self.assertEqual((last["event"], last["data"]["link"], last["data"]["reading"]["reasons"]), ("READ", "https://n.example/1", ["BODY_UNFINISHED"]))

    def test_an_article_that_arrives_after_the_story_closed(self):
        self.opened()
        self.started("01")

        def late(p):
            self.s.freeze("01", T.good(), T.TEXTS, REVIEW, SPENT)
            return [{"text": "x y", "reading": T.read_as("x y")}]
        self.refused("RESEARCH_CLOSED", self.s.handlers("01", {"article_read": late})["article_read"], {"link": "s9"})


class CoreResult(Base):
    @staticmethod
    def core_(d, *judged):
        return M.core_result(d, T.TEXTS, readings(d, T.TEXTS), *judged)

    def test_the_level_half_is_computed_not_told(self):
        d = T.good()
        self.assertTrue(self.core_(d, PLAN, REVIEW, SPENT)["completeness"]["D"])
        d["evidence"][1]["type"] = "FACT"                                      # SINGLE told as a FACT
        r = self.core_(d, PLAN, C.review(angle={"index": 1}), SPENT)
        self.assertEqual((r["completeness"]["D"], r["provisional_step"]), (False, "SWITCH_ANGLE"))     # the first angle is sound
        self.assertTrue(self.core_(d, PLAN, REVIEW, SPENT)["completeness"]["D"])      # the other angle does not stand on it
        d["angles"][0]["eids"] = ["e3"]                                        # through its premise it does
        r = self.core_(d, PLAN, REVIEW, SPENT)
        self.assertEqual((r["completeness"]["D"], r["provisional_step"]), (False, "REJECT"))

    def test_never_complete_and_never_executable(self):
        r = self.core_(T.good(), PLAN, REVIEW, SPENT)
        self.assertEqual((r["missing"], r["research"], r["reasons"], r["executable"], r["label"], r["mechanical"]),
                         ([], "INSUFFICIENT", ["AUDIT_NOT_VALIDATED"], False, "UNVALIDATED", []))
        self.assertTrue(r["open_questions"])

    def test_counters_of_a_wrong_shape_are_refused(self):
        for spent, why in ((None, "UNKNOWN_FIELD"), ({**SPENT, "other_confirmed_angle": True}, "UNKNOWN_FIELD"),
                           ({k: v for k, v in SPENT.items() if k != "stopped"}, "UNKNOWN_FIELD"), ({**SPENT, "gap_requests": "1", "story_extra": 0}, "BAD_ANSWER")):
            self.refused(why, self.core_, T.good(), PLAN, C.review({"eids": []}), spent)

    def test_an_unfinished_research_is_not_frozen(self):
        self.opened()
        self.started("01")
        open_ = C.review({"status": "OPEN", "eids": [], "unanswered": []})
        self.refused("RESEARCH_OPEN", self.s.freeze, "01", T.good(), T.TEXTS, open_, {**SPENT, "gap_requests": 1, "story_extra": 0, "run_extra": 0})
        self.assertEqual(self.s.stories()["01"], "STARTED")


class Rehearsal(Base):
    def test_a_whole_series_with_one_stop(self):
        """20 stories from the first call to the report, 3 of them deferred, one deliberate stop, on invented answers."""
        self.opened()
        for i, sid in enumerate(sorted(self.s.stories()), 1):
            if i in (4, 9, 15):
                self.s.call("RESEARCH", sid, "p", lambda p: cli_answer(), CLI)
                self.s.defer(sid, "CLAUDE_LIMIT")
                continue
            if i == 11:
                self.version = {**VERSION, "commit": "e" * 40}
                self.paused("VERSION_CHANGED", self.s.call, "RESEARCH", sid, "p", lambda p: self.fail("called"), CLI)
                self.version = dict(VERSION)
                self.s.resume(self.s.pause_id(), "yes, the old version is back", DAY)
            self.research(sid)
        before = self.core()
        for sid in self.picked:
            if self.s.stories()[sid] == "FROZEN":
                self.assertEqual(self.s.form(sid)["story"], sid)
                self.s.assess(sid, right())
        for sid, state in sorted(self.s.stories().items()):
            if state != "DEFERRED":
                self.audit(sid, said(e1="STRETCHED"))
        self.assertEqual(self.core(), before)
        self.assertEqual(self.s.status(), "COMPLETED")
        r = self.s.report()
        self.assertEqual([k for k, v in r.items() if isinstance(v, dict)], ["technical", "research", "auditor"])
        self.assertEqual(r["technical"]["stories"], {"AUDITED": 17, "DEFERRED": 3})
        self.assertEqual((r["technical"]["started"], r["technical"]["calls"], r["technical"]["pauses"]), (20, 37, ["VERSION_CHANGED"]))
        self.assertEqual(r["research"]["research"], {"INSUFFICIENT": 17})
        self.assertEqual(r["auditor"]["verdicts"], {"STRETCHED": 17, "SUPPORTS": 17, "VALID": 17})
        self.assertIn("false_alarms", r["insufficient"])
        self.assertNotIn('"PASS"', json.dumps(r))
        for sid in ("01", "20"):
            self.refused("OUT_OF_ORDER", self.s.call, "RESEARCH", sid, "p", lambda p: self.fail("called"), CLI)
        self.assertEqual(clean_env.MODEL_CALLS, [])


if __name__ == "__main__":
    unittest.main()
