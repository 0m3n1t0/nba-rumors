"""Tests for scripts/graphify_model.py against a fake `claude` (no model is called): the call is
isolated, every call is logged, the caps hold, failures count as no answer, text stays UTF-8."""
import json
import re
import os
import sys
import tempfile
import textwrap
import time
import unittest
import unittest.mock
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
    if args == ["--help"]:
        print("  --json-schema <schema>  --add-dir <dirs...>"); sys.exit(0)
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
    if mode == "slow":
        time.sleep(1)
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

    def test_the_anchor_prompt_names_every_edge_end(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"nodes": [], "edges": []})
        self.model().anchor({"file": "CLAUDE.md", "text": "## Graph sync\n- run `python scripts/graphify_sync.py pull`",
                             "nodes": [], "edges": [{"source": "claude_graph_sync", "target": "scripts_graphify_sync",
                                                     "relation": "references"}],
                             "endpoints": {"claude_graph_sync": {"label": "Graph sync", "file": "CLAUDE.md", "heading": True},
                                           "scripts_graphify_sync": {"label": "graphify_sync.py",
                                                                     "file": "scripts/graphify_sync.py", "heading": False}}})
        prompt = self.calls()[0]["prompt"]
        self.assertIn('- claude_graph_sync ("Graph sync", a heading of this document) --references--> '
                      'scripts_graphify_sync ("graphify_sync.py", in scripts/graphify_sync.py)', prompt)

    def test_only_listed_options_are_passed(self):
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"matches": []})
        self.model().map({"old": {"id": "a", "label": "A", "file": "f", "old_text": "x", "new_text": "y"}, "candidates": []})
        used = {a for a in self.calls()[0]["args"] if a.startswith("-")}
        self.assertEqual(used - set(gm.CLI_FLAGS), set())

    def test_prompt_too_long_is_not_sent(self):
        with self.assertRaises(rc.ModelUnavailable):
            self.model().anchor({"file": "f", "text": "x" * (gm.MAX_PROMPT + 1), "nodes": [], "edges": []})
        self.assertEqual(self.calls(), [])


MONTH = lambda: time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())     # noqa: E731


