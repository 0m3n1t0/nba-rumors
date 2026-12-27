"""D138, only on the branch runner-test/d138-titles: the workflow that measures and the script that keeps its readings. No network:
the private repository is a local folder here."""
import clean_env                                       # noqa: F401  (first)
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
FLOW = (ROOT / ".github" / "workflows" / "d138-titles-measure.yml").read_text(encoding="utf-8")


class TheWorkflow(unittest.TestCase):
    def test_the_upload_starts_nothing(self):
        """The one trigger is the step file on this one branch; no button, no clock, no other event."""
        on = FLOW.split("\non:\n")[1].split("\npermissions:")[0]
        self.assertEqual(on.strip().split("\n"), ["push:", '    branches: ["runner-test/d138-titles"]', '    paths: [".github/d138-step"]'])
        self.assertIn("if: github.repository == '0m3n1t0/nba-rumors' && github.ref == 'refs/heads/runner-test/d138-titles'", FLOW)

    def test_the_other_workflows_do_not_listen_to_this_branch(self):
        for f in (ROOT / ".github" / "workflows").glob("*.y*ml"):
            on = re.split(r"\n(?=\S)", f.read_text(encoding="utf-8").split("\non:")[1])[0]
            self.assertFalse(re.search(r"pull_request|workflow_run|\bcreate:", on), f.name)
            if "push:" in on and "d138" not in f.name:
                got = re.search(r"branches: \[(.*)\]", on)
                self.assertTrue(got, f.name)
                self.assertLessEqual(set(re.findall(r'[^",\s]+', got[1])), {"main", "knowledge-test/**"}, f.name)

    def test_it_can_only_read_this_repository(self):
        self.assertEqual(re.findall(r"(?m)^ *permissions:\n((?:  +\S.*\n)+)", FLOW), ["  contents: read\n"])
        self.assertIn("persist-credentials: false", FLOW.split("Only the approved step")[0])
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", FLOW)), {"STATE_REPO_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"})
        for word in ("upload-artifact", "git push", "gh ", "GITHUB_TOKEN", "collect.py", "handover", "release", "cache", "continue-on-error"):
            self.assertNotIn(word, FLOW)
        self.assertLessEqual(set(re.findall(r"uses: (\S+)", FLOW)), {"actions/checkout@v5", "actions/setup-python@v6"})

    def test_claude_only_in_the_five_passes(self):
        """Nothing may ask Claude before the tests, the lock and the written mark; the token is given to the five passes only."""
        steps = FLOW.split("\n      - ")
        asks = [s for s in steps if "secrets.CLAUDE_CODE_OAUTH_TOKEN" in s]
        self.assertEqual([re.search(r"run: python src/title_measure\.py (.*)", s)[1] for s in asks],
                         ["label out A", "label out B", "system out new_1", "system out new_2", "system out old_2 old"])
        self.assertEqual(["== 'label'" in s for s in asks], [True, True, False, False, False])
        self.assertTrue(all("== 'system'" in s for s in asks[2:]))
        order = ["Only the approved step", "Safety tests", "title_measure.py freeze", "title_measure.py answers", "d138_keep.sh open", "label out A",
                 "d138_keep.sh close", "title_measure.py control"]
        self.assertEqual(order, sorted(order, key=FLOW.index))


