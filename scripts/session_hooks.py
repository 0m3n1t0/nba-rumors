"""Claude Code session hooks (.claude/settings.json), the same on Windows and in Claude Code on the web.

  start  SessionStart: graphify at the version graphify-sync.yml pins (installed in a cloud
         session when missing; only reported elsewhere), the graph from graphify-graph
         (graphify_sync.py pull), the state repo's knowledge files (project_knowledge.py pull)
         and both indexes (build), and the pre-commit hook (.githooks/pre-commit, which runs
         `project_knowledge.py check-staged`). In a cloud session also the state repo's own
         hooks: pre-push-tests.sh as git's pre-push hook, and georgian_only.py for `stop`.
  stop   Stop: in a cloud session, runs the state repo's georgian_only.py (pulled by `start`
         into the private folder); elsewhere nothing (there it is set up in ~/.claude).
  end    SessionEnd: deletes the private working copy (project_knowledge.py clean), unless a
         change in it is not written back yet.

A step that fails is reported and the others still run: a session always starts. The private
files stay in the temporary private folder; GitHub is their one persistent source.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import project_knowledge as pk  # noqa: E402

WORKFLOW = ROOT / ".github" / "workflows" / "graphify-sync.yml"
STATE_HOOKS = {"georgian_only.py": ".claude/hooks/georgian_only.py", "pre-push-tests.sh": ".claude/hooks/pre-push-tests.sh"}


def cloud():
    return os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def private_dir():
    return Path(os.environ.get("NBA_RUMORS_PRIVATE_DIR") or pk.DEFAULT_PRIVATE)


def pinned_graphify():
    m = re.search(r'^\s+GRAPHIFY_VERSION:\s*"?([^"#\s]+)', WORKFLOW.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def installed_graphify():
    from importlib import metadata
    try:
        return metadata.version("graphifyy")
    except metadata.PackageNotFoundError:
        return None


def run(*args, first=False):
    """A python step in the repository root: (ok, its last output line; its first with `first`
    when it worked)."""
    p = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    lines = [l for l in (p.stdout + p.stderr).splitlines() if l.strip()]
    ok = p.returncode == 0
    return ok, (lines[0 if first and ok else -1] if lines else "")


def git_hooks_dir():
    out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--git-path", "hooks"], capture_output=True, text=True)
    path = Path(out.stdout.strip())
    return path if path.is_absolute() else ROOT / path


def install_hook(src, name, replace):
    """Copies a hook into git's hooks folder; an existing different hook is left unless `replace`."""
    dst = git_hooks_dir() / name
    if dst.is_file() and dst.read_bytes() != Path(src).read_bytes() and not replace:
        return f"{name}: another hook is already installed, left as it is"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    dst.chmod(0o755)
    return None


def graphify_step():
    want, have = pinned_graphify(), installed_graphify()
    if want and have != want:
        if not cloud():
            return f"graphify {have or 'is not installed'}; the graph tooling pins {want}: pip install \"graphifyy=={want}\""
        p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", f"graphifyy=={want}"], capture_output=True, text=True)
        if p.returncode:
            return f"could not install graphify {want}: {(p.stderr or p.stdout).strip().splitlines()[-1:]}"
    return None


def start():
    notes, done = [], []
    note = graphify_step()
    if note:
        notes.append(note)
    ok, line = run("scripts/graphify_sync.py", "pull", first=True)
    (done if ok else notes).append(line if ok else f"graph not restored: {line}")
    if (ROOT / "graphify-out" / "needs_update").exists():
        notes.append("graphify-out/needs_update: see STALE_DOCS.txt before relying on those docs")
    priv = private_dir()
    ok, line = run("scripts/project_knowledge.py", "pull", "--private", str(priv))
    pulled = ok
    (done if ok else notes).append(line if ok else f"private knowledge not pulled (public tier only): {line}")
    ok, line = run("scripts/project_knowledge.py", "build", "--private", str(priv))
    (done if ok else notes).append("knowledge indexes built" if ok else f"knowledge build failed: {line}")
    note = install_hook(ROOT / ".githooks" / "pre-commit", "pre-commit", replace=cloud())
    if note:
        notes.append(note)
    if cloud() and pulled:
        hooks = priv / "hooks"
        hooks.mkdir(exist_ok=True)
        try:
            for name, path in STATE_HOOKS.items():
                (hooks / name).write_bytes(pk.gh(f"contents/{path}", raw=True))
            install_hook(hooks / "pre-push-tests.sh", "pre-push", replace=True)
            done.append("state repo hooks installed (pre-push tests, Georgian-only Stop hook)")
        except (pk.GhError, OSError) as e:
            notes.append(f"state repo hooks not installed: {e}")
    print("Session start: " + "; ".join(done) + "." + "".join(f"\nWARNING: {n}" for n in notes))


def stop():
    hook = private_dir() / "hooks" / "georgian_only.py"
    if not cloud() or not hook.is_file():
        return
    p = subprocess.run([sys.executable, str(hook)], input=sys.stdin.buffer.read(), capture_output=True)
    sys.stdout.buffer.write(p.stdout)
    sys.stderr.buffer.write(p.stderr)
    sys.exit(p.returncode)


def end():
    kept = pk.clean(private_dir())
    if kept:
        print(f"{private_dir()} kept: not pushed yet: {', '.join(kept)} "
              f"(python scripts/project_knowledge.py push -m \"...\")", file=sys.stderr)


if __name__ == "__main__":
    {"start": start, "stop": stop, "end": end}[sys.argv[1]]()