class TestGraphifyMeter(Base):
    """graphify's own claude calls, through GraphifyMeter. Nothing named claude is ever run: the
    meter's `real` sends the call to the fake instead."""

    def setUp(self):
        import subprocess
        super().setUp()
        self.claude = self.dir / ("claude.cmd" if os.name == "nt" else "claude")
        self.claude.write_text("never run\n", encoding="utf-8")
        self.claude.chmod(0o755)
        self.run_process = subprocess.run                            # not the meter run_graphify puts there
        os.environ["FAKE_CLAUDE_ANSWER"] = json.dumps({"nodes": [{"id": "a", "label": "A"}], "edges": []})

    def real(self, args, *a, **kw):
        if isinstance(args, list) and args and Path(str(args[0])).stem.lower() == "claude":
            args = [sys.executable, str(self.dir / "fake_claude.py"), *args[1:]]
        return self.run_process(args, *a, **kw)

    def meter(self, kind="graphify-extract", **kw):
        caps = {"run": "r1", "max_calls": 4, "budget_usd": 0.10, "monthly_budget_usd": 1.00, **kw}
        return gm.GraphifyMeter(self.ledger, kind, purpose="test", real=self.real, **caps)

    def ask(self, meter, *extra, model="claude-haiku-5-5", prompt="extract this"):
        args = [str(self.claude), "-p", "--output-format", "json", "--no-session-persistence", *extra,
                *(["--model", model] if model else [])]
        return meter(args, input=prompt, capture_output=True, text=True, encoding="utf-8")

    def test_a_call_is_admitted_isolated_and_logged(self):
        proc = self.ask(self.meter(), "--tools", "", "--json-schema", "{}")
        self.assertEqual(proc.returncode, 0)
        (call,) = self.calls()
        args = call["args"]
        self.assertLessEqual(float(args[args.index("--max-budget-usd") + 1]), 0.10)
        self.assertEqual(call["files"], [])                          # an empty folder: no CLAUDE.md, no repo
        (row,) = self.ledger_rows()
        self.assertEqual({k: row[k] for k in ("kind", "run", "made", "ok", "input_tokens", "cache_read_input_tokens",
                                              "output_tokens", "cost_reported_usd", "cost_basis", "prompt_chars")},
                         {"kind": "graphify-extract", "run": "r1", "made": True, "ok": True, "input_tokens": 1000,
                          "cache_read_input_tokens": 2000, "output_tokens": 100, "cost_reported_usd": 0.0002,
                          "cost_basis": "usage", "prompt_chars": len("extract this")})
        self.assertAlmostEqual(row["cost_estimated_usd"], (1000 * 0.10 + 2000 * 0.01 + 100 * 0.50) / 1e6)

    def test_images_keep_the_folder_graphify_gave_them(self):
        self.ask(self.meter(images=1), "--add-dir", str(self.dir))
        self.assertNotEqual(self.calls()[0]["files"], [])
        self.assertEqual(self.ledger_rows()[0]["cost_basis"], "usage")

    def test_the_call_cap_holds_and_a_refused_call_never_starts(self):
        m = self.meter(max_calls=1)
        self.ask(m)
        proc = self.ask(m)
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["is_error"], True)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "call cap reached")

    def test_the_run_budget_is_checked_against_the_worst_case(self):
        worst = gm.worst_case(len("extract this"))
        m = self.meter(budget_usd=worst * 1.5)
        self.ask(m)                                                  # fits; it costs 0.0002 in the end
        self.ask(m)                                                  # 0.0002 + the worst case still fits
        self.assertEqual(self.ask(self.meter(budget_usd=worst * 0.99)).returncode, 1)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "budget reached")
        self.assertEqual(len(self.calls()), 2)

    def test_the_month_counts_every_kind(self):
        self.ledger.write_text(json.dumps({"utc": MONTH(), "time": MONTH(), "run": "old", "kind": "verify",
                                           "made": True, "cost_reported_usd": 0.99}) + "\n", encoding="utf-8")
        self.assertEqual(self.ask(self.meter()).returncode, 1)
        self.assertEqual(self.ledger_rows()[-1]["refused"], "monthly budget reached")
        self.assertEqual(self.calls(), [])

    def test_calls_in_parallel_cannot_pass_the_cap_or_the_budget(self):
        import threading
        os.environ["FAKE_CLAUDE_MODE"] = "slow"
        m = self.meter(max_calls=3)
        threads = [threading.Thread(target=self.ask, args=(m,)) for _ in range(8)]
        [t.start() for t in threads], [t.join() for t in threads]
        made = lambda: [r for r in self.ledger_rows() if r.get("made")]   # the fake's own log races; the ledger is locked
        self.assertEqual((len(made()), sum(1 for r in self.ledger_rows() if r.get("refused") == "call cap reached")), (3, 5))
        self.ledger.unlink()
        worst = gm.worst_case(len("extract this"))
        m = self.meter(budget_usd=worst * 2.5)                       # two worst cases in flight at a time at most
        threads = [threading.Thread(target=self.ask, args=(m,)) for _ in range(6)]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual(len(made()), 2)                             # all six start together: two fit
        self.assertEqual(sum(1 for r in self.ledger_rows() if r.get("refused") == "budget reached"), 4)

    def test_unreadable_usage_is_charged_the_worst_case(self):
        os.environ["FAKE_CLAUDE_MODE"] = "garbage"
        self.ask(self.meter())
        (row,) = self.ledger_rows()
        self.assertEqual((row["made"], row["cost_basis"]), (True, "worst case"))
        self.assertEqual(row["cost_estimated_usd"], gm.worst_case(len("extract this")))
        self.assertIn("error", row)

    def test_a_call_without_the_pinned_model_is_refused(self):
        for model in (None, "claude-opus-5-5"):
            self.assertEqual(self.ask(self.meter(), model=model).returncode, 1)
        self.assertTrue(all(r["refused"].startswith("model ") for r in self.ledger_rows()))
        self.assertEqual(self.calls(), [])

    def test_a_model_without_a_price_is_refused_before_it_starts(self):
        self.assertTrue(gm.priced("claude-haiku-5-5"))
        self.assertEqual(self.ask(self.meter(model="claude-haiku-5-5")).returncode, 0)     # known: admitted
        for unknown in ("claude-unknown-9", "claude-opus-5-5"):
            self.assertFalse(gm.priced(unknown))
            proc = self.ask(self.meter(model=unknown, budget_usd=100, monthly_budget_usd=100), model=unknown)
            self.assertEqual(proc.returncode, 1)
            self.assertIn(f"no price for model {unknown}", json.loads(proc.stdout)["result"])
            row = self.ledger_rows()[-1]
            self.assertEqual((row["made"], row["refused"]), (False, f"no price for model {unknown}: not started"))
            self.assertNotIn("cost_estimated_usd", row)
        self.assertEqual(len(self.calls()), 1)                       # only the known model's call ran
        s = gm.ledger_summary(self.ledger, kinds=("graphify-extract",))
        self.assertEqual((s["calls_made"], s["refused"], s["cost_reported_usd"]), (1, 2, 0.0002))

    def test_other_commands_pass_through_unlogged(self):
        m = self.meter(max_calls=0)
        self.assertIn("--json-schema", m([str(self.claude), "--help"], capture_output=True, text=True).stdout)
        self.assertEqual(m([sys.executable, "-c", "print(1)"], capture_output=True, text=True).stdout.strip(), "1")
        self.assertFalse(self.ledger.exists())

    def test_graphify_extraction_and_labeling_calls_go_through_it(self):
        """graphify's own code (llm._call_claude_cli, llm._call_llm), as run_graphify runs it."""
        try:
            from graphify import llm
        except ImportError:
            self.skipTest("graphify is not installed")
        env = gm.meter_env("graphify-extract", self.ledger, "r1", "test", 2, 0.10, 1.00)
        saved = {k: os.environ.get(k) for k in (*env, "PATH", "GRAPHIFY_CLAUDE_CLI_MODEL")}
        os.environ.update(env, PATH=str(self.dir) + os.pathsep + os.environ["PATH"],
                          GRAPHIFY_CLAUDE_CLI_MODEL="claude-haiku-5-5")
        llm._JSON_SCHEMA_SUPPORT.clear()
        try:
            def main():
                llm._call_claude_cli("--- voice.md\nRead this before every script.")
                os.environ["FAKE_CLAUDE_ANSWER"] = "{}"
                llm._call_llm("name these communities", backend="claude-cli")
                llm._call_claude_cli("a third call")                 # over the cap of 2: refused
            with self.assertRaises(RuntimeError) as refused:
                self.run_metered(main)
            self.assertIn("graphify meter: call cap reached", str(refused.exception))
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
            llm._JSON_SCHEMA_SUPPORT.clear()
        made = [c for c in self.calls()]
        self.assertEqual(len(made), 2)
        for call in made:
            args = call["args"]
            self.assertEqual(args[args.index("--tools") + 1], "")
            self.assertEqual(args[args.index("--setting-sources") + 1], "")
            for flag in ("--strict-mcp-config", "--disable-slash-commands", "--max-budget-usd"):
                self.assertIn(flag, args)
            self.assertEqual(args[args.index("--model") + 1], "claude-haiku-5-5")
            self.assertEqual(set(a for a in args if a.startswith("-")) - set(gm.GRAPHIFY_CLI_FLAGS), set())
            self.assertEqual(call["files"], [])
        self.assertIn("--json-schema", made[0]["args"])
        rows = self.ledger_rows()
        self.assertEqual([r.get("refused") for r in rows], [None, None, "call cap reached"])
        self.assertTrue(all(r["kind"] == "graphify-extract" for r in rows))

    def run_metered(self, main):
        """run_graphify, with this test's fake behind the meter."""
        real = self.real
        orig = gm.GraphifyMeter.__init__

        def init(meter, *a, **kw):
            orig(meter, *a, **{**kw, "real": real})
        with unittest.mock.patch.object(gm.GraphifyMeter, "__init__", init):
            return gm.run_graphify(["extract", "."], env=dict(os.environ), main=main)

    def test_run_graphify_refuses_without_the_hash_seed(self):
        env = {k: v for k, v in gm.meter_env("graphify-label", self.ledger, "r", "t", 1, 0.05, 1.0).items()
               if k != "PYTHONHASHSEED"}
        with self.assertRaises(SystemExit):
            gm.run_graphify(["label", "."], env=env, main=lambda: self.fail("graphify ran"))

    def test_meter_env_isolates_and_keeps_images_readable(self):
        import shlex
        env = gm.meter_env("graphify-extract", self.ledger, "r", "t", 4, 0.10, 1.00)
        self.assertEqual(shlex.split(env["GRAPHIFY_CLAUDE_CLI_ARGS"]),
                         ["--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--tools", ""])
        self.assertEqual((env["GRAPHIFY_MAX_RETRY_DEPTH"], env["PYTHONHASHSEED"]), ("0", "0"))
        with_images = gm.meter_env("graphify-extract", self.ledger, "r", "t", 4, 0.10, 1.00, images=2)
        self.assertNotIn("--tools", shlex.split(with_images["GRAPHIFY_CLAUDE_CLI_ARGS"]))
        self.assertEqual(with_images["GRAPHIFY_METER_IMAGES"], "2")


