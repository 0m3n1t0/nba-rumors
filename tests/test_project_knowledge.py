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
        if "NBA_RUMORS_PRIVATE_DIR" not in os.environ:     # a temporary working copy, never a kept one
            self.assertEqual(pk.DEFAULT_PRIVATE, Path(tempfile.gettempdir()) / "nba-rumors-private")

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


class FakeState:
    """The state repo's main on a made-up GitHub: a real bare git repository (push writes to it
    with git), and the read-only API calls pull makes, answered from it."""

    def __init__(self, files):
        self.dir = Path(tempfile.mkdtemp(prefix="state-remote-"))
        self.url = (self.dir / "r.git").as_uri()
        self.git("init", "-q", "--bare", str(self.dir / "r.git"), bare=False)
        for name, data in files.items():
            self.edit(name, data)

    def git(self, *args, data=None, bare=True, env=None):
        pre = ["git", "--git-dir", str(self.dir / "r.git")] if bare else ["git"]
        return subprocess.run([*pre, *args], input=data, capture_output=True, check=True,
                              env={**os.environ, **(env or {})}).stdout

    @property
    def main(self):
        return self.git("rev-parse", "refs/heads/main").decode().strip()

    def tree(self, rev="refs/heads/main"):
        out = {}
        for line in self.git("ls-tree", rev).decode().splitlines():
            meta, name = line.split("\t", 1)
            out[name] = meta.split()[2]
        return out

    def files(self):
        return {f: self.git("cat-file", "blob", b) for f, b in self.tree().items()}

    def edit(self, name, data):              # someone else (a run, another session) commits on main
        index = {"GIT_INDEX_FILE": str(self.dir / "index")}
        try:
            parent = ["-p", self.main]
            self.git("read-tree", self.main, env=index)
        except subprocess.CalledProcessError:
            parent = []
        sha = self.git("hash-object", "-w", "--stdin", data=data).decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{sha},{name}", env=index)
        tree = self.git("write-tree", env=index).decode().strip()
        commit = self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit-tree", tree,
                          *parent, "-m", f"edit {name}").decode().strip()
        self.git("update-ref", "refs/heads/main", commit)

    def __call__(self, path, method="GET", body=None, raw=False):     # the read-only API pull uses
        assert method == "GET", f"no API write: {method} {path}"
        kind, _, rest = path.partition("/")[2].partition("/")
        if kind == "ref":
            return {"object": {"sha": self.main}}
        if kind == "commits":
            return {"tree": {"sha": self.git("rev-parse", f"{rest}^{{tree}}").decode().strip()}}
        if kind == "trees":
            return {"tree": [{"path": f, "sha": b, "mode": "100644", "type": "blob"} for f, b in self.tree(rest).items()]}
        if kind == "blobs":
            import base64
            return {"content": base64.b64encode(self.git("cat-file", "blob", rest)).decode()}
        raise AssertionError(f"unexpected call {method} {path}")


