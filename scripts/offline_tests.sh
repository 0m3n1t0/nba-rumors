#!/usr/bin/env bash
# D134 (class R1): the whole test suite, with no network at all. tests/clean_env.py stops the tests' own Python; this
# takes the network away from everything they start too (ffmpeg, curl, git, another Python). Linux gives the run a network
# of its own that holds only this computer itself (localhost). Nothing is caught or hidden here: when the network cannot
# be taken away, or is still there, the tests do not run and the step is red.
# Used by the "Safety tests" step of collect.yml, eval.yml and calib.yml. By hand: bash scripts/offline_tests.sh
# NOT stopped: a program outside this run that answers on a unix socket file (its owner's groups are given up, so
# Docker's socket is closed).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ "${1:-}" != "--inside" ]; then
  python=$(command -v python)
  root=(); [ "$(id -u)" = 0 ] || root=(sudo -n --preserve-env)
  # sudo drops PATH and LD_LIBRARY_PATH even so: they are given again by name
  exec "${root[@]}" unshare --net -- env "PATH=$PATH" "LD_LIBRARY_PATH=${LD_LIBRARY_PATH:-}" "HOME=$HOME" \
    bash "$PWD/scripts/offline_tests.sh" --inside "$(id -u)" "$(id -g)" "$python"
fi

# localhost is switched on (Python, so nothing has to be installed): ifreq of lo, SIOCSIFFLAGS, IFF_UP | IFF_RUNNING
"$4" -c 'import fcntl, socket, struct; fcntl.ioctl(socket.socket(), 0x8914, struct.pack("16sH14s", b"lo", 0x41, b""))'
# read from the kernel, not from what unshare said: one interface, lo, and no way out
cards=$(tail -n +3 /proc/self/net/dev | cut -d: -f1 | tr -d ' ' | sort | xargs)
ways=$(tail -n +2 /proc/self/net/route | wc -l)
if [ "$cards" != lo ] || [ "$ways" != 0 ]; then
  echo "OFFLINE TESTS REFUSED: the network is still there (interfaces: $cards; routes: $ways)" >&2
  exit 1
fi
echo "offline tests: no network but this computer itself"
[ -n "${LD_LIBRARY_PATH:-}" ] || unset LD_LIBRARY_PATH
# this machine's own git settings (a commit signer that answers on the real localhost, say) are not part of the tests
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
# the user who started it again, with no way back to more rights (and so to the real network). GitHub's machine starts it as an
# ordinary user; a root starter (a container, by hand) stays root and keeps root's rights
exec setpriv --reuid "$2" --regid "$3" --clear-groups --inh-caps=-all --no-new-privs "$4" -m unittest discover -s tests
