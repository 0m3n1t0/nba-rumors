"""D90d follow-up (his answer 2026-11-26, class R1: the tests run the same here and on GitHub).
The workflows set settings for the whole run (collect.yml: NBA_FORMATS "receipts" since D90d), and
the "Safety tests" step inherited them, so a test that assumed the format off failed on GitHub only
(run 45772374347). Every test file imports this module before any module of src/, so the tests see
the code's own defaults wherever they run; a test that needs a setting sets it itself."""
import os

WORKFLOW_SETTINGS = ("CHANNEL", "SHORTS_PER_RUN", "CLAUDE_MODEL", "CLAUDE_MODEL_LIGHT", "MUSIC_UNDER_DB",
                     "NBA_FORMATS")
for _name in WORKFLOW_SETTINGS:
    os.environ.pop(_name, None)

# Class R1 (his answer 2026-12-08): no test ever calls a model. Where the Claude Code CLI is
# installed and signed in (a Claude Code on the web session) `claude -p` answered for real: ten
# Sonnet calls a suite run, and test_gate_and_repair went with the model's verdict of the day.
# Every model call of the code is `subprocess.run(["claude", "-p", ...])` by name: here it ends as
# a failed CLI (exit 1), as where no CLI is signed in, so the tests run the same everywhere. A test
# that wants an answer mocks the call itself; the CLI contract test runs the CLI by its full path,
# `--version` and `--help` only.
import subprocess as _subprocess

_real_run = _subprocess.run


def _no_model(args, *a, **kw):
    if isinstance(args, (list, tuple)) and args and args[0] == "claude" and "-p" in args:
        text = kw.get("text") or kw.get("universal_newlines") or kw.get("encoding")
        out = "" if text else b""
        msg = "the tests never call a model (tests/clean_env.py)"
        return _subprocess.CompletedProcess(args, 1, out, msg if text else msg.encode())
    return _real_run(args, *a, **kw)


_subprocess.run = _no_model
