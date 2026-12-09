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

# D116 (class R1, his answers 2026-12-09): no test ever calls a real Claude model, and no test
# result depends on a model's answer or on whether a Claude CLI is installed and signed in. Every
# model call of the code is `subprocess.run(["claude", "-p", ...])` by name (script.py, editor.py,
# media.py, skills.py); the tests replace only that call with this mock: by default it behaves as
# where no Claude CLI is installed - exactly the GitHub Actions "Safety tests" step, which runs
# before Claude is installed (FileNotFoundError, which the code already handles). A test that needs
# an answer gives one with model_answers(...). Production code is not changed: outside the tests
# subprocess.run is the real one. (Found 2026-12-09: in a Claude Code cloud session the CLI is
# signed in, test_gate_and_repair followed the real model's verdict and failed there only; the
# archived 3748715 was the historical reference.)
import contextlib as _contextlib
import subprocess as _subprocess

_real_run = _subprocess.run
MODEL_CALLS: list[list[str]] = []     # every intercepted model call, for the tests that check it
_answer = None                        # None: no CLI installed; else a function(args, **kw) -> CompletedProcess


def is_model_call(args) -> bool:
    return isinstance(args, (list, tuple)) and len(args) > 1 and args[0] == "claude" and "-p" in args


def _run(args, *a, **kw):
    if is_model_call(args):
        MODEL_CALLS.append(list(args))
        if _answer is None:
            raise FileNotFoundError(2, "No such file or directory", "claude")
        return _answer(args, *a, **kw)
    return _real_run(args, *a, **kw)


@_contextlib.contextmanager
def model_answers(fn):
    """Inside the block, a model call gets fn(args, **kw) (a subprocess.CompletedProcess)."""
    global _answer
    old, _answer = _answer, fn
    try:
        yield
    finally:
        _answer = old


_subprocess.run = _run