class TestGraphifyPlan(Base):
    def test_plan_follows_graphify_chunks_and_refuses_papers(self):
        try:
            import graphify  # noqa: F401
        except ImportError:
            self.skipTest("graphify is not installed")
        (self.dir / "a").mkdir(), (self.dir / "b").mkdir()
        (self.dir / "a" / "one.md").write_text("# One\n" + "text\n" * 50, encoding="utf-8")
        (self.dir / "a" / "two.md").write_text("# Two\n" + "ტექსტი\n" * 50, encoding="utf-8")
        small = gm.plan_extraction([self.dir / "a" / "one.md", self.dir / "a" / "two.md"])
        self.assertEqual(len(small), 1)                              # graphify packs them into one call
        two = len("ტექსტი\n".encode("utf-8")) * 50
        self.assertGreaterEqual(small[0], gm.worst_case(two))        # bytes, not characters
        (self.dir / "b" / "big.md").write_text("# Big\n" + ("line of text here\n" * 20000), encoding="utf-8")
        plan = gm.plan_extraction([self.dir / "a" / "one.md", self.dir / "a" / "two.md", self.dir / "b" / "big.md"])
        self.assertGreaterEqual(len(plan), 2)                        # 360,000 characters: over one chunk
        self.assertGreaterEqual(sum(plan), gm.worst_case(360_000))
        with self.assertRaises(ValueError):
            gm.plan_extraction([self.dir / "paper.pdf"])

    def test_preflight_and_label_calls(self):
        self.assertIsNone(gm.preflight(self.ledger, "graphify-extract", [0.02, 0.02], 4, 0.10, 1.00, "r"))
        self.assertIn("planned, cap 1", gm.preflight(self.ledger, "graphify-extract", [0.02, 0.02], 1, 0.10, 1.00, "r"))
        self.assertIn("a run", gm.preflight(self.ledger, "graphify-extract", [0.06, 0.06], 4, 0.10, 1.00, "r"))
        self.ledger.write_text(json.dumps({"utc": MONTH(), "time": MONTH(), "run": "x", "kind": "anchor",
                                           "made": True, "cost_reported_usd": 0.97}) + "\n", encoding="utf-8")
        self.assertIn("a month", gm.preflight(self.ledger, "graphify-extract", [0.02, 0.02], 4, 0.10, 1.00, "r"))
        self.assertEqual(gm.label_calls(0, self.ledger, "r", {}), 0)
        self.ledger.unlink()
        self.assertEqual(gm.label_calls(3, self.ledger, "r", {}), 1)
        self.assertEqual(gm.label_calls(250, self.ledger, "r", {}), 2)    # 3 batches, cap 2
        self.assertEqual(gm.label_calls(3, self.ledger, "r", {"GRAPHIFY_LABEL_BUDGET_USD": "0.001"}), 0)

    def test_estimates_need_a_price_for_the_configured_model(self):
        try:
            import graphify  # noqa: F401
        except ImportError:
            self.skipTest("graphify is not installed")
        doc = self.dir / "one.md"
        doc.write_text("# One\ntext\n", encoding="utf-8")
        self.assertEqual(len(gm.plan_extraction([doc], "claude-haiku-5-5")), 1)
        with self.assertRaises(ValueError) as no_price:
            gm.plan_extraction([doc], "claude-unknown-9")
        self.assertIn("no price for model claude-unknown-9", str(no_price.exception))
        env = {"GRAPHIFY_CLAUDE_CLI_MODEL": "claude-unknown-9"}
        with unittest.mock.patch.dict(os.environ, env):
            with self.assertRaises(ValueError):
                gm.plan_extraction([doc])                            # the model graphify will be asked for
        self.assertEqual(gm.label_calls(3, self.ledger, "r", env), 0)
        self.assertEqual(gm.label_calls(3, self.ledger, "r", {"GRAPHIFY_CLAUDE_CLI_MODEL": "claude-haiku-5-5"}), 1)

    def test_reconcile_caps_and_first_run_ignore_graphify_calls(self):
        m = self.model(max_calls=1)
        m.log({"time": "2026-12-08T00:00:00", "utc": MONTH(), "run": m.run, "kind": "graphify-extract", "made": True,
               "cost_estimated_usd": 0.05})
        self.assertEqual(m.spent()[:2], (0, 0))
        self.assertAlmostEqual(m.spent_this_month(), 0.05)
        self.assertEqual(gm.from_env(self.ledger, "t", {}).max_calls, 4)     # still the first reconcile run
        self.assertEqual(gm.ledger_summary(self.ledger, kinds="reconcile")["calls_made"], 0)
        self.assertEqual(gm.ledger_summary(self.ledger, kinds=("graphify-extract",))["calls_made"], 1)