class Private(unittest.TestCase):
    """A private repository in a local folder, and machines that come to it one after another."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.git("init", "-q", "--bare", "-b", "main", "far.git", at=self.dir)
        self.git("clone", "-q", "far.git", "first", at=self.dir)
        (self.dir / "first" / "CLAUDE.md").write_text("rules")
        self.git("add", ".", at=self.dir / "first")
        self.git("commit", "-qm", "x", at=self.dir / "first")
        self.git("push", "-q", "origin", "HEAD:main", at=self.dir / "first")
        self.main = self.git("rev-parse", "HEAD", at=self.dir / "first")
        self.runner("one")

    def git(self, *a, at):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=at, check=True, capture_output=True, text=True).stdout.strip()

    def runner(self, name):
        """A new machine: the private repository at the approved commit, not on a branch, as the workflow takes it."""
        self.at = self.dir / name
        self.at.mkdir()
        self.git("clone", "-q", "../far.git", "state", at=self.at)
        self.git("checkout", "-q", self.main, at=self.at / "state")

    def answers(self, *passes, asked=35, answered=35, finished=35):
        """What a pass leaves behind: the counted starts, the kept answers, the pipeline's record of the calls that ended in order."""
        out, calls = self.at / "out", {}
        if (out / "calls.json").exists():
            calls = json.loads((out / "calls.json").read_text())
        for p in passes:
            calls[p] = calls.get(p, 0) + asked
            (out / f"{p}.json").write_text(json.dumps({"shorts": {str(n): {} for n in range(answered)}}))
        (out / "calls.json").write_text(json.dumps(calls))
        data = self.at / "data"
        data.mkdir(exist_ok=True)
        with open(data / "claude_usage.jsonl", "a") as f:
            f.write("{}\n" * finished * len(passes))

    def keep(self, *do, **env):
        r = subprocess.run(["bash", str(ROOT / "scripts" / "d138_keep.sh"), *do], cwd=self.at, capture_output=True, text=True,
                           env={**os.environ, "KEEP_WAIT": "0", "PYTHON": sys.executable, **env})
        self.assertNotIn("PRIVATE", r.stdout + r.stderr)
        return r.returncode

    def marked(self):
        got = subprocess.run(["git", "show", "refs/heads/calib-d138:nba/eval/calib/stage1/open.json"], cwd=self.dir / "far.git", capture_output=True)
        return got.returncode == 0

    def far(self):
        return dict(reversed(x.split("\t")) for x in self.git("ls-remote", "--heads", str(self.dir / "far.git"), at=self.dir).split("\n"))


