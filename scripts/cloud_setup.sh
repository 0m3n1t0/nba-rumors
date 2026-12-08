#!/bin/bash
# The "nba-rumors" cloud environment's setup script (D115, his answer 2026-12-09), kept here so it is
# versioned; the environment holds a copy (get_environment / update_environment). It runs as root in
# the folder that holds the session's checkouts, each time a container is built fresh.
set -e
# A session that starts without this repository (a scheduled task's session gets none) takes the
# public copy, so the session hooks below exist and SessionStart runs; its self-repair (D115 A) then
# attaches nba-rumors-state. Nothing is replaced or deleted: an existing folder is left as it is.
REF=claude/sweet-allen-hpw8d3   # D115: main once PR #7 is merged
if [ ! -e nba-rumors ]; then
  git clone --depth 1 --branch "$REF" https://github.com/0m3n1t0/nba-rumors nba-rumors \
    || echo "nba-rumors: public clone failed; the session starts without it"
fi
# graphify at the version graphify-sync.yml pins, its Claude skill, and /tmp/civenv
# (the Python the state repo's pre-push test hook runs the full suite with).
if [ -d nba-rumors ]; then
  v=$(sed -n 's/^ *GRAPHIFY_VERSION: *"\([^"]*\)".*/\1/p' nba-rumors/.github/workflows/graphify-sync.yml)
  pip install -q "graphifyy==${v:-0.9.124}"
  graphify install --platform claude
  python -m venv /tmp/civenv
  /tmp/civenv/bin/pip install -q -r nba-rumors/requirements.txt "graphifyy==${v:-0.9.124}"
fi
if [ -d nba-rumors ]; then
  # Repositories come in with --add-dir, so nba-rumors/.claude/settings.json is not loaded:
  # the same three hooks go into this container's user settings, with the absolute script path
  # (an earlier session_hooks.py entry is replaced, never doubled).
  python3 - "$PWD/nba-rumors/scripts/session_hooks.py" <<'PY'
import json, sys
from pathlib import Path
s, p = sys.argv[1], Path.home() / ".claude" / "settings.json"
d = json.loads(p.read_text()) if p.is_file() else {}
h = d.setdefault("hooks", {})
for ev, arg, x in (("SessionStart", "start", {"timeout": 600}), ("Stop", "stop", {}), ("SessionEnd", "end", {})):
    keep = [g for g in h.get(ev, []) if "session_hooks.py" not in json.dumps(g)]
    h[ev] = keep + [{"hooks": [{"type": "command", "command": f'python "{s}" {arg}', **x}]}]
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(d, indent=2) + "\n")
PY
fi
