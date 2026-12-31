"""D90d follow-up (his answer 2026-11-26, class R1: the tests run the same here and on GitHub).
The workflows set settings for the whole run (collect.yml: NBA_FORMATS "receipts" since D90d), and
the "Safety tests" step inherited them, so a test that assumed the format off failed on GitHub only
(run 45772374347). Every test file imports this module before any module of src/, so the tests see
the code's own defaults wherever they run; a test that needs a setting sets it itself."""
import os
import sys

WORKFLOW_SETTINGS = ("CHANNEL", "SHORTS_PER_RUN", "CLAUDE_MODEL", "CLAUDE_MODEL_LIGHT", "MUSIC_UNDER_DB",
                     "NBA_FORMATS", "MUSIC_MIX")
for _name in WORKFLOW_SETTINGS:
    os.environ.pop(_name, None)

# 2026-12-31 (class R1): nor does what the starter pipes in reach a test. ffmpeg reads the keyboard keys from its input:
# git gives the pre-push hook the pushed branch's name, the "-" in it silenced an ffmpeg, and a sound that was there
# was "no sound". A program a test starts finds an empty input unless the test gives it one.
_empty = os.open(os.devnull, os.O_RDONLY)
os.dup2(_empty, 0)
os.close(_empty)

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

# D134 (class R1, 2026-12-25): the tests' own process does not reach the internet, wherever it runs. One
# test had asked Wikimedia Commons for real, and nothing showed it: the code catches a failed connection and
# goes on. Here the attempt itself raises what `except Exception` does not catch, and a test whose code caught
# even that is failed when it ends. This computer itself (localhost, unix sockets) stays allowed. Production
# code is not changed: it never imports this file.
# NOT A FULL ISOLATION. What this file cannot stop:
#  1. a child process other than git (another Python, ffmpeg, ffprobe, curl): it has sockets of its own;
#  2. git, when a test gives it an environment of its own: only GIT_ALLOW_PROTOCOL holds it to local folders;
#  3. code that goes round Python's socket module: a C library with its own connections, or _socket itself;
#  4. whatever runs before this file is imported, and a test file that does not import it;
#  5. a proxy or tunnel on this computer itself, when the code names it (localhost stays allowed); the proxy
#     settings of the environment are taken away below, so nothing finds one by itself;
#  6. in a forked copy of the tests' process an attempt is refused but not counted in the parent's list.
# A test must not start a child with an outside address. Only the system can close all of it: the "Safety tests"
# step of the workflows runs in scripts/offline_tests.sh, a network of its own with this computer alone in it. An
# ordinary "python -m unittest" (by hand, the pre-push hook) has only this file.
import ipaddress as _ipaddress
import socket as _socket
import unittest as _unittest

os.environ["GIT_ALLOW_PROTOCOL"] = "file"
# 2026-12-25: a Claude cloud session reaches the internet through a proxy on localhost, named by these settings: a
# test's request went out that way, past the ban. The children of the tests do not get them either.
for _name in [n for n in os.environ if n.lower().endswith("_proxy")]:         # every name Python's urllib takes for one
    os.environ.pop(_name)
NETWORK_CALLS: list[str] = []         # every refused attempt


class NetworkInTest(BaseException):
    """A test tried to reach the internet: give it a stand-in for that call."""


def _local(host) -> bool:
    host = host.decode("ascii", "replace") if isinstance(host, bytes) else host
    if host in (None, "", "localhost"):
        return True
    try:
        ip = _ipaddress.ip_address(str(host).split("%")[0])
    except ValueError:
        return False                                                  # a name: it would be asked for outside
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback


def _refuse(host) -> None:
    NETWORK_CALLS.append(str(host))
    raise NetworkInTest(f"this test tried to reach {host}: no test may use the network (tests/clean_env.py)")


_real_lookup = _socket.getaddrinfo


def _asks_nobody(host) -> bool:
    """An address written as a number, in any form, is read on this computer: no name server is asked."""
    try:
        return _local(host) or bool(_real_lookup(host, None, flags=_socket.AI_NUMERICHOST))
    except (OSError, UnicodeError):
        return False


def _guard(real, host_of, allowed):
    def guarded(*args, **kw):
        host = host_of(*args, **kw)
        if not allowed(host):
            _refuse(host)
        return real(*args, **kw)
    return guarded


def _address(sock, address, *_):
    return address[0] if isinstance(address, tuple) else None         # a unix socket's address is a path


for _name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex"):
    setattr(_socket, _name, _guard(getattr(_socket, _name), lambda host, *a, **kw: host, _asks_nobody))
for _name in ("connect", "connect_ex"):
    setattr(_socket.socket, _name, _guard(getattr(_socket.socket, _name), _address, _local))
_socket.socket.sendmsg = _guard(_socket.socket.sendmsg, lambda sock, data, anc=(), flags=0, to=None: _address(sock, to), _local)
_socket.gethostbyaddr = _guard(_socket.gethostbyaddr, lambda host: host, _local)            # these two ask a name server
_socket.getnameinfo = _guard(_socket.getnameinfo, lambda address, flags: None if flags & _socket.NI_NUMERICHOST else address[0], _local)
_socket.socket.sendto = _guard(_socket.socket.sendto, lambda sock, data, *to: _address(sock, to[-1]), _local)   # UDP: no connect before it

_real_test_run = _unittest.TestCase.run


def _test_run(self, result=None):
    before = len(NETWORK_CALLS)
    result = result if result is not None else self.defaultTestResult()
    bad = len(result.errors) + len(result.failures)
    _real_test_run(self, result)
    tried = NETWORK_CALLS[before:]
    if tried and len(result.errors) + len(result.failures) == bad:    # the code hid it: say it here
        try:
            raise NetworkInTest(f"this test tried to reach {', '.join(tried)} and the code hid it")
        except NetworkInTest:
            result.addError(self, sys.exc_info())
    return result


_unittest.TestCase.run = _test_run
