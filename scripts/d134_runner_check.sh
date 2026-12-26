#!/usr/bin/env bash
# D134, only on the branch runner-test/d134: proves scripts/offline_tests.sh on the machine it runs on. The script itself is
# never changed here: 2 and 3 work on copies of the repository whose tests are one probe, 4 runs the real thing.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
work="${RUNNER_TEMP:-/tmp}/d134"
fail() { echo "NOT PROVEN: $*" >&2; exit 1; }

copy() {   # a copy with the probe as its only test; the probe leaves a mark the moment it starts
  rm -rf "$work/$1"; mkdir -p "$work/$1/tests" "$work/$1/scripts"
  cp scripts/offline_tests.sh "$work/$1/scripts/"
  cat > "$work/$1/tests/test_probe.py" <<'P'
import os, pathlib, socket, subprocess, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
(ROOT / "STARTED").write_text("yes")
OUT = {
    "another Python": [sys.executable, "-c", "import socket; socket.create_connection(('1.1.1.1', 443), 8)"],
    "a name": [sys.executable, "-c", "import socket; socket.getaddrinfo('github.com', 443)"],
    "curl": ["curl", "-sS", "-m", "8", "-o", "/dev/null", "https://github.com"],
    "git": ["git", "ls-remote", "https://github.com/0m3n1t0/nba-rumors", "HEAD"],
}
class Probe(unittest.TestCase):
    def test_nothing_gets_out(self):
        self.assertEqual(os.getuid(), int(os.environ["D134_UID"]), "the tests must run as the ordinary user")
        for name, cmd in OUT.items():
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            print(f"  {name}: exit {r.returncode}, {(r.stderr.strip().splitlines() or [''])[-1][:140]}")
            self.assertNotEqual(r.returncode, 0, f"{name} got out")
        s = socket.create_server(("127.0.0.1", 0))
        socket.create_connection(s.getsockname(), 5).close()
        print("  localhost: works")
P
}

must_refuse() {   # $1 the copy, $2 what is broken in it
  local code=0
  bash "$work/$1/scripts/offline_tests.sh" > "$work/$1.log" 2>&1 || code=$?
  sed 's/^/    /' "$work/$1.log"
  [ "$code" != 0 ] || fail "$2: the step was green"
  [ ! -e "$work/$1/STARTED" ] || fail "$2: a test started"
  echo "PROVEN: $2: exit $code, no test started"
}

export D134_UID; D134_UID=$(id -u)
case "${1:-}" in
  machine)
    id; uname -r; . /etc/os-release; echo "$PRETTY_NAME"; command -v python sudo unshare setpriv; python --version
    unshare --version; echo "LD_LIBRARY_PATH=${LD_LIBRARY_PATH:-}"
    [ "$D134_UID" != 0 ] || fail "root here, an ordinary user on GitHub"
    # the four calls of the probe must succeed outside, or "nothing gets out" would prove nothing
    python -c "import socket; socket.create_connection(('1.1.1.1', 443), 8)" || fail "another Python does not get out outside either"
    python -c "import socket; socket.getaddrinfo('github.com', 443)" || fail "a name is not found outside either"
    curl -sS -m 20 -o /dev/null https://github.com || fail "curl does not work outside either"
    git ls-remote https://github.com/0m3n1t0/nba-rumors HEAD > /dev/null || fail "git does not work outside either"
    echo "PROVEN: outside, all four calls get out"
    sudo -n true || fail "no sudo without a password here: the script cannot cut the network"     # needed by the script, no probe
    echo "PROVEN: sudo works without a password" ;;
  isolated)
    copy good
    bash "$work/good/scripts/offline_tests.sh" || fail "the probe is red"
    [ -e "$work/good/STARTED" ] || fail "the probe never ran"
    echo "PROVEN: with the network cut, nothing gets out" ;;
  refused)
    copy no-cut                                    # the network is left as it is: the script's own look at it must refuse
    sed -i 's/unshare --net -- //' "$work/no-cut/scripts/offline_tests.sh"
    ! grep -q 'unshare --net' "$work/no-cut/scripts/offline_tests.sh" || fail "the copy was not changed"
    must_refuse no-cut "the network was not cut"
    copy no-sudo                                   # sudo says no
    mkdir -p "$work/bin"; printf '#!/bin/sh\necho "sudo: a password is required" >&2\nexit 1\n' > "$work/bin/sudo"; chmod +x "$work/bin/sudo"
    PATH="$work/bin:$PATH" must_refuse no-sudo "sudo is refused"
    copy no-unshare                                # the system refuses a network of its own
    sed -i 's/unshare --net --/unshare --no-such-option --/' "$work/no-unshare/scripts/offline_tests.sh"
    grep -q 'no-such-option' "$work/no-unshare/scripts/offline_tests.sh" || fail "the copy was not changed"
    must_refuse no-unshare "unshare fails" ;;
  suite)
    bash scripts/offline_tests.sh 2>&1 | tee "$work-suite.log"      # pipefail: a red suite is a red step
    grep -qE '^Ran 6[0-9][0-9] tests' "$work-suite.log" || fail "the full suite did not run"
    tail -1 "$work-suite.log" | grep -qx 'OK' || fail "not a clean OK (a skipped test counts as not clean)"
    echo "PROVEN: the full suite passes with no network" ;;
  *) fail "machine | isolated | refused | suite" ;;
esac