class TheKeeper(Private):
    def test_the_whole_way_and_main_never_moves(self):
        self.assertEqual(self.keep("start"), 0)
        (self.at / "out" / "a.json").write_text(json.dumps("PRIVATE"))
        (self.at / "out" / "form.md").write_text("PRIVATE")
        self.assertEqual([self.keep("open", "label"), self.keep("save")], [0, 0])
        self.answers("label_A", "label_B")
        self.assertEqual(self.keep("close"), 0)
        self.assertEqual((self.far()["refs/heads/main"], set(self.far())), (self.main, {"refs/heads/main", "refs/heads/calib-d138"}))
        self.runner("two")
        self.assertEqual(self.keep("start"), 0)
        self.assertEqual(sorted(p.name for p in (self.at / "out").iterdir()), ["a.json", "calls.json", "form.md", "label_A.json", "label_B.json"])
        files = self.git("ls-tree", "-r", "--name-only", "HEAD", at=self.at / "state").split("\n")
        self.assertEqual(files, ["CLAUDE.md", *(f"nba/eval/calib/stage1/{n}" for n in ("a.json", "calls.json", "form.md", "label_A.json", "label_B.json"))])

    def test_a_run_that_died_stops_the_next(self):
        self.keep("start")
        self.assertEqual(self.keep("open", "label"), 0)
        self.runner("two")
        self.assertEqual((self.keep("start"), self.marked()), (1, True))

    def test_close_refuses_whatever_is_not_accounted_for(self):
        """Each of these leaves the mark on the private branch; only the last, whole one takes it away."""
        self.keep("start")
        self.assertEqual(self.keep("open", "neither"), 1)
        self.assertEqual(self.keep("open", "label"), 0)
        self.assertEqual(self.keep("open", "label"), 1)                                  # never a second mark over the first
        out, usage = self.at / "out", self.at / "data" / "claude_usage.jsonl"
        self.assertEqual(self.keep("close"), 1)                                          # nothing was read
        self.answers("label_A", "label_B")
        good = {f.name: f.read_text() for f in out.iterdir()}
        calls, one = json.loads(good["calls.json"]), json.loads(good["label_A.json"])
        bad = [("calls.json", {**calls, "label_A": 36}), ("calls.json", {**calls, "label_A": 34}), ("calls.json", {**calls, "refused by the limit": 1}),
               ("calls.json", {**calls, "new_1": 1}), ("calls.json", {**calls, "label_A": "35"}), ("calls.json", {**calls, "x": 0}),
               ("label_A.json", {**one, "lost": 1}), ("label_A.json", {"shorts": dict(list(one["shorts"].items())[1:])}), ("label_A.json", {}), ("open.json", {})]
        for name, v in bad:
            (out / name).write_text(json.dumps(v))
            self.assertEqual((self.keep("close"), self.marked()), (1, True), (name, str(v)[:60]))
            (out / name).write_text(good[name])
        for name in ("calls.json", "label_B.json", "open.json"):
            (out / name).write_text("{")
            self.assertEqual((self.keep("close"), self.marked()), (1, True), name)
            (out / name).write_text(good[name])
        for text in ("{}\n" * 69, "{}\n" * 71, "{}\n" * 69 + "{\n"):                    # one call without its end, one too many, a cut line
            usage.write_text(text)
            self.assertEqual((self.keep("close"), self.marked()), (1, True), len(text))
        usage.write_text("{}\n" * 71)                                                     # a call of the other part, though it ended in order
        (out / "calls.json").write_text(json.dumps({**calls, "new_1": 1}))
        self.assertEqual((self.keep("close"), self.marked()), (1, True))
        (out / "calls.json").write_text(good["calls.json"])
        usage.write_text("{}\n" * 70)
        self.assertEqual((self.keep("close"), self.marked()), (0, False))

    def test_more_than_the_approved_calls_is_never_closed(self):
        self.keep("start")
        self.keep("open", "label")
        self.answers("label_A", "label_B", asked=36, finished=36)
        self.assertEqual((self.keep("close"), self.marked()), (1, True))

    def test_an_answer_without_its_counted_call_stops_the_start(self):
        self.keep("start")
        self.answers("label_A")
        (self.at / "out" / "calls.json").write_text("{}")
        self.assertEqual(self.keep("save"), 0)
        self.runner("two")
        self.assertEqual(self.keep("start"), 1)

    def test_a_copy_that_failed_is_no_copy(self):
        self.keep("start")
        self.keep("open", "label")
        self.answers("label_A", "label_B")
        there = self.at / "state" / "nba/eval/calib/stage1/label_A.json"
        there.mkdir()                                                                    # cp itself says no
        self.assertEqual((self.keep("close"), self.marked()), (1, True))
        there.rmdir()
        half = self.dir / "half"
        half.mkdir()
        (half / "cp").write_text('#!/bin/sh\nhead -c 9 "$1" > "$2/${1##*/}"\n')            # cp says yes, and only a part is there
        (half / "cp").chmod(0o755)
        self.assertEqual((self.keep("close", PATH=f"{half}:{os.environ['PATH']}"), self.marked()), (1, True))
        self.assertEqual((self.keep("close"), self.marked()), (0, False))

    def test_what_cannot_be_kept_or_looked_up_stops(self):
        self.keep("start")
        hook = self.dir / "far.git" / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assertEqual(self.keep("open", "label"), 1)
        hook.unlink()
        self.runner("two")
        self.git("remote", "set-url", "origin", str(self.dir / "nowhere.git"), at=self.at / "state")
        self.assertEqual(self.keep("start"), 1)

    def test_it_touches_nothing_else(self):
        self.assertEqual(self.keep("save"), 1)                                           # not started: not on the branch
        self.keep("start")
        (self.at / "state" / "CLAUDE.md").write_text("changed")
        (self.at / "out" / "a.json").write_text("1")
        self.assertEqual(self.keep("save"), 1)
        self.assertEqual(set(self.far()), {"refs/heads/main"})
        text = (ROOT / "scripts" / "d138_keep.sh").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"--force|push -f|\+HEAD", text))
        self.assertEqual(re.findall(r"push -q origin \S+", text), ['push -q origin "HEAD:refs/heads/$branch"'])



