"""Tests for scripts/project_knowledge.py. Everything here is made up (this repository is public):
the private files only follow the state repo's formats, and the public tier is built from a small
throwaway git repository shaped like this one, so the tests need no history of their own (CI
checkouts are shallow). One test reads this repository's real history and is skipped when it
is shallow."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))   # also when run by name
import clean_env  # noqa: F401,E402  D90d: the tests see the code's defaults, here and on GitHub

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import project_knowledge as pk  # noqa: E402

PUBLIC = {   # the made-up public repository, in the code repo's shapes
    "tests/test_regressions.py": '''"""Regression tests (made up).

 151. D108 (made up, class P1): a line's own non-sports man is searched in his category page.
 150. D106 (made up): the line's own man by meaning.
"""
import unittest


class TestSearchScope(unittest.TestCase):
    """151. D108: a non-sports man is searched in his own category page (class P1)."""

    def test_scope(self):
        pass
''',
    ".github/workflows/collect.yml": ('name: collect\nenv:\n  CLAUDE_CODE_VERSION: "2.1.322"\n  CLAUDE_MODEL: claude-sonnet-5-5\n'
                                      '  GRAPHIFY_VERSION: "0.9.124"\n'),
    "requirements.txt": "numpy\nfeedparser==6.0.11\n",
    "src/media.py": 'MODEL = "claude-haiku-5-5"\n\n\ndef search_scope(line):\n    return line\n',
    "docs/OPERATIONS.md": ("# გზამკვლევი\n\n## საიდან მოდის სურათები\n\n- **Wikimedia Commons:** ძებნა და მოთამაშის საკუთარი "
                           "კატეგორია.\n\n## დაბრუნება (rollback)\n\n- **სასწრაფო გაჩერება:** Actions → Disable workflow.\n"),
}

PRIVATE = {
    "DECISIONS.md": """# DECISIONS - made-up test copy

## A. Backlog items done
B0. DONE 2026-11-11: the first run made one Short.
    Verified working: the voice and the end card.

## B. Status history
Run 111 (2026-11-12): two Shorts, both PASS.
Run 112 (2026-11-13): one Short held for a wrong picture.

## C. Decisions and changes, in order (D-numbers)
- D108 DONE 2026-12-01 ({d108}, class P1, test 151): the coach's wife is searched in her own
  category page, always among the four, only alone.
- D201 DONE 2026-12-06 (class F1): ფაქტები სიტყვასიტყვით: the fact sheet keeps the café's quotes
  word for word.

## D. Every code commit, oldest first
- 2026-11-11 abc1234 SECRET-GIT-COPY this copied commit line is never a source

## E. The two first chats, read in full
- t12: OLD-CHAT-DIGEST this line from an old chat is never a source
""",
    "PROJECT.md": """# PROJECT - made-up test copy

## 1. How the owner works (made-up permanent rules)

Owner: Test Person, a made-up owner who lives in a made-up town for this test.
- ALWAYS ANSWER IN GEORGIAN when he writes Georgian (his rule 2026-11-20).

## 2. The channel
- Not indexed: channel facts.

## 4. Choices made (made up: accepted and rejected)

Accepted:
- The vendored skills stay unedited (his rule).
Rejected:
- A paid stock-photo service: everything must be free.

## 6. Old fixes (made-up lessons)
- v24: never tighten a filter without checking every fallback path.
""",
    "FAILURE_CLASSES.md": """# Failure classes

| class | invariant | guard | cases |
|---|---|---|---|
| P1 who is in the picture | a line's picture shows the person the line is about | media.py | D108 |
""",
    "DEFERRED.md": """# DEFERRED

## Open

D202 (added 2026-12-06): retry the picture search for coaches when Commons has nothing.
    Return when: the next run with a coach.
""",
    "CLAUDE.md": """# ASK BEFORE ANY RULE OF MY OWN (a made-up strict rule, 2026-11-14)
Every detail he did not state himself is a decision for him.

# THE FILES ARE THE ONLY MEMORY (his strict permanent rule, 2026-11-24)
Nothing is looked up in old chats.
""",
    "HANDOFF.md": """# HANDOFF

