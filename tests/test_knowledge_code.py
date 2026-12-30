"""D118 stage 4b (his yes 2026-12-14) and D133 phase 3: scripts/knowledge_code.py and the two knowledge-code
workflows. Every git test runs on temporary repositories (a bare "nba-rumors.git" as the remote);
Graphify is never run here (it runs only in GitHub Actions), no model, no network."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # also when run by name
import clean_env  # noqa: E402,F401  (every test file imports it first: D90d, D116)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import knowledge_code as kc  # noqa: E402

WF = (ROOT / ".github/workflows/knowledge-code.yml").read_text()
WEEKLY = (ROOT / ".github/workflows/knowledge-code-weekly.yml").read_text()
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}


def sh(cwd, *args):
    p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=ENV)
    if p.returncode:
        raise AssertionError(f"git {args}: {p.stderr}")
    return p.stdout.strip()


def graph(work, files, extra_nodes=0, commit="abc"):
    nodes = [{"id": f"{f}:mod", "label": f, "source_file": str(work / f)} for f in files]
    nodes += [{"id": f"src/a.py:f{i}", "label": f"f{i}", "source_file": str(work / "src/a.py")}
              for i in range(extra_nodes)]
    return json.dumps({"built_at_commit": commit, "nodes": list(reversed(nodes)),
                       "links": [{"source": nodes[0]["id"], "target": nodes[-1]["id"], "relation": "calls"}]})


class Repo:
    def __init__(self, name="nba-rumors.git"):
        os.environ.update({k: ENV[k] for k in ("GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")})
        self.tmp = Path(tempfile.mkdtemp())
        self.remote = self.tmp / name
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        self.work = self.tmp / "work"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.work)], check=True, capture_output=True)
        sh(self.work, "checkout", "-q", "-b", "main")
        (self.work / "src").mkdir()
        for f in ("src/a.py", "src/b.py"):
            (self.work / f).write_text("x = 1\n")
        self.commit("code")
        sh(self.work, "push", "-q", "origin", "main")

    def commit(self, msg):
        sh(self.work, "add", "-A")
        sh(self.work, "commit", "-q", "-m", msg)

    def push(self, path, text):
        """One more commit on main, pushed; its number."""
        (self.work / path).write_text(text)
        self.commit(path)
        sh(self.work, "push", "-q", "origin", "HEAD:main")
        return sh(self.work, "rev-parse", "HEAD")

    def manifest(self, b="knowledge-code"):
        return json.loads(sh(self.remote, "show", f"{b}:manifest.json"))

    def head(self, b):
        p = subprocess.run(["git", "-C", str(self.remote), "rev-parse", "--verify", "-q", f"refs/heads/{b}"],
                           capture_output=True, text=True)
        return p.stdout.strip() or None

    def built(self, raw):
        """The build job's output (check) for a raw Graphify graph; returns its path."""
        a, b = self.tmp / "a.json", self.tmp / "b.json"
        a.write_text(raw)
        b.write_text(raw)
        out = self.tmp / "out"
        code, log = self.run(["check", "--graph", str(a), "--again", str(b), "--out", str(out), "--repo", str(self.work)])
        assert code == 0, log
        return out / "graph.json"

    def run(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = kc.main(argv)
        return code, buf.getvalue()

    def publish(self, path, branch="knowledge-code"):
        return self.run(["publish", "--graph", str(path), "--branch", branch, "--repo", str(self.work)])

    def close(self):
        shutil.rmtree(self.tmp)


class Normalize(unittest.TestCase):
    def test_same_code_same_bytes(self):
        work = Path("/w/repo")
        a = kc.normalize(graph(work, ["src/a.py", "src/b.py"], 3, "c1"), str(work))
        b = json.loads(graph(work, ["src/a.py", "src/b.py"], 3, "c2"))
        b["nodes"] = list(reversed(b["nodes"]))
        b = kc.normalize(json.dumps(b), str(work))
        self.assertEqual(kc.dump(a), kc.dump(b))
        self.assertNotIn("built_at_commit", a)
        self.assertEqual(sorted(kc.node_files(a)), ["src/a.py", "src/b.py"])


class Check(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.close()

    def check(self, first, second=None):
        a, b = self.r.tmp / "a.json", self.r.tmp / "b.json"
        a.write_text(first)
        b.write_text(second or first)
        return self.r.run(["check", "--graph", str(a), "--again", str(b), "--out", str(self.r.tmp / "o"),
                           "--repo", str(self.r.work)])

    def test_good_graph(self):
        code, out = self.check(graph(self.r.work, ["src/a.py", "src/b.py"]))
        self.assertEqual(code, 0, out)
        self.assertIn("two builds identical", out)

    def test_two_different_builds_refused(self):
        code, out = self.check(graph(self.r.work, ["src/a.py", "src/b.py"]),
                               graph(self.r.work, ["src/a.py", "src/b.py"], 1))
        self.assertEqual(code, 1)
        self.assertIn("two builds of the same commit give different graphs", out)

    def test_untracked_file_refused(self):
        code, out = self.check(graph(self.r.work, ["src/a.py", "src/b.py", "state/secret.py"]))
        self.assertEqual(code, 1)
        self.assertIn("not tracked here: state/secret.py", out)

    def test_missing_code_refused(self):
        code, out = self.check(graph(self.r.work, ["src/a.py"]))
        self.assertEqual(code, 1)
        self.assertIn("tracked code missing from the graph: src/b.py", out)

    def test_absolute_path_refused(self):
        g = json.loads(graph(self.r.work, ["src/a.py", "src/b.py"]))
        g["nodes"][0]["label"] = "/home/runner/work/x.py"
        code, out = self.check(json.dumps(g))
        self.assertEqual(code, 1)
        self.assertIn("absolute path", out)


class Publish(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.close()

    def test_first_build_then_no_change_then_update(self):
        main = self.r.head("main")
        p = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 10))
        code, out = self.r.publish(p)
        self.assertEqual(code, 0, out)
        self.assertIn("knowledge-code created", out)
        first = self.r.head("knowledge-code")
        self.assertEqual(sh(self.r.remote, "ls-tree", "--name-only", first).split(), ["graph.json", "manifest.json"])
        self.assertEqual(sh(self.r.remote, "rev-list", "--count", first), "1")
        m = json.loads(sh(self.r.remote, "show", f"{first}:manifest.json"))
        self.assertEqual((m["graphify"], m["nodes"], m["options"]), ("0.9.129", 12, "update . --force --no-cluster"))
        code, out = self.r.publish(p)                                # the same commit again: no commit
        self.assertEqual((code, self.r.head("knowledge-code")), (0, first), out)
        self.assertIn("no commit", out)
        # changed 2026-12-25 (D133 phase 3): a new commit that does not change the graph is confirmed in one
        # commit - the manifest names the new commit, the graph's own bytes stay
        newer = self.r.push("README.md", "x")
        p = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 10, "other"))
        code, out = self.r.publish(p)
        self.assertEqual(code, 0, out)
        self.assertIn("knowledge-code confirmed -> ", out)
        confirmed = self.r.head("knowledge-code")
        self.assertEqual(sh(self.r.remote, "rev-parse", f"{confirmed}^"), first)
        self.assertEqual(self.r.manifest()["source_commit"], newer)
        self.assertEqual(sh(self.r.remote, "rev-parse", f"{confirmed}:graph.json"),
                         sh(self.r.remote, "rev-parse", f"{first}:graph.json"))
        # a changed graph: one commit on top
        main = self.r.push("src/a.py", "x = 2\n")
        p = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 11))
        code, out = self.r.publish(p)
        self.assertEqual(code, 0, out)
        self.assertIn("knowledge-code updated -> ", out)
        self.assertEqual(sh(self.r.remote, "rev-parse", f"{self.r.head('knowledge-code')}^"), confirmed)
        self.assertEqual(self.r.head("main"), main)

    def test_more_than_30_percent_lost_is_refused_and_the_old_graph_kept(self):
        self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 8)))      # 10 nodes
        first = self.r.head("knowledge-code")
        code, out = self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 4)))  # 6 nodes
        self.assertEqual(code, 1)
        self.assertIn("more than 30% lost", out)
        self.assertIn("the old graph on knowledge-code is kept", out)
        self.assertEqual(self.r.head("knowledge-code"), first)
        code, out = self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 5)))  # 7 = 30%
        self.assertEqual(code, 0, out)

    def test_an_older_commit_never_replaces_a_newer_graph(self):
        old_commit_graph = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 1))
        old = self.r.tmp / "old.json"
        old.write_text(old_commit_graph.read_text())
        old_sha = sh(self.r.work, "rev-parse", "HEAD")
        (self.r.work / "src/c.py").write_text("y = 2\n")
        self.r.commit("newer code")
        self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py", "src/c.py"], 2)))
        newer = self.r.head("knowledge-code")
        sh(self.r.work, "checkout", "-q", old_sha)                   # a late run of the older commit
        code, out = self.r.publish(old)
        self.assertEqual(code, 0, out)
        self.assertIn("::notice::knowledge-code: SUPERSEDED - ", out)
        self.assertEqual(self.r.head("knowledge-code"), newer)

    def at(self, commit, extra, branch="knowledge-code", files=("src/a.py", "src/b.py")):
        """A run of the given commit, whenever it comes."""
        sh(self.r.work, "checkout", "-q", commit)
        return self.r.publish(self.r.built(graph(self.r.work, list(files), extra)), branch)

    def assertSuperseded(self, result, head):
        self.assertEqual((result[0], self.r.head("knowledge-code")), (0, head), result[1])
        self.assertIn("::notice::knowledge-code: SUPERSEDED - ", result[1])

    def test_a_late_run_after_a_revert_or_the_same_graph(self):
        """A, B, back to A's code: the last commit's graph equals A's. The manifest moved with every commit,
        so a late or repeated run of A or B finds itself older."""
        a = sh(self.r.work, "rev-parse", "HEAD")
        self.at(a, 8)
        b = self.r.push("src/a.py", "x = 2\n")
        self.at(b, 9)
        c = self.r.push("src/a.py", "x = 1\n")
        self.assertEqual(self.at(c, 8)[0], 0)
        d = self.r.push("README.md", "words only")
        self.assertIn("confirmed", self.at(d, 8)[1])
        self.assertEqual(self.r.manifest()["source_commit"], d)
        head = self.r.head("knowledge-code")
        for old, extra in ((a, 8), (b, 9), (c, 8)):
            self.assertSuperseded(self.at(old, extra), head)

    def test_a_run_that_does_not_have_the_newer_commit_yet(self):
        """main moved after this run's checkout: the published graph's commit is fetched, then compared."""
        a = sh(self.r.work, "rev-parse", "HEAD")
        late = self.r.tmp / "late"
        subprocess.run(["git", "clone", "-q", str(self.r.remote), str(late)], check=True, capture_output=True)
        self.at(self.r.push("src/a.py", "x = 2\n"), 9)
        head = self.r.head("knowledge-code")
        g = self.r.tmp / "late.json"
        g.write_text(kc.dump(kc.normalize(graph(late, ["src/a.py", "src/b.py"], 8), str(late))))
        self.assertEqual(sh(late, "rev-parse", "HEAD"), a)
        self.assertSuperseded(self.r.run(["publish", "--graph", str(g), "--branch", "knowledge-code", "--repo", str(late)]), head)

    def test_runs_in_any_order_end_with_the_newest(self):
        import itertools
        commits = [sh(self.r.work, "rev-parse", "HEAD"), self.r.push("src/a.py", "x = 2\n"), self.r.push("README.md", "w")]
        for runs in itertools.permutations(zip(commits, (1, 2, 2))):
            with self.subTest([commits.index(c) for c, _ in runs]):
                if self.r.head("knowledge-code"):
                    subprocess.run(["git", "-C", str(self.r.remote), "update-ref", "-d", "refs/heads/knowledge-code"], check=True)
                for c, extra in runs:
                    self.assertEqual(self.at(c, extra)[0], 0)
                self.assertEqual(self.r.manifest()["source_commit"], commits[2])

    def test_not_on_one_line_or_not_readable_is_refused(self):
        sh(self.r.work, "checkout", "-q", "-b", "side")
        (self.r.work / "src/b.py").write_text("side = 1\n")
        self.r.commit("side")
        side = sh(self.r.work, "rev-parse", "HEAD")
        sh(self.r.work, "checkout", "-q", "main")
        main = self.r.push("src/a.py", "x = 3\n")
        self.at(main, 2)
        head = self.r.head("knowledge-code")
        code, out = self.at(side, 5)
        self.assertEqual((code, self.r.head("knowledge-code")), (1, head), out)
        self.assertIn("not on one line", out)
        self.assertEqual(self.at(main, 2, "knowledge-code-test")[0], 0)      # the test channel takes any branch
        self.assertEqual(self.at(side, 5, "knowledge-code-test")[0], 0)
        self.assertEqual(self.r.manifest("knowledge-code-test")["source_commit"], side)
        sh(self.r.work, "checkout", "-q", main)
        self.r.push("README.md", "newer")
        shallow = self.r.tmp / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth=1", f"file://{self.r.remote}", str(shallow)], check=True)
        g = self.r.tmp / "s.json"
        g.write_text(kc.dump(kc.normalize(graph(shallow, ["src/a.py", "src/b.py"], 2), str(shallow))))
        code, out = self.r.run(["publish", "--graph", str(g), "--branch", "knowledge-code", "--repo", str(shallow)])
        self.assertEqual((code, self.r.head("knowledge-code")), (1, head), out)
        self.assertIn("shallow", out)

    def test_a_damaged_graph_is_repaired_only_by_a_run_that_is_not_older(self):
        a = sh(self.r.work, "rev-parse", "HEAD")
        b = self.r.push("src/a.py", "x = 2\n")
        damages = {"no JSON": {"graph.json": "{not json"}, "a list": {"manifest.json": "[]"},
                   "no commit": {"manifest.json": '{"schema": 1}'}, "gone": {"manifest.json": None}}
        for name, damage in damages.items():
            with self.subTest(name):
                if self.r.head("knowledge-code"):
                    subprocess.run(["git", "-C", str(self.r.remote), "update-ref", "-d", "refs/heads/knowledge-code"], check=True)
                self.at(b, 8)
                hand = self.r.tmp / "hand"
                shutil.rmtree(hand, ignore_errors=True)
                subprocess.run(["git", "clone", "-q", "-b", "knowledge-code", str(self.r.remote), str(hand)], check=True,
                               capture_output=True)
                for f, text in damage.items():
                    (hand / f).unlink() if text is None else (hand / f).write_text(text)
                sh(hand, "add", "-A")
                sh(hand, "commit", "-q", "-m", "by hand")
                sh(hand, "push", "-q", "origin", "knowledge-code")
                head = self.r.head("knowledge-code")
                self.assertSuperseded(self.at(a, 8), head)
                code, out = self.at(b, 1)                                   # the 30% rule looks at the last whole graph
                self.assertEqual((code, self.r.head("knowledge-code")), (1, head), out)
                self.assertIn("more than 30% lost", out)
                self.assertIn("knowledge-code repaired -> ", self.at(b, 8)[1])
                self.assertEqual(self.r.manifest()["source_commit"], b)

    def test_a_failed_build_publishes_nothing(self):
        self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"])))
        first = self.r.head("knowledge-code")
        bad = self.r.tmp / "bad.json"
        bad.write_text("{not json")
        code, out = self.r.publish(bad)
        self.assertEqual(code, 1)
        self.assertEqual(self.r.head("knowledge-code"), first)

    def test_only_the_two_graph_branches(self):
        p = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"]))
        main = self.r.head("main")
        for b in ("main", "knowledge-state", "graphify-graph", "knowledge-code-x"):
            code, out = self.r.publish(p, b)
            self.assertEqual(code, 1)
            self.assertIn("refused", out)
        self.assertEqual(self.r.head("main"), main)
        self.assertEqual(sh(self.r.remote, "for-each-ref", "--format=%(refname)"), "refs/heads/main")
        code, out = self.r.publish(p, "knowledge-code-test")
        self.assertEqual(code, 0, out)
        self.assertIsNone(self.r.head("knowledge-code"))

    def test_another_repository_is_refused(self):
        r = Repo("nba-rumors-state.git")
        try:
            code, out = r.publish(r.built(graph(r.work, ["src/a.py", "src/b.py"])))
            self.assertEqual(code, 1)
            self.assertIn("goes only to nba-rumors", out)
            self.assertIsNone(r.head("knowledge-code"))
        finally:
            r.close()

    def test_a_moved_branch_is_never_overwritten(self):
        self.r.publish(self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"])))
        p = self.r.built(graph(self.r.work, ["src/a.py", "src/b.py"], 2))
        real, done = kc.git, {"x": False}

        def racing(repo, *a, **kw):
            if a and a[0] == "push" and not done["x"]:
                done["x"] = True
                clone = self.r.tmp / "other"
                subprocess.run(["git", "clone", "-q", "-b", "knowledge-code", str(self.r.remote), str(clone)],
                               check=True, capture_output=True)
                (clone / "manifest.json").write_text("{}\n")
                sh(clone, "commit", "-q", "-am", "another run")
                sh(clone, "push", "-q", "origin", "knowledge-code")
            return real(repo, *a, **kw)

        kc.git = racing
        try:
            code, out = self.r.publish(p)
        finally:
            kc.git = real
        self.assertEqual(code, 0, out)
        self.assertIn("push refused (attempt 1 of 3)", out)
        self.assertEqual(sh(self.r.remote, "rev-list", "--count", "knowledge-code"), "3")


class Workflows(unittest.TestCase):
    def job(self, name):
        return WF.split(f"\n  {name}:\n", 1)[1].split("\n  publish:\n", 1)[0] if name == "build" \
            else WF.split("\n  publish:\n", 1)[1]

    def test_build_is_read_only_and_runs_graphify(self):
        b = self.job("build")
        self.assertIn("    permissions:\n      contents: read\n", b)
        self.assertIn("persist-credentials: false", b)
        self.assertIn("--require-hashes --only-binary=:all: --no-deps -r requirements-graphify.txt", b)
        self.assertEqual(b.count("graphify update . --force --no-cluster"), 2)
        self.assertIn('PYTHONHASHSEED: "0"', b)

    def test_publish_never_runs_graphify(self):
        p = self.job("publish")
        self.assertIn("    permissions:\n      contents: write\n", p)
        self.assertNotIn("graphify update", p)
        self.assertNotIn("pip install", p)
        self.assertIn("      cancel-in-progress: false\n      queue: max ", p)   # no run is dropped while another waits
        self.assertIn("          fetch-depth: 0\n", p)                     # the ancestry check needs history
        self.assertIn("TARGET: ${{ github.ref == 'refs/heads/main' && 'knowledge-code' || 'knowledge-code-test' }}", p)

    def test_triggers_and_no_secrets(self):
        self.assertIn('    branches: [main, "knowledge-test/**"]', WF)
        # changed 2026-12-25 (D133 phase 3): every push to main; kq asks for main's exact source tree
        self.assertIn('  push:\n    branches: [main, "knowledge-test/**"]\n  workflow_dispatch:\n', WF)
        self.assertNotIn("    paths", WF)
        self.assertIn("  workflow_dispatch:\n  workflow_call:\n", WF)
        self.assertIn("permissions:\n  contents: read\n", WF)
        for text in (WF, WEEKLY):
            self.assertNotRegex(text, r"secrets\.|ANTHROPIC|CLAUDE_CODE|nba-rumors-state")
        self.assertEqual(sorted(set(re.findall(r"uses: (\S+)", WF))),
                         ["actions/checkout@v5", "actions/download-artifact@v7", "actions/setup-python@v6",
                          "actions/upload-artifact@v6"])

    def test_every_plain_value_is_valid_yaml(self):
        """A plain YAML value may not hold ": " (2026-12-14: an unquoted "--only-binary=:all: ..."
        made GitHub refuse the whole workflow file); such a value must be quoted."""
        for text in (WF, WEEKLY):
            for line in text.split("\n"):
                m = re.match(r"^\s*(?:- )?[A-Za-z_-]+: (.*)$", line)
                if m and not line.lstrip().startswith("#") and m.group(1)[:1] not in ('"', "'", "|", ">"):
                    self.assertNotIn(": ", m.group(1), line)
                    self.assertFalse(m.group(1).endswith(":"), line)

    def test_weekly(self):
        self.assertIn('  schedule:\n    - cron: "17 0 * * 1"\n', WEEKLY)
        self.assertIn("    uses: ./.github/workflows/knowledge-code.yml\n", WEEKLY)
        self.assertNotIn("graphify", WEEKLY.split("jobs:")[1])

    def test_requirements_pinned_with_hashes(self):
        req = (ROOT / "requirements-graphify.txt").read_text()
        pkgs = re.findall(r"(?m)^([a-z0-9_.-]+)==(\S+) \\$", req)
        self.assertIn(("graphifyy", "0.9.129"), pkgs)
        self.assertEqual(len(pkgs), 31)
        blocks = re.split(r"(?m)^(?=[a-z])", req.split("\n", 6)[-1])
        for b in blocks:
            if b.strip():
                self.assertRegex(b, r"--hash=sha256:[0-9a-f]{64}", b[:40])

    def test_script_never_forces(self):
        src = (ROOT / "scripts/knowledge_code.py").read_text()
        self.assertNotIn("--force-with-lease", src)
        self.assertNotRegex(src, r'"push"[^\n]*"\+|"\+\{commit')
        self.assertEqual(kc.TARGETS, ("knowledge-code", "knowledge-code-test"))
        self.assertEqual(kc.MAX_NODE_LOSS, 0.30)


if __name__ == "__main__":
    unittest.main()