STAND_IN = r"""#!{python}
# stands for python on the runner: the real one for everything but the measuring tool, which here only leaves what a pass leaves
import json, os, signal, subprocess, sys
from pathlib import Path
a, W = sys.argv[1:], Path(os.environ["STAND_IN"])
if a[:1] != ["src/title_measure.py"]:
    sys.exit(subprocess.run([sys.executable, *a]).returncode)
step, out = a[1], Path("out")
if step in ("freeze", "control", "answers", "report"):
    (out / "truth.json").write_text("1") if step == "answers" else None
    sys.exit(0)
name = "label_" + a[3] if step == "label" else a[3]
how = json.loads((W / "how.json").read_text()).get(name, "good")
got = json.loads((out / (name + ".json")).read_text()) if (out / (name + ".json")).exists() else {"shorts": {}}
def calls(by=1, key=name):
    n = json.loads((out / "calls.json").read_text()) if (out / "calls.json").exists() else {}
    n[key] = n.get(key, 0) + by
    (out / "calls.json").write_text(json.dumps(n))
def ended():
    d = Path("old/data" if name == "old_2" else "data"); d.mkdir(parents=True, exist_ok=True)
    open(d / "claude_usage.jsonl", "a").write("{}\n")
def keep():
    (out / (name + ".json")).write_text(json.dumps(got))
for k in range(35):
    if str(k) in got["shorts"]: continue
    if how == "limit" and k == 20: calls(1, "refused by the limit"); sys.exit(3)
    calls(); open(W / "asked", "a").write(name + str(k) + "\n")
    if k == 20:
        if how == "killed": os.kill(os.getpid(), signal.SIGKILL)               # asked, and no answer kept
        if how == "cut": sys.exit(1)                                           # the program's own envelope came broken
        if how == "lost": got["lost"] = 1; keep(); continue                    # no answer; the pass goes on and ends red
        if how == "second try": calls(); open(W / "asked", "a").write("again\n") # one start failed, the next went well
        if how == "answered, not kept": ended(); os.kill(os.getpid(), signal.SIGKILL)
    ended(); got["shorts"][str(k)] = {"answer": "half" if how == "half an answer" else "whole"}; keep()
    if how == "half an answer" and step == "label" and k == 20: sys.exit(1)      # a labeller's answer that is not whole ends the pass
if how == "far is down": (W / "far.git/hooks/pre-receive").write_text("#!/bin/sh\nexit 1\n"); (W / "far.git/hooks/pre-receive").chmod(0o755)
sys.exit(1 if len(got["shorts"]) < 35 else 0)
"""