class TestStateRepo(unittest.TestCase):
    """GitHub is the one persistent source: pull makes a working copy, push writes a change back as
    one commit and never over a change made on GitHub meanwhile, clean never drops an unpushed one."""

    def setUp(self):
        self.state = FakeState({"HANDOFF.md": b"state 1\n", "DECISIONS.md": b"decisions 1\n", "README.md": b"r\n"})
        self.addCleanup(shutil.rmtree, self.state.dir, True)
        for patcher in (mock.patch.object(pk, "gh", self.state), mock.patch.object(pk, "STATE_URL", self.state.url),
                        mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                                                     "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.dir = Path(tempfile.mkdtemp(prefix="state-copy-")) / "nba-rumors-private"
        self.addCleanup(shutil.rmtree, self.dir.parent, True)
        self.assertEqual(pk.pull(self.dir), [])

    def test_pull_copies_only_the_knowledge_files_and_records_their_blobs(self):
        self.assertEqual((self.dir / "HANDOFF.md").read_bytes(), b"state 1\n")
        self.assertFalse((self.dir / "README.md").exists())
        self.assertEqual(pk.pulled_of(self.dir)["HANDOFF.md"], pk.blob_sha(b"state 1\n"))
        self.assertEqual(pk.unpushed(self.dir), ([], []))

    def test_push_writes_back_one_commit_on_main(self):
        start = self.state.main
        (self.dir / "HANDOFF.md").write_bytes(b"state 2\n")
        (self.dir / "DECISIONS.md").write_bytes(b"decisions 2\n")
        files, commit = pk.push(self.dir, "Knowledge: D110")
        self.assertEqual(files, ["DECISIONS.md", "HANDOFF.md"])
        self.assertEqual(self.state.main, commit)
        self.assertEqual(self.state.git("rev-parse", f"{commit}^").decode().strip(), start)
        self.assertEqual(self.state.git("log", "-1", "--format=%B", commit).decode().strip(), "Knowledge: D110")
        self.assertEqual(self.state.files(), {"HANDOFF.md": b"state 2\n", "DECISIONS.md": b"decisions 2\n", "README.md": b"r\n"})
        self.assertEqual(pk.push(self.dir, "again"), ([], None))

    def test_pull_never_overwrites_an_unpushed_change(self):
        (self.dir / "HANDOFF.md").write_bytes(b"mine, not pushed\n")
        self.state.edit("DECISIONS.md", b"decisions from a run\n")
        self.assertEqual(pk.pull(self.dir), ["HANDOFF.md"])
        self.assertEqual((self.dir / "HANDOFF.md").read_bytes(), b"mine, not pushed\n")
        self.assertEqual((self.dir / "DECISIONS.md").read_bytes(), b"decisions from a run\n")

    def test_a_change_made_on_github_since_the_pull_is_never_overwritten(self):
        (self.dir / "HANDOFF.md").write_bytes(b"mine\n")
        self.state.edit("HANDOFF.md", b"theirs\n")
        before = self.state.main
        with self.assertRaises(SystemExit) as ctx:
            pk.push(self.dir, "x")
        self.assertIn("HANDOFF.md", str(ctx.exception))
        self.assertEqual((self.state.main, (self.dir / "HANDOFF.md.remote").read_bytes()), (before, b"theirs\n"))
        with self.assertRaises(SystemExit):              # not until the GitHub version is merged in
            pk.push(self.dir, "x")
        (self.dir / "HANDOFF.md").write_bytes(b"theirs\nmine\n")
        (self.dir / "HANDOFF.md.remote").unlink()
        pk.push(self.dir, "merged")
        self.assertEqual(self.state.files()["HANDOFF.md"], b"theirs\nmine\n")

    def test_other_files_changed_on_github_are_kept(self):
        self.state.edit("DECISIONS.md", b"decisions from a run\n")
        (self.dir / "HANDOFF.md").write_bytes(b"state 2\n")
        pk.push(self.dir, "x")
        self.assertEqual(self.state.files()["DECISIONS.md"], b"decisions from a run\n")
        self.assertEqual(self.state.files()["HANDOFF.md"], b"state 2\n")

    def test_main_moving_during_the_push_is_read_again(self):
        (self.dir / "HANDOFF.md").write_bytes(b"state 2\n")
        real, moved = pk.state_git, []

        def racing(private_dir, *args, **kw):    # a run saves its state just before the first push
            if args[0] == "push" and not moved:
                moved.append(self.state.edit("README.md", b"a run saved\n"))
            return real(private_dir, *args, **kw)
        with mock.patch.object(pk, "state_git", racing):
            pk.push(self.dir, "x")
        self.assertEqual(self.state.files(), {"HANDOFF.md": b"state 2\n", "DECISIONS.md": b"decisions 1\n",
                                              "README.md": b"a run saved\n"})

    def test_clean_keeps_an_unpushed_change_and_removes_only_its_own_files(self):
        (self.dir / "HANDOFF.md").write_bytes(b"state 2\n")
        self.assertEqual(pk.clean(self.dir), ["HANDOFF.md"])
        self.assertTrue((self.dir / "HANDOFF.md").is_file())
        pk.push(self.dir, "x")
        (self.dir / "hooks").mkdir()
        (self.dir / "hooks" / "georgian_only.py").write_text("x")
        self.assertEqual(pk.clean(self.dir), [])
        self.assertFalse(self.dir.exists())                  # the write-back repository went with it
        pk.pull(self.dir)
        (self.dir / "someone-elses.txt").write_text("x")
        pk.clean(self.dir)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["someone-elses.txt"])

    def test_no_access_says_what_to_do(self):
        with mock.patch.object(pk, "gh", side_effect=pk.GhError("HTTP 403")), self.assertRaises(SystemExit) as ctx:
            pk.pull(self.dir)
        self.assertIn("attached to the session", str(ctx.exception))

    def test_push_needs_a_message(self):
        with self.assertRaises(SystemExit):
            pk.main(["push", "--private", str(self.dir)])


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


