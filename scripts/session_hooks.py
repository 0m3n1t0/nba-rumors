"""Claude Code session hooks (.claude/settings.json), the same on Windows and in Claude Code on the web.

  start  SessionStart: graphify at the version graphify-sync.yml pins (installed in a cloud
         session when missing; only reported elsewhere), the graph from graphify-graph
         (graphify_sync.py pull), the state repo's knowledge files (project_knowledge.py pull)
         and both indexes (build), and the pre-commit hook (.githooks/pre-commit, which runs
         `project_knowledge.py check-staged`). In a cloud session also the state repo's own
         hooks: pre-push-tests.sh as git's pre-push hook, and georgian_only.py for `stop`.
  stop   Stop: in a cloud session, runs the state repo's georgian_only.py (pulled by `start`
         into the private folder; elsewhere it is set up in ~/.claude). In every session it also
         warns (systemMessage, D113) while a private change is not written back yet.
  Each hook runs once per session (D114 c: `--project` marks this repository's copy; the user-settings
  copy a cloud setup script adds steps aside where the project is this repository), logs one line
  to <tempdir>/nba-rumors-hooks.log, and `start` warns loudly when the state repo is missing (D114 b).
  prompt (by hand, D115 B) prints the self-repair lines that go first in a child or scheduled
         session's prompt; `start` gives the same steps to Claude in a cloud session without the state
         repo (D115 A).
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
import tempfile
import time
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
    print(start_report(done, notes, pulled))


STATE_MISSING = ("THE STATE REPO IS NOT LOADED: the owner's permanent rules (nba-rumors-state CLAUDE.md), "
                 "the pre-push test hook and the Georgian-only Stop hook are NOT active in this session. "
                 "Tell the owner at once, in Georgian.")
STATE_MISSING_KA = ("გაფრთხილება: პირადი რეპოზიტორია nba-rumors-state ამ სესიაში არ ჩაიტვირთა. არ მოქმედებს: "
                    "მუდმივი წესები (CLAUDE.md), pre-push ტესტების ჰუკი და ქართული ენის Stop ჰუკი. "
                    "Claude-ს ღრუბლოვან სესიაში ის თავად უნდა დაამატოს (add_repo) და ინიციალიზაცია თავიდან გაუშვას.")

OWNER = "0m3n1t0"
REPOS = ("nba-rumors", "nba-rumors-state")


def self_repair(missing, start_cmd):
    """D115 A/B (his request 2026-12-08): the steps Claude takes by itself, before any project work,
    when a repository is missing from a cloud session: attach it, clone it, register it, then run
    the session start again. The same text for a session whose start found the state repo missing
    (A) and as the first lines of every child or scheduled session's prompt (B: `prompt`)."""
    steps = [f"SELF-REPAIR FIRST, before any project work and without asking the owner: "
             f"for each missing repository ({', '.join(f'{OWNER}/{r}' for r in missing)}): "
             f"call mcp__claude-code-remote__add_repo (owner \"{OWNER}\", that repo, access \"push\"), "
             f"run the clone command its result gives into /home/user/<repo> (skip when that folder is "
             f"already a checkout of it), then call mcp__claude-code-remote__register_repo_root with that "
             f"directory. Then run: {start_cmd}",
             "Done when that start prints \"Session start:\" with \"pulled 0m3n1t0/nba-rumors-state\". "
             "If add_repo is refused or asks for a confirmation, stop and tell the owner in Georgian the "
             "exact reason the tool gave and what he must allow; never guess it."]
    return "\n".join(steps)


def prompt():
    """B: the lines to put first in a child session's or a scheduled task's prompt."""
    print("Cloud session bootstrap (NBA Rumors). If /home/user/nba-rumors or /home/user/nba-rumors-state "
          "is not a checkout here, " + self_repair(REPOS, "python /home/user/nba-rumors/scripts/session_hooks.py "
                                                         "start --project") +
          "\nIf both are present but the SessionStart line did not say \"pulled 0m3n1t0/nba-rumors-state\", "
          "run that start command once.")