class TheRun(Private):
    """The very steps of the workflow file, one after another, as GitHub runs them: a failed step skips all later ones but those with
    always(). Every way a run can go wrong has to end the same: the mark stays, and the next run asks Claude nothing."""

    def setUp(self):
        super().setUp()
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        (self.bin / "python").write_text(STAND_IN.replace("{python}", sys.executable))
        (self.bin / "python").chmod(0o755)
        shutil.rmtree(self.dir / "one")

    def asked(self):
        f = self.dir / "asked"
        return f.read_text().split("\n")[:-1] if f.exists() else []

    def flow(self, machine, phase, how=None, cancel="", dies=""):
        """GREEN, RED or DEAD. cancel: the step during which a person cancels it; dies: the step after which the machine is gone."""
        (self.dir / "how.json").write_text(json.dumps(how or {}))
        self.runner(machine)
        shutil.copytree(ROOT / "scripts", self.at / "scripts")
        ok, outcome, env = True, {}, {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "STAND_IN": str(self.dir), "KEEP_WAIT": "0", "PHASE": phase}
        steps = FLOW.split("\n    steps:\n")[1].split("\n      - ")
        first = next(n for n, x in enumerate(steps) if "d138_keep.sh start" in x)
        for x in steps[first:]:
            name, cond = x.split("\n")[0], (re.search(r"\n        if: (.*)", x) or ["", ""])[1]
            if set(re.findall(r"phase == '(\w+)'", cond)) - {phase} or ("steps.open.outcome" in cond and outcome.get("open") != "success") \
                    or not (ok or "always()" in cond):
                continue
            if cancel and cancel in name:
                ok = False
                continue
            run = re.search(r"\n        run: (?:\|\n)?((?:.*\n?)*)", x)[1].replace("git worktree add", "true git worktree add")
            r = subprocess.run(["bash", "-eo", "pipefail", "-c", re.sub(r"(?m)^ {10}", "", run)], cwd=self.at, env=env, capture_output=True, text=True)
            ok = ok and r.returncode == 0
            if "\n        id: open" in x:
                outcome["open"] = "success" if r.returncode == 0 else "failure"
            if dies and dies in name:
                return "DEAD"
        return "GREEN" if ok else "RED"

    def heal(self):
        (self.dir / "far.git" / "hooks" / "pre-receive").unlink(missing_ok=True)

    def test_the_good_way(self):
        self.assertEqual((self.flow("a", "label"), self.marked(), len(self.asked())), ("GREEN", False, 70))
        self.assertEqual((self.flow("b", "system"), self.marked(), len(self.asked())), ("GREEN", False, 175))
        self.assertEqual(self.far()["refs/heads/main"], self.main)

    def test_whatever_goes_wrong_the_next_run_asks_nothing(self):
        ways = [(dict(how={p: how}), phase) for phase, ps in (("label", ("label_A", "label_B")), ("system", ("new_1", "new_2", "old_2"))) for p in ps
                for how in ("limit", "killed", "cut", "lost", "second try", "answered, not kept", "far is down")]
        ways += [(dict(how={p: "half an answer"}), "label") for p in ("label_A", "label_B")]
        ways += [(dict(cancel=c), "label") for c in ("Blind labeller A", "Keep the readings (A)", "Blind labeller B", "Keep the readings (B)", "Every call is")]
        ways += [(dict(dies=d), "label") for d in ("Write down", "Blind labeller A", "Keep the readings (A)", "Blind labeller B", "Keep the readings (B)")]
        for n, (way, phase) in enumerate(ways):
            with self.subTest(way=way):
                if "refs/heads/calib-d138" in self.far():
                    self.git("update-ref", "-d", "refs/heads/calib-d138", at=self.dir / "far.git")
                if phase == "system":
                    self.assertEqual(self.flow(f"{n}before", "label"), "GREEN")
                self.assertIn(self.flow(f"{n}first", phase, **way), ("RED", "DEAD"))
                self.heal()
                self.assertTrue(self.marked())
                asked = len(self.asked())
                for again in ("label", "system"):                                        # the same part, the other one: neither
                    self.assertEqual(self.flow(f"{n}{again}", again), "RED")
                self.assertEqual((len(self.asked()), self.marked()), (asked, True))
                self.assertEqual(self.far()["refs/heads/main"], self.main)

    def test_half_an_answer_of_a_system_is_kept_and_not_asked_again(self):
        """The call ended in order and its answer is kept as it is: known, so the run goes on. What is missing in it is the plan's NOT CHECKED.
        A labeller's half answer stops the run instead (above)."""
        self.assertEqual(self.flow("a", "label"), "GREEN")
        self.assertEqual((self.flow("b", "system", how={"new_1": "half an answer"}), self.marked(), len(self.asked())), ("GREEN", False, 175))

    def test_a_mark_that_was_not_kept_asks_nothing(self):
        self.assertEqual(self.flow("a", "label", dies="Go on where"), "DEAD")
        hook = self.dir / "far.git" / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assertEqual((self.flow("b", "label"), self.asked()), ("RED", []))

    def test_only_after_his_decision_it_goes_on_and_only_with_what_is_missing(self):
        """Stopped by the limit; the mark is taken from the private branch by hand, after his yes: the kept answers are not asked again."""
        self.assertEqual(self.flow("a", "label", how={"label_B": "limit"}), "RED")
        self.assertEqual((self.flow("b", "label"), len(self.asked())), ("RED", 55))
        self.git("clone", "-q", "-b", "calib-d138", "far.git", "hand", at=self.dir)
        self.git("rm", "-q", "nba/eval/calib/stage1/open.json", at=self.dir / "hand")
        self.git("commit", "-qm", "his decision", at=self.dir / "hand")
        self.git("push", "-q", "origin", "HEAD:calib-d138", at=self.dir / "hand")
        self.assertEqual((self.flow("c", "label"), len(self.asked()), len(set(self.asked())), self.marked()), ("GREEN", 70, 70, False))

    def test_the_mark_is_taken_away_in_one_place_only(self):
        self.assertEqual(FLOW.count("d138_keep.sh close"), 1)
        step = next(x for x in FLOW.split("\n      - ") if "d138_keep.sh close" in x)
        self.assertIn("if: success() && steps.open.outcome == 'success'", step)
        self.assertNotIn("always()", step)
        text = (ROOT / "scripts" / "d138_keep.sh").read_text(encoding="utf-8")
        close = text[text.index("  close)"):]
        self.assertEqual(text.count("rm -f"), 1)
        self.assertLess(close.index("    save "), close.index("count check"))
        self.assertLess(close.index("count check"), close.index("rm -f"))


if __name__ == "__main__":
    unittest.main()