class TestStopWarnsOnUnpushed(unittest.TestCase):
    """153. D113 (his answer 2026-12-08, class R1): the Stop hook warns at the end of every reply
    while a private change is not written back to the state repo (a changed file, a FILE.remote);
    the Georgian hook's own answer, a block included, is kept; a clean copy says nothing."""

    HOOK = ROOT / "scripts" / "session_hooks.py"
    extra = ()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="stop-warn-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        (self.dir / "HANDOFF.md").write_bytes(b"secret state line\n")
        pk.save_pulled(self.dir, {"HANDOFF.md": pk.blob_sha(b"secret state line\n")})

    def georgian(self, output):               # a stand-in for the state repo's georgian_only.py
        (self.dir / "hooks").mkdir(exist_ok=True)
        (self.dir / "hooks" / "georgian_only.py").write_text(
            f"import sys\nsys.stdin.read()\nsys.stdout.write({output!r})\n", encoding="utf-8")

    def stop(self, cloud=True):
        env = dict(os.environ, NBA_RUMORS_PRIVATE_DIR=str(self.dir), CLAUDE_CODE_REMOTE="true" if cloud else "",
                   CLAUDE_PROJECT_DIR="", TMPDIR=str(self.dir))
        p = subprocess.run([sys.executable, str(self.HOOK), "stop", *self.extra],
                           input=b'{"hook_event_name": "Stop"}',
                           capture_output=True, env=env, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.decode("utf-8")

    def test_a_clean_copy_says_nothing(self):
        self.georgian("")
        self.assertEqual(self.stop(), "")

    def test_a_changed_file_is_named_never_its_text(self):
        self.georgian("")
        (self.dir / "HANDOFF.md").write_bytes(b"secret state line 2\n")
        msg = json.loads(self.stop())["systemMessage"]
        self.assertIn("HANDOFF.md", msg)
        self.assertIn("project_knowledge.py push", msg)
        self.assertNotIn("secret", msg)

    def test_a_conflict_copy_is_named(self):
        self.georgian("")
        (self.dir / "DECISIONS.md.remote").write_bytes(b"x\n")
        self.assertIn("DECISIONS.md.remote", json.loads(self.stop())["systemMessage"])

    def test_the_georgian_block_is_kept_beside_the_warning(self):
        self.georgian('{"decision": "block", "reason": "STOP: English"}')
        (self.dir / "HANDOFF.md").write_bytes(b"changed\n")
        answer = json.loads(self.stop())
        self.assertEqual((answer["decision"], answer["reason"]), ("block", "STOP: English"))
        self.assertIn("HANDOFF.md", answer["systemMessage"])

    def test_the_georgian_block_alone_is_passed_on_unchanged(self):
        self.georgian('{"decision": "block", "reason": "STOP: English"}')
        self.assertEqual(self.stop(), '{"decision": "block", "reason": "STOP: English"}')

    def test_outside_the_cloud_the_warning_still_comes(self):
        self.georgian('{"decision": "block", "reason": "never run here"}')
        (self.dir / "HANDOFF.md").write_bytes(b"changed\n")
        self.assertEqual(list(json.loads(self.stop(cloud=False))), ["systemMessage"])


class TestOneHookCopyPerSession(unittest.TestCase):
    """154. D114 c (his request 2026-12-08, class R1): in a session whose project is this repository
    both the project copy (`--project`) and the setup script's user-settings copy load; the user
    copy steps aside there. Where the project is elsewhere (both repos via --add-dir: the project
    settings are not loaded) the user copy runs. Every call leaves a line in the hook log."""

    HOOK = ROOT / "scripts" / "session_hooks.py"

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="hook-copy-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        priv = self.dir / "private"
        priv.mkdir()
        (priv / "HANDOFF.md").write_bytes(b"changed\n")          # no pull record: an unpushed change
        self.priv = priv

    def stop(self, project_dir, *extra):
        env = dict(os.environ, NBA_RUMORS_PRIVATE_DIR=str(self.priv), CLAUDE_CODE_REMOTE="",
                   CLAUDE_PROJECT_DIR=project_dir, TMPDIR=str(self.dir))
        p = subprocess.run([sys.executable, str(self.HOOK), "stop", *extra], input=b"{}",
                           capture_output=True, env=env, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.decode("utf-8")

    def log(self):
        return (self.dir / "nba-rumors-hooks.log").read_text(encoding="utf-8")

    def test_the_user_copy_steps_aside_where_the_project_copy_runs(self):
        self.assertEqual(self.stop(str(ROOT)), "")
        self.assertIn("stop skipped: the project copy runs copy=user", self.log())

    def test_the_project_copy_runs_there(self):
        self.assertIn("HANDOFF.md", self.stop(str(ROOT), "--project"))
        self.assertIn("stop ran copy=project", self.log())

    def test_the_user_copy_runs_when_the_project_is_elsewhere(self):
        self.assertIn("HANDOFF.md", self.stop(str(self.dir)))          # two repos: project dir above them
        self.assertIn("HANDOFF.md", self.stop(""))                     # no project dir: run by hand
        self.assertEqual(self.log().count("stop ran copy=user"), 2)

    def test_the_project_settings_mark_their_copy(self):
        hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        for event, arg in (("SessionStart", "start"), ("Stop", "stop"), ("SessionEnd", "end")):
            self.assertTrue(hooks[event][0]["hooks"][0]["command"].endswith(f" {arg} --project"), event)


class TestStartWarnsWithoutTheStateRepo(unittest.TestCase):
    """155. D114 b (his answer 2026-12-08, "1"): without the state repo's knowledge (a session with
    only this repository attached) the session starts, with a loud warning: a Georgian
    systemMessage for the owner and a STATE REPO line in Claude's context; with it, the plain line."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import session_hooks
        self.sh = session_hooks

    def test_pulled_gives_the_plain_line(self):
        self.assertEqual(self.sh.start_report(["graph ok"], ["needs_update"], True),
                         "Session start: graph ok.\nWARNING: needs_update")

    def test_not_pulled_warns_the_owner_and_claude(self):
        out = json.loads(self.sh.start_report(["graph ok"], ["private knowledge not pulled: 403"], False))
        self.assertIn("nba-rumors-state", out["systemMessage"])
        self.assertIn("მუდმივი წესები", out["systemMessage"])
        ctx = out["hookSpecificOutput"]
        self.assertEqual(ctx["hookEventName"], "SessionStart")
        self.assertIn("private knowledge not pulled: 403", ctx["additionalContext"])
        self.assertIn("THE STATE REPO IS NOT LOADED", ctx["additionalContext"])


class TestSelfRepairWithoutARepository(unittest.TestCase):
    """156. D115 A/B (his request 2026-12-08): in a cloud session whose start could not pull the
    state repo, Claude's context carries the self-repair steps (add_repo, clone, register_repo_root,
    start again) for that repo only; outside the cloud it does not; `prompt` gives the same steps
    for both repositories, first in a child or scheduled session's prompt."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import session_hooks
        self.sh = session_hooks

    def ctx(self, remote):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": remote}):
            return json.loads(self.sh.start_report(["g"], ["n"], False))["hookSpecificOutput"]["additionalContext"]

    def test_cloud_start_without_the_state_repo_repairs_it(self):
        ctx = self.ctx("true")
        self.assertIn("SELF-REPAIR FIRST", ctx)
        self.assertIn("add_repo", ctx)
        self.assertIn("register_repo_root", ctx)
        self.assertIn("(0m3n1t0/nba-rumors-state)", ctx)
        self.assertIn("session_hooks.py start --project", ctx)

    def test_no_repair_steps_outside_the_cloud(self):
        self.assertNotIn("SELF-REPAIR", self.ctx(""))

    def test_pulled_start_has_no_repair_steps(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            self.assertNotIn("SELF-REPAIR", self.sh.start_report(["g"], [], True))

    def test_prompt_names_both_repositories(self):
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "session_hooks.py"), "prompt"],
                             capture_output=True, text=True, encoding="utf-8",
                             env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)})
        self.assertEqual(out.returncode, 0)
        self.assertIn("0m3n1t0/nba-rumors, 0m3n1t0/nba-rumors-state", out.stdout)
        self.assertIn("start --project", out.stdout)