def start_report(done, notes, pulled):
    """The SessionStart output. D114 b (his answer 2026-12-08, "1"): when the state repo's knowledge
    could not be pulled (e.g. a session with only this repository attached) the session is NOT
    blocked, but warned loudly: the owner sees a Georgian systemMessage, and Claude's context gets
    the same lines plus a STATE REPO line. Otherwise the plain line, as before."""
    text = "Session start: " + "; ".join(done) + "." + "".join(f"\nWARNING: {n}" for n in notes)
    if pulled:
        return text
    return json.dumps({"systemMessage": STATE_MISSING_KA,
                       "hookSpecificOutput": {"hookEventName": "SessionStart",
                                              "additionalContext": text + "\nWARNING: " + STATE_MISSING
                                              + ("\n" + self_repair(("nba-rumors-state",),
                                                                    f"python {ROOT / 'scripts' / 'session_hooks.py'} "
                                                                    "start --project") if cloud() else "")}},
                      ensure_ascii=False)


def unpushed_warning(priv):
    """D113 (his answer 2026-12-08): the private files changed in the working copy and not written
    back to the state repo yet, and the conflict copies still to merge, said at the end of every
    reply while they last; None when there are none. Only the file names, never their text."""
    try:
        changed, conflicts = pk.unpushed(priv) if priv.is_dir() else ([], [])
    except (OSError, ValueError):
        return None
    if not (changed or conflicts):
        return None
    parts = []
    if changed:
        parts.append("შეცვლილია და GitHub-ზე ჯერ არ არის: " + ", ".join(changed)
                     + " (python scripts/project_knowledge.py push -m \"...\")")
    if conflicts:
        parts.append("შესარწყმელია: " + ", ".join(conflicts))
    return f"გაფრთხილება - პირადი ასლი {priv}: " + "; ".join(parts)


def stop():
    """Stop: in a cloud session the state repo's georgian_only.py (pulled by `start`); in every
    session the D113 warning on private changes not written back, as a systemMessage beside the
    Georgian hook's own answer (its block, when it blocks, is kept as it is)."""
    priv = private_dir()
    hook = priv / "hooks" / "georgian_only.py"
    out, err, code = b"", b"", 0
    if cloud() and hook.is_file():
        p = subprocess.run([sys.executable, str(hook)], input=sys.stdin.buffer.read(), capture_output=True)
        out, err, code = p.stdout, p.stderr, p.returncode
    warning = unpushed_warning(priv)
    if warning and code == 0:
        try:
            answer = json.loads(out) if out.strip() else {}
        except ValueError:
            answer = None                   # not JSON: the Georgian hook's output is passed on unchanged
        if isinstance(answer, dict):
            answer["systemMessage"] = warning
            out = json.dumps(answer, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(out)
    sys.stderr.buffer.write(err)
    sys.exit(code)


def end():
    kept = pk.clean(private_dir())
    if kept:
        print(f"{private_dir()} kept: not pushed yet: {', '.join(kept)} "
              f"(python scripts/project_knowledge.py push -m \"...\")", file=sys.stderr)


LOG = Path(tempfile.gettempdir()) / "nba-rumors-hooks.log"


def project_copy_runs():
    """D114 c (his request 2026-12-08): this repository's .claude/settings.json runs these hooks with
    `--project`; a cloud environment's setup script adds the same hooks without it to the user
    settings, because there both repositories come in with --add-dir and the project settings are
    not loaded. In a session whose project IS this repository both copies load and would both run
    (the SessionStart line came twice): then the user-settings copy (no `--project`) steps aside.
    Decided by the session's project directory, nothing else."""
    if "--project" in sys.argv[2:]:
        return False
    proj = os.environ.get("CLAUDE_PROJECT_DIR")
    try:
        return bool(proj) and Path(proj).resolve() == ROOT.resolve()
    except OSError:
        return False


def log(event, what):
    """One line per hook call (D114: proof that each hook really ran, SessionEnd included)."""
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S%z')} {event} {what} "
                    f"copy={'project' if '--project' in sys.argv[2:] else 'user'} "
                    f"project_dir={os.environ.get('CLAUDE_PROJECT_DIR', '')}\n")
    except OSError:
        pass


if __name__ == "__main__":
    event = sys.argv[1]
    if event == "prompt":                   # D115 B: printed by hand, not a hook
        prompt()
        sys.exit(0)
    if project_copy_runs():
        log(event, "skipped: the project copy runs")
        sys.exit(0)
    log(event, "ran")
    {"start": start, "stop": stop, "end": end}[event]()
