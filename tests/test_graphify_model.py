"""Tests for scripts/graphify_model.py against a fake `claude` (no model is called): the call is
isolated, every call is logged, the caps hold, failures count as no answer, text stays UTF-8."""
import json
import re
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # also when run by name
import clean_env  # noqa: F401,E402  D90d: the tests see the code's defaults, here and on GitHub

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import graphify_model as gm  # noqa: E402
import graphify_reconcile as rc  # noqa: E402

FAKE = textwrap.dedent('''
    import json, os, re, sys, time
    args = sys.argv[1:]
    prompt = sys.stdin.buffer.read().decode("utf-8")
    with open(os.environ["FAKE_CLAUDE_LOG"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"args": args, "cwd": os.getcwd(), "files": os.listdir("."), "prompt": prompt},
                            ensure_ascii=False) + "\\n")
    mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
    usage = {"input_tokens": 1000, "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 0, "output_tokens": 100}
    if mode == "error":
        print(json.dumps({"type": "result", "is_error": True, "result": "boom", "usage": usage})); sys.exit(1)
    if mode == "garbage":
        print("not json"); sys.exit(0)
    if mode == "sleep":
        time.sleep(10)
    answer = json.loads(os.environ.get("FAKE_CLAUDE_ANSWER", "{}"))
    if mode == "echo":     # quote the first document line that has Georgian letters
        doc = prompt.split("<document>")[1].split("</document>")[0]
        line = next(l for l in doc.split("\\n") if re.search("[\\u10d0-\\u10ff]", l))
        answer = {"nodes": [{"id": "n1", "quote": line}], "edges": []}
    sys.stdout.buffer.write(json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": answer,
                                        "usage": usage, "total_cost_usd": 0.0002,
                                        "modelUsage": {"claude-haiku-5-5": {}}}, ensure_ascii=False).encode("utf-8"))
''')


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="graphify-model-test-"))
        (self.dir / "fake_claude.py").write_text(FAKE, encoding="utf-8")
        self.log = self.dir / "fake.jsonl"
        self.ledger = self.dir / "ledger.jsonl"
        self.env = {"FAKE_CLAUDE_LOG": str(self.log), "FAKE_CLAUDE_MODE": "ok", "FAKE_CLAUDE_ANSWER": "{}"}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.addCleanup(self.restore)

    def restore(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def model(self, **kw):
        return gm.ClaudeCliModel(self.ledger, claude=[sys.executable, str(self.dir / "fake_claude.py")],
                                 purpose="test", **kw)

    def calls(self):
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def ledger_rows(self):
        return [json.loads(l) for l in self.ledger.read_text(encoding="utf-8").splitlines()]


class TestCall(Base):
    def test_the_call_is_isolated_and_pinned(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"matches": []})
        self.model().map({"old": {"id": "a", "label": "A", "file": "voice.md", "old_text": "x", "new_text": "y"},
                          "candidates": [{"id": "b", "label": "B", "text": "z"}]})
        (call,) = self.calls()
        args = call["args"]
        opt = lambda k: args[args.index(k) + 1]
        self.assertEqual(opt("--model"), "claude-haiku-5-5")
        self.assertEqual((opt("--tools"), opt("--setting-sources")), ("", ""))
        for flag in ("-p", "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(flag, args)
        self.assertEqual(json.loads(opt("--json-schema")), gm.SCHEMAS["map"])
        self.assertEqual(opt("--system-prompt"), gm.SYSTEM)
        self.assertLessEqual(float(opt("--max-budget-usd")), 0.10)
        self.assertEqual(call["files"], [])                        # an empty folder: no CLAUDE.md, no repo
        self.assertNotIn(str(ROOT), call["cwd"])
        self.assertIn("<old_text>\nx\n</old_text>", call["prompt"])

    def test_every_call_is_logged_with_tokens_and_cost(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"holds": True, "quote": "abc def ghi"})
        self.model().verify({"kind": "edge", "relation": "r", "source": {"id": "s", "label": "S"},
                             "target": {"id": "t", "label": "T"}, "evidence": {}})
        (row,) = self.ledger_rows()
        self.assertEqual({k: row[k] for k in ("purpose", "kind", "model", "answered_by", "made", "ok", "input_tokens",
                                              "cache_read_input_tokens", "output_tokens", "cost_reported_usd")},
                         {"purpose": "test", "kind": "verify", "model": "claude-haiku-5-5", "answered_by": "claude-haiku-5-5",
                          "made": True, "ok": True, "input_tokens": 1000, "cache_read_input_tokens": 2000,
                          "output_tokens": 100, "cost_reported_usd": 0.0002})
        self.assertAlmostEqual(row["cost_estimated_usd"], (1000 * 0.10 + 2000 * 0.01 + 100 * 0.50) / 1e6)
        self.assertIn("seconds", row)
        self.assertEqual(gm.ledger_summary(self.ledger)["calls_made"], 1)

    def test_call_cap_budget_and_kind_limit(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"relationships": []})
        req = {"node": {"id": "n", "label": "N", "file": "f", "text": "t"}, "candidates": [], "relations": ["references"]}
        m = self.model(max_calls=2)
        m.discover(req), m.discover(req)
        with self.assertRaises(rc.ModelUnavailable):
            m.discover(req)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "call cap reached")
        self.ledger.unlink(), self.log.unlink()
        m = self.model(budget_usd=0.0003)                          # 0.0002 a call: the third is refused
        m.discover(req), m.discover(req)
        with self.assertRaises(rc.ModelUnavailable):
            m.discover(req)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "budget reached")
        self.ledger.unlink()
        m = self.model(limits={"discover": 1})
        m.discover(req)
        with self.assertRaises(rc.ModelUnavailable):
            m.discover(req)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "limit for discover reached")

    def test_run_caps_reset_but_the_month_adds_up(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"relationships": []})
        req = {"node": {"id": "n", "label": "N", "file": "f", "text": "t"}, "candidates": [], "relations": ["references"]}
        self.model(max_calls=1, monthly_budget_usd=0.0004).discover(req)       # run 1: 0.0002
        self.model(max_calls=1, monthly_budget_usd=0.0004).discover(req)       # run 2: a new run, 0.0004 in the month
        with self.assertRaises(rc.ModelUnavailable):
            self.model(max_calls=1, monthly_budget_usd=0.0004).discover(req)   # run 3: the month is spent
        self.assertEqual(self.ledger_rows()[-1]["refused"], "monthly budget reached")
        self.assertEqual(len({r["run"] for r in self.ledger_rows() if r.get("made")}), 2)

    def test_the_first_run_has_its_own_cap(self):
        env = {"GRAPHIFY_MODEL_FIRST_RUN_MAX_CALLS": "4", "GRAPHIFY_MODEL_MAX_CALLS": "12",
               "GRAPHIFY_MODEL_BUDGET_USD": "0.10", "GRAPHIFY_MODEL_MONTHLY_BUDGET_USD": "1.00"}
        first = gm.from_env(self.ledger, "t", env)
        self.assertEqual((first.max_calls, first.budget, first.monthly), (4, 0.10, 1.00))
        first.log({"time": "2026-12-08T00:00:00", "run": "x", "kind": "anchor", "made": True})
        self.assertEqual(gm.from_env(self.ledger, "t", env).max_calls, 12)

    def test_failures_are_no_answer(self):
        req = {"node": {"id": "n", "label": "N", "file": "f", "text": "t"}, "candidates": [], "relations": ["references"]}
        for mode, made in (("error", True), ("garbage", False)):
            os.environ["FAKE_CLAUDE_MODE"] = mode
            with self.assertRaises(rc.ModelUnavailable):
                self.model().discover(req)
            row = self.ledger_rows()[-1]
            self.assertEqual((row["made"], "error" in row, row.get("ok")), (made, True, None))
        os.environ["FAKE_CLAUDE_MODE"] = "sleep"
        with self.assertRaises(rc.ModelUnavailable):
            self.model(timeout=1).discover(req)
        self.assertIn("Timeout", self.ledger_rows()[-1]["error"])

    def test_georgian_text_survives_both_ways(self):
        os.environ["FAKE_CLAUDE_MODE"] = "echo"
        doc = "# სათაური\n5. **Stage 3:** სცენარები, ჰუკები და სათაურები.\nplain line"
        out = self.model().anchor({"file": "docs/OPERATIONS.md", "text": doc, "nodes": [{"id": "n1", "label": "x"}], "edges": []})
        self.assertEqual(out["nodes"]["n1"], "# სათაური")
        self.assertIn("სცენარები, ჰუკები", self.calls()[0]["prompt"])
        self.assertEqual(rc.find_quote(out["nodes"]["n1"], doc.split("\n")), [(1, 1)])

    def test_only_listed_options_are_passed(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"matches": []})
        self.model().map({"old": {"id": "a", "label": "A", "file": "f", "old_text": "x", "new_text": "y"}, "candidates": []})
        used = {a for a in self.calls()[0]["args"] if a.startswith("-")}
        self.assertEqual(used - set(gm.CLI_FLAGS), set())

    def test_prompt_too_long_is_not_sent(self):
        with self.assertRaises(rc.ModelUnavailable):
            self.model().anchor({"file": "f", "text": "x" * (gm.MAX_PROMPT + 1), "nodes": [], "edges": []})
        self.assertEqual(self.calls(), [])


class TestCliContract(unittest.TestCase):
    """The real CLI (GRAPHIFY_CLAUDE_FOR_CONTRACT, else the one on PATH) knows every option the
    call passes. No model is called: only `--version` and `--help`."""

    def test_the_cli_knows_every_option(self):
        import subprocess
        cli = os.environ.get("GRAPHIFY_CLAUDE_FOR_CONTRACT")
        try:
            cmd = [cli] if cli else gm.resolve_claude()
        except rc.ModelUnavailable:
            self.skipTest("no Claude Code CLI here")
        run = lambda *a: subprocess.run([*cmd, *a], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        version, text = run("--version").strip(), run("--help")
        missing = [f for f in gm.CLI_FLAGS if not re.search(rf"(^|[\s,]){re.escape(f)}([\s,=<]|$)", text, re.M)]
        self.assertEqual(missing, [], f"{version}: {missing}")
        print(f"\n[contract] {version}: all {len(gm.CLI_FLAGS)} options known", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