class TestCloudSetupScript(unittest.TestCase):
    """157. D115 (his answer 2026-12-09, option 1): the environment's setup script (kept as
    scripts/cloud_setup.sh) takes the public copy of this repository only when the session has
    none, never replaces or deletes an existing folder, and writes each session hook once."""

    SCRIPT = ROOT / "scripts" / "cloud_setup.sh"

    def run_in(self, folder, home):
        git = folder / "bin"
        git.mkdir(exist_ok=True)
        log = folder / "calls.log"
        for tool in ("git", "pip", "graphify"):          # no network: every outside call is a fake
            f = git / tool
            f.write_text(f"#!/bin/bash\necho {tool} \"$@\" >> {log}\n"
                         + ('[ "$1" = clone ] && mkdir -p "${@: -1}/.github/workflows" && '
                            'echo \'  GRAPHIFY_VERSION: "1.0"\' > "${@: -1}/.github/workflows/graphify-sync.yml"\n'
                            if tool == "git" else ""))
            f.chmod(0o755)
        env = {**os.environ, "PATH": f"{git}:{os.environ['PATH']}", "HOME": str(home)}
        p = subprocess.run(["bash", "-c", f"sed 's#python -m venv /tmp/civenv#true#; s#/tmp/civenv/bin/pip#pip#' "
                            f"{self.SCRIPT} | bash"], cwd=folder, env=env, capture_output=True, text=True)
        return p, (log.read_text() if log.exists() else "")

    def test_syntax(self):
        self.assertEqual(subprocess.run(["bash", "-n", str(self.SCRIPT)]).returncode, 0)

    def test_missing_repo_is_cloned_and_hooks_written_once(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "home").mkdir()
            for _ in range(2):
                p, calls = self.run_in(t, t / "home")
                self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(calls.count("git clone"), 1)
            self.assertIn("https://github.com/0m3n1t0/nba-rumors nba-rumors", calls)
            hooks = json.loads((t / "home" / ".claude" / "settings.json").read_text())["hooks"]
            self.assertEqual({k: len(v) for k, v in hooks.items()}, {"SessionStart": 1, "Stop": 1, "SessionEnd": 1})

    def test_existing_folder_is_left_alone(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "home").mkdir()
            (t / "nba-rumors").write_text("not a checkout")     # even a file of that name is kept
            p, calls = self.run_in(t, t / "home")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertNotIn("git clone", calls)
            self.assertEqual((t / "nba-rumors").read_text(), "not a checkout")


if __name__ == "__main__":
    unittest.main()