## B1. Running right now
D202 is the next step; a run is going.
""",
}
SECRET = "Owner: Test Person, a made-up owner who lives in a made-up town for this test."


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false",
                           *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def make_public_repo():
    """The made-up public repository: the files, then a D106 and a D108 commit on src/media.py."""
    repo = Path(tempfile.mkdtemp(prefix="knowledge-public-"))
    git(repo, "init", "-q")
    for name, text in PUBLIC.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A"), git(repo, "commit", "-qm", "the files")
    (repo / "src/media.py").write_text(PUBLIC["src/media.py"] + "\n# by meaning\n", encoding="utf-8")
    git(repo, "commit", "-qam", "D106: the line's own man by meaning (test 150)")
    (repo / "src/media.py").write_text(PUBLIC["src/media.py"] + "\n# by meaning\n# own category page\n", encoding="utf-8")
    git(repo, "commit", "-qam", "D108: a line's own non-sports man is searched in his category page (test 151)")
    return repo, git(repo, "rev-parse", "--short=7", "HEAD")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.d108 = make_public_repo()
        cls.out = Path(tempfile.mkdtemp(prefix="knowledge-out-"))
        cls.public = pk.build_public(cls.root, cls.out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)
        shutil.rmtree(cls.root, ignore_errors=True)

    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix="knowledge-private-"))
        self.addCleanup(shutil.rmtree, self.private, True)
        for name, text in PRIVATE.items():
            (self.private / name).write_text(text.replace("{d108}", self.d108), encoding="utf-8")
        self.report = pk.build_private(self.private)

    def records(self, tier="private"):
        path = (self.private / pk.PRIVATE_OUT) if tier == "private" else (self.out / pk.PUBLIC_OUT)
        return json.loads(path.read_text(encoding="utf-8"))["records"]

    def kb(self):
        return pk.Knowledge(self.root, self.out, self.private, graph=self.root / "no-graph.json")

    def ids(self, result):
        return [b["id"] for b in result["records"] + result["linked"]]


class TestIndex(Base):
    def test_what_is_indexed(self):
        r = self.records()
        kinds = {(x["kind"], x["key"]) for x in r.values()}
        self.assertTrue({("decision", "C:D108"), ("decision", "C:D201"), ("decision", "A:B0"), ("failure_class", "P1"),
                         ("deferred", "DEFERRED:D202")} <= kinds, kinds)
        self.assertEqual(r["private:decision:C:D108"]["refs"], {"classes": ["P1"], "commits": [self.d108],
                                                                "decisions": ["D108"], "tests": [151]})
        self.assertEqual(sorted(x["status"] for x in r.values() if x["kind"] == "decision_log"), ["accepted", "rejected"])
        self.assertEqual({x["kind"] for x in r.values()},
                         {"decision", "history", "rule", "decision_log", "lesson", "failure_class", "deferred", "state"})
        self.assertTrue(all(x["standing"] for x in r.values() if x["source"]["file"] == "CLAUDE.md"))
        pub = self.records("public")
        self.assertEqual({x["kind"] for x in pub.values()}, {"commit", "regression", "pin", "guide"})
        self.assertEqual(pub["public:pin:.github/workflows/collect.yml:CLAUDE_CODE_VERSION"]["value"], "2.1.322")
        self.assertEqual(pub["public:pin:.github/workflows/collect.yml:GRAPHIFY_VERSION"]["value"], "0.9.124")
        self.assertIn("public:pin:src/media.py:claude-haiku-5-5:L1", pub)
        self.assertEqual(pub[f"public:commit:{self.d108}"]["files"], ["src/media.py"])
        test151 = pub["public:regression:test:151"]
        lines = PUBLIC["tests/test_regressions.py"].split("\n")
        self.assertEqual(test151["test_class"], "TestSearchScope")
        self.assertTrue(lines[test151["code_lines"][0] - 1].startswith("class TestSearchScope("))

    def test_old_chats_and_the_git_copy_are_not_sources(self):
        text = json.dumps(self.records(), ensure_ascii=False)
        self.assertNotIn("OLD-CHAT-DIGEST", text)
        self.assertNotIn("SECRET-GIT-COPY", text)
        lines = PRIVATE["DECISIONS.md"].split("\n")
        d_start = next(i for i, l in enumerate(lines) if l.startswith("## D.")) + 1
        self.assertTrue(all(x["source"]["lines"][0] < d_start for x in self.records().values()
                            if x["source"]["file"] == "DECISIONS.md"))
        self.assertFalse(any("Owner:" in x["title"] or "channel facts" in x["title"] for x in self.records().values()))

    def test_records_point_and_do_not_copy(self):
        for x in list(self.records().values()) + list(self.records("public").values()):
            src = x["source"]
            if src.get("commit"):
                continue
            base = self.private if x["tier"] == "private" else self.root
            lines = (base / src["file"]).read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
            a, b = src["lines"]
            self.assertEqual(src["sha256"], pk.digest("\n".join(lines[a - 1:b])), x["id"])
            self.assertLessEqual(len(x["title"]), 180)
            rest = [l.strip() for l in lines[a:b] if len(l.strip()) > 12]
            if rest:                # the text after the first line is not in the index
                self.assertNotIn(rest[-1], json.dumps(x, ensure_ascii=False), x["id"])

    def test_handoff_is_current_state_only(self):
        result = self.kb().query("what is the next step for D202")
        self.assertTrue(all(b["kind"] != "state" for b in result["records"] + result["linked"]))
        self.assertEqual([b["kind"] for b in result["current_state"]], ["state"])
        self.assertTrue(result["current_state"][0]["temporary"])
        self.assertTrue(all(not x.get("standing") for x in self.records().values() if x["kind"] == "state"))


class TestPrivacy(Base):
    def test_tiers_never_mix(self):
        self.assertTrue(all(i.startswith("public:") and x["tier"] == "public" for i, x in self.records("public").items()))
        self.assertTrue(all(i.startswith("private:") for i in self.records()))
        public_text = (self.out / pk.PUBLIC_OUT).read_text(encoding="utf-8")
        for secret in ("Test Person", "coach's wife", "ფაქტები სიტყვასიტყვით", "ASK BEFORE ANY RULE"):
            self.assertNotIn(secret, public_text)
        self.assertEqual(pk.check_public([self.out / pk.PUBLIC_OUT], self.private, self.root), [])

    def test_a_public_artifact_with_private_knowledge_is_caught(self):
        graph = self.out / "graph.json"
        graph.write_text(json.dumps({"nodes": [{"id": "x", "label": SECRET}]}), encoding="utf-8")
        self.addCleanup(graph.unlink)
        self.assertEqual(len(pk.check_public([graph], self.private, self.root)), 1)
        tier = "pri" + "vate"        # built here, so this public file carries no private-record marker itself
        graph.write_text(json.dumps({"records": {f"{tier}:rule:x": {"tier": tier}}}), encoding="utf-8")
        self.assertIn("a private record", pk.check_public([graph], None, self.root)[0])   # caught without the files too

    def test_publish_refuses(self):
        import graphify_sync as sync
        work = Path(tempfile.mkdtemp(prefix="publish-"))
        self.addCleanup(shutil.rmtree, work, True)
        (work / "graphify-out").mkdir()
        (work / "graphify-out" / "graph.json").write_text(json.dumps({"nodes": [{"id": "x", "label": SECRET}]}),
                                                          encoding="utf-8")
        real_run, cwd = subprocess.run, os.getcwd()

        def no_crlf(args, *a, **kw):
            if args[:2] == ["git", "config"]:
                return subprocess.CompletedProcess(args, 0, stdout="false\n", stderr="")
            return real_run(args, *a, **kw)
        os.chdir(work)
        try:
            with mock.patch.dict(os.environ, {"GRAPHIFY_PRIVATE_DIR": str(self.private)}), \
                    mock.patch.object(sync.subprocess, "run", no_crlf), \
                    mock.patch.object(sync, "git", side_effect=AssertionError("git must not run")):
                with self.assertRaises(SystemExit) as ctx:
                    sync.publish()
        finally:
            os.chdir(cwd)
        self.assertIn("refusing to publish private knowledge", str(ctx.exception))

    def test_the_private_folder_stays_outside_the_repository(self):
        for inside in (self.out / "private", self.root / "private", self.root):
            with self.subTest(inside=inside), self.assertRaises(SystemExit):
                pk.main(["build", "--private", str(inside), "--out", str(self.out), "--root", str(self.root)])
        if "NBA_RUMORS_PRIVATE_DIR" not in os.environ:
            self.assertEqual(pk.DEFAULT_PRIVATE, Path.home() / ".nba-rumors-private")

    def test_check_staged(self):
        repo = Path(tempfile.mkdtemp(prefix="staged-"))
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q")
        (repo / "notes.md").write_text("A public line that is fine to commit.\n", encoding="utf-8")
        git(repo, "add", "notes.md")
        self.assertEqual(pk.check_staged(repo, self.private), [])
        (repo / "notes.md").write_text(f"Some text.\n{SECRET}\n", encoding="utf-8")
        git(repo, "add", "notes.md")
        self.assertIn("line(s) of the private files", pk.check_staged(repo, self.private)[0])
        git(repo, "reset", "-q")
        (repo / "x").mkdir()
        (repo / "x" / pk.PRIVATE_OUT).write_text('{"tier": "public"}', encoding="utf-8")
        git(repo, "add", "x")
        self.assertIn("a private index is never committed", pk.check_staged(repo, None)[0])


class TestGeorgianAndUnicode(Base):
    def test_georgian_query_finds_georgian_records(self):
        result = self.kb().query("ფაქტები სიტყვასიტყვით")
        self.assertEqual(result["records"][0]["id"], "private:decision:C:D201")
        guide = self.kb().query("საიდან მოდის სურათები")
        self.assertIn("public:guide", guide["records"][0]["id"])
        self.assertIn("სურათები", guide["records"][0]["title"])

    def test_inflected_forms_meet(self):
        guide = self.kb().query("სურათების წყარო")           # genitive of "pictures"
        self.assertEqual(guide["records"][0]["title"], "საიდან მოდის სურათები")
        self.assertIn("private:decision:C:D108", self.ids(self.kb().query("searching in the categories of a coach")))

    def test_unicode_forms_match(self):
        result = self.kb().query("the café quotes word for word")
        self.assertIn("private:decision:C:D201", [b["id"] for b in result["records"][:2]])


class TestIncremental(Base):
    def test_only_changed_files_are_parsed(self):
        again = pk.build_private(self.private)
        self.assertEqual((again["parsed"], again["added"], again["changed"], again["removed"]), ([], [], [], []))
        self.assertEqual(len(again["reused"]), len(PRIVATE))
        p = self.private / "DECISIONS.md"
        text = p.read_text(encoding="utf-8")
        p.write_text(text.replace("## D. Every", "- D203 DONE 2026-12-07 (class Q1): a new decision.\n\n## D. Every"), encoding="utf-8")
        r = pk.build_private(self.private)
        self.assertEqual((r["parsed"], r["added"]), (["DECISIONS.md"], ["private:decision:C:D203"]))
        p.write_text(p.read_text(encoding="utf-8").replace("only alone.", "only alone, now edited."), encoding="utf-8")
        self.assertIn("private:decision:C:D108", pk.build_private(self.private)["changed"])
        p.write_text(p.read_text(encoding="utf-8").replace("- D201 DONE", "D201 was dropped"), encoding="utf-8")
        self.assertIn("private:decision:C:D201", pk.build_private(self.private)["removed"])

    def test_only_new_commits_are_read(self):
        repo, _ = make_public_repo()
        out = Path(tempfile.mkdtemp(prefix="knowledge-incr-"))
        self.addCleanup(shutil.rmtree, repo, True)
        self.addCleanup(shutil.rmtree, out, True)
        self.assertEqual(pk.build_public(repo, out)["commits_parsed"], 3)
        (repo / "a.txt").write_text("x", encoding="utf-8")
        git(repo, "add", "-A"), git(repo, "commit", "-qm", "D301: second")
        second = pk.build_public(repo, out)
        self.assertEqual((second["commits_parsed"], second["parsed"]), (1, []))

    def test_a_shallow_checkout_keeps_the_commits_it_cannot_see(self):
        repo, _ = make_public_repo()
        out = Path(tempfile.mkdtemp(prefix="knowledge-shallow-"))
        shallow = Path(tempfile.mkdtemp(prefix="knowledge-shallow-clone-"))
        for p in (repo, out, shallow):
            self.addCleanup(shutil.rmtree, p, True)
        pk.build_public(repo, out)
        before = {i: r for i, r in json.loads((out / pk.PUBLIC_OUT).read_text(encoding="utf-8"))["records"].items()
                  if r["kind"] == "commit"}
        (repo / "b.txt").write_text("y", encoding="utf-8")
        git(repo, "add", "-A"), git(repo, "commit", "-qm", "D302: after the index")
        subprocess.run(["git", "clone", "-q", "--depth", "2", f"file://{repo.as_posix()}", str(shallow / "c")], check=True)
        report = pk.build_public(shallow / "c", out)
        after = {i: r for i, r in json.loads((out / pk.PUBLIC_OUT).read_text(encoding="utf-8"))["records"].items()
                 if r["kind"] == "commit"}
        self.assertTrue(report["shallow"])
        self.assertEqual(set(before) - set(after), set())                       # nothing lost
        self.assertEqual({i: after[i] for i in before}, before)                  # nothing rewritten
        new = [r for i, r in after.items() if i not in before]
        self.assertEqual([r["files"] for r in new], [["b.txt"]])


class TestRetrieval(Base):
    def test_a_task_reaches_its_decisions_commits_tests_and_code(self):
        result = self.kb().query("a coach's wife gets another man's photo: fix the picture search", files=["src/media.py"])
        for want in ("private:decision:C:D108", f"public:commit:{self.d108}", "private:failure_class:P1"):
            self.assertIn(want, self.ids(result))
        self.assertIn("ASK BEFORE ANY RULE OF MY OWN (a made-up strict rule, 2026-11-14)",
                      [b["title"] for b in result["standing_rules"]])
        d108 = next(b for b in result["records"] + result["linked"] if b["id"] == "private:decision:C:D108")
        text = PRIVATE["DECISIONS.md"].split("\n")
        first = text.index(next(l for l in text if l.startswith("- D108"))) + 1
        self.assertEqual(d108["read"], f"nba-rumors-state:DECISIONS.md:L{first}-L{first + 1}")

    def test_a_decision_number_brings_its_regression_test(self):
        result = self.kb().query("D108 test 151")
        tests = {b["id"]: b for b in result["records"] + result["linked"] if b["kind"] == "regression"}
        self.assertEqual(tests["public:regression:test:151"]["test_class"], "TestSearchScope")

    def test_the_answer_is_small(self):
        text = pk.render(self.kb().query("why are the vendored skills not edited"))
        self.assertLess(len(text), 8000)
        self.assertIn("read nba-rumors-state:PROJECT.md:L", text)


class TestThisRepository(unittest.TestCase):
    def test_real_history_links_decisions_to_code(self):
        if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--is-shallow-repository"], capture_output=True,
                          text=True).stdout.strip() != "false":
            self.skipTest("a shallow checkout has no history to read")
        if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", "fe89f4a^{commit}"]).returncode:
            self.skipTest("this checkout does not have commit fe89f4a")
        out = Path(tempfile.mkdtemp(prefix="knowledge-real-"))
        self.addCleanup(shutil.rmtree, out, True)
        pk.build_public(ROOT, out)
        recs = json.loads((out / pk.PUBLIC_OUT).read_text(encoding="utf-8"))["records"]
        self.assertIn("src/media.py", recs["public:commit:fe89f4a"]["files"])
        self.assertEqual(recs["public:commit:fe89f4a"]["refs"]["decisions"], ["D108"])


if __name__ == "__main__":
    unittest.main()