class TestCliContract(unittest.TestCase):
    """The real CLI (GRAPHIFY_CLAUDE_FOR_CONTRACT, else the one on PATH) knows every option the
    calls pass, graphify_model's own and graphify's. With GRAPHIFY_CONTRACT_VERSION (the workflow
    sets the pinned CLAUDE_CODE_VERSION) the CLI must be that version. No model is called: only
    `--version` and `--help`."""

    def test_the_cli_knows_every_option(self):
        import subprocess
        cli = os.environ.get("GRAPHIFY_CLAUDE_FOR_CONTRACT")
        try:
            cmd = [cli] if cli else gm.resolve_claude()
        except rc.ModelUnavailable:
            self.skipTest("no Claude Code CLI here")
        run = lambda *a: subprocess.run([*cmd, *a], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        version, text = run("--version").strip(), run("--help")
        pinned = os.environ.get("GRAPHIFY_CONTRACT_VERSION")
        if pinned:
            self.assertEqual(version.split()[0], pinned, version)
        flags = sorted(set(gm.CLI_FLAGS) | set(gm.GRAPHIFY_CLI_FLAGS))
        missing = [f for f in flags if not re.search(rf"(^|[\s,]){re.escape(f)}([\s,=<]|$)", text, re.M)]
        self.assertEqual(missing, [], f"{version}: {missing}")
        print(f"\n[contract] {version}: all {len(flags)} options known", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
