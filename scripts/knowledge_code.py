#!/usr/bin/env python3
"""knowledge_code - the code graph of THIS public repository on its own branch (D118 stage 4b,
his yes 2026-12-14). The graph itself is made by Graphify 0.9.129 in GitHub Actions only
("graphify update . --force --no-cluster", tree-sitter, no model); this script never runs
Graphify. It has two commands, one per job of .github/workflows/knowledge-code.yml:

  check    (build job, read-only token): normalizes the graph Graphify wrote (the build commit
           and any absolute checkout path taken out, nodes and links sorted), checks it (two
           builds of the same commit give the same graph; every tracked src/*.py is in it; every
           file it names is a file tracked here; no absolute path left) and writes the
           normalized graph.json for the publish job.
  publish  (publish job, write token, no Graphify): compares this run's commit with the one of the
           published graph, by git ancestry, before every push (D133 phase 3):
             older     -> SUPERSEDED: no commit, the run is green and says so;
             newer     -> one commit, also when the graph is the same: the manifest then names the
                          newer commit ("confirmed"), so that kq finds the graph of public main's
                          own source tree and a late older run finds itself older;
             the same  -> no commit (one only when the published graph is damaged);
             unrelated -> refused on knowledge-code; the test channel takes it (its branches are
                          not on one line);
             not readable (a shallow checkout, a failed fetch) -> refused, never guessed.
           A graph that lost more than 30% of the published graph's nodes is refused (his answer 5,
           2026-12-09). A commit's tree holds only graph.json and manifest.json, its parent is the
           branch's last commit, pushed without force (3 tries when the branch moved).
Only two target branches exist: knowledge-code (from main) and knowledge-code-test (from the
knowledge-test/* branches); main or any other branch, and any repository but nba-rumors, are
refused before any git command. Any failure: "::error::" in the log, nothing published, the old
graph kept. Standard library and git only; no model, no network but git's own fetch and push.

Usage: python3 scripts/knowledge_code.py check --graph A.json --again B.json --out DIR [--repo .]
       python3 scripts/knowledge_code.py publish --graph DIR/graph.json --branch knowledge-code [--repo .]
"""
import argparse
import json
import os
import re
import subprocess
import sys

TARGETS = ("knowledge-code", "knowledge-code-test")
REPO_NAME = "nba-rumors"
GRAPHIFY = "0.9.129"
FILES = ("graph.json", "manifest.json")
MAX_NODE_LOSS = 0.30          # his answer 5 (2026-12-09), verified on history before use
VOLATILE = ("built_at_commit",)
TRIES = 3
SHA = re.compile(r"^[0-9a-f]{40}$")
BOT = ("github-actions[bot]", "41898283+github-actions[bot]@users.noreply.github.com")


class Refused(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def git(repo, *args, check=True, input_text=None):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, input=input_text)
    if check and p.returncode != 0:
        raise Refused(f"git {' '.join(args)}: {p.stderr.strip() or p.stdout.strip()}")
    return p


# ------------------------------------------------------------------------------- the graph

def _relative(value, roots):
    if isinstance(value, str):
        for r in roots:
            if value.startswith(r):
                return value[len(r):]
        return value
    if isinstance(value, list):
        return [_relative(v, roots) for v in value]
    if isinstance(value, dict):
        return {k: _relative(v, roots) for k, v in value.items()}
    return value


def normalize(raw: str, repo: str) -> dict:
    """The graph without what changes from run to run: the build commit, the checkout's absolute
    path; nodes and links sorted, so the same code always gives the same bytes."""
    g = json.loads(raw)
    if not isinstance(g, dict) or not isinstance(g.get("nodes"), list):
        raise Refused("graph.json has no node list")
    for k in VOLATILE:
        g.pop(k, None)
    root = os.path.abspath(repo).rstrip("/") + "/"
    g = _relative(g, (root, os.path.realpath(repo).rstrip("/") + "/"))
    for k, v in list(g.items()):
        if isinstance(v, list) and all(isinstance(x, dict) for x in v):
            g[k] = sorted(v, key=lambda x: json.dumps(x, sort_keys=True))
    return g


def node_files(g: dict) -> set:
    return {n["source_file"] for n in g["nodes"] if isinstance(n.get("source_file"), str) and n["source_file"]}


def tracked(repo: str) -> set:
    return set(git(repo, "ls-files").stdout.split("\n")) - {""}


def check_graph(g: dict, repo: str):
    """Structural checks that do not depend on what the code says today."""
    if not g["nodes"]:
        raise Refused("the graph has no nodes")
    files = tracked(repo)
    named = node_files(g)
    outside = sorted(f for f in named if f not in files)
    if outside:
        raise Refused(f"the graph names files that are not tracked here: {', '.join(outside[:5])}")
    missing = sorted(f for f in files if f.startswith("src/") and f.endswith(".py") and f not in named)
    if missing:
        raise Refused(f"tracked code missing from the graph: {', '.join(missing[:5])}")
    text = json.dumps(g)
    if '"/home/' in text or '"/tmp/' in text or '"/root/' in text or "/runner/" in text:
        raise Refused("an absolute path is left in the graph")


def dump(g: dict) -> str:
    return json.dumps(g, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def cmd_check(repo, graph, again, out):
    a = normalize(read(graph), repo)
    b = normalize(read(again), repo)
    if dump(a) != dump(b):
        raise Refused("two builds of the same commit give different graphs")
    check_graph(a, repo)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "graph.json"), "w", encoding="utf-8") as f:
        f.write(dump(a))
    links = next((v for k, v in a.items() if k in ("links", "edges") and isinstance(v, list)), [])
    print(f"knowledge-code: graph checked ({len(a['nodes'])} nodes, {len(links)} links, "
          f"{len(node_files(a))} files; two builds identical)")
    return a


# ------------------------------------------------------------------------------- publishing

def check_target(repo, remote, branch):
    if branch not in TARGETS:
        raise Refused(f"target branch {branch!r} refused: only {', '.join(TARGETS)} (never main)")
    url = git(repo, "remote", "get-url", remote).stdout.strip()
    name = url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if name != REPO_NAME:
        raise Refused(f"remote {remote} is {url!r}: the code graph goes only to {REPO_NAME}")


def payload(g, repo):
    links = next((v for k, v in g.items() if k in ("links", "edges") and isinstance(v, list)), [])
    commit = git(repo, "rev-parse", "HEAD").stdout.strip()
    manifest = {"schema": 1, "graphify": GRAPHIFY, "options": "update . --force --no-cluster",
                "source_commit": commit, "nodes": len(g["nodes"]), "links": len(links),
                "files": len(node_files(g))}
    return {"graph.json": dump(g), "manifest.json": json.dumps(manifest, sort_keys=True, indent=1) + "\n"}


def remote_head(repo, remote, branch):
    p = git(repo, "fetch", "--no-tags", remote, f"+refs/heads/{branch}:refs/knowledge/{branch}", check=False)
    if p.returncode != 0:
        if "couldn't find remote ref" in (p.stderr + p.stdout):
            return None
        raise Refused(f"fetch of {branch} failed: {p.stderr.strip()}")
    return git(repo, "rev-parse", f"refs/knowledge/{branch}").stdout.strip()


def published(repo, head):
    out = {}
    for f in FILES:
        p = git(repo, "show", f"{head}:{f}", check=False)
        if p.returncode != 0:
            return None
        out[f] = p.stdout
    return out


def last_graph(repo, head):
    """(the files of head, or None when they are damaged; the source commit and the node count of the
    branch's last whole graph). A damaged one is only ever made by hand: the history still says which
    commit was published last, so an older run cannot use the damage."""
    for c in git(repo, "rev-list", "--first-parent", head).stdout.split():
        old = published(repo, c)
        try:
            source = json.loads(old["manifest.json"])["source_commit"] if old else None
            nodes = len(json.loads(old["graph.json"])["nodes"]) if old else 0
        except (ValueError, KeyError, TypeError):
            continue
        if nodes and SHA.match(str(source or "")):
            return (old if c == head else None), source, nodes
    return None, None, 0


def order(repo, remote, theirs, ours):
    """Where this run's commit stands to the published graph's one, by git ancestry: "same", "newer",
    "older" or "unrelated". What cannot be compared is Refused, never guessed."""
    if theirs == ours:
        return "same"
    if git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() != "false":
        raise Refused("this checkout is shallow: which graph is newer cannot be decided (fetch-depth: 0 is needed)")
    if git(repo, "cat-file", "-e", f"{theirs}^{{commit}}", check=False).returncode != 0:
        git(repo, "fetch", "--no-tags", remote, theirs)          # pushed after this run's checkout
    for a, b, word in ((theirs, ours, "newer"), (ours, theirs, "older")):
        p = git(repo, "merge-base", "--is-ancestor", a, b, check=False)
        if p.returncode == 0:
            return word
        if p.returncode != 1:
            raise Refused(f"the ancestry of {theirs[:12]} and {ours[:12]} cannot be read: {p.stderr.strip()}")
    return "unrelated"


def make_commit(repo, files, parent, nodes):
    entries = []
    for f in sorted(files):
        blob = git(repo, "hash-object", "-w", "--stdin", input_text=files[f]).stdout.strip()
        entries.append(f"100644 blob {blob}\t{f}")
    tree = git(repo, "mktree", input_text="\n".join(entries) + "\n").stdout.strip()
    commit = json.loads(files["manifest.json"])["source_commit"]
    args = ["-c", f"user.name={BOT[0]}", "-c", f"user.email={BOT[1]}", "commit-tree", tree,
            "-m", f"code graph of {commit[:12]}: {nodes} nodes (Graphify {GRAPHIFY}, --no-cluster)"]
    if parent:
        args += ["-p", parent]
    return git(repo, *args).stdout.strip()


def publish(repo, remote, branch, graph_path, log=print):
    check_target(repo, remote, branch)
    g = json.loads(read(graph_path))
    check_graph(g, repo)
    files = payload(g, repo)
    ours = json.loads(files["manifest.json"])["source_commit"]
    for attempt in range(1, TRIES + 1):
        head = remote_head(repo, remote, branch)
        old, theirs, before = last_graph(repo, head) if head else (None, None, 0)
        word = "updated" if old else "repaired" if head else "created"
        if theirs:
            where = order(repo, remote, theirs, ours)
            if where == "older":
                log(f"::notice::knowledge-code: SUPERSEDED - the graph on {branch} ({head[:12]}) is of {theirs[:12]}, "
                    f"newer than this run's {ours[:12]}; no commit")
                return "superseded", head
            if where == "unrelated" and branch == TARGETS[0]:
                raise Refused(f"the graph on {branch} is of {theirs[:12]}, not on one line with this run's {ours[:12]}")
            if old and old["graph.json"] == files["graph.json"]:
                if where != "newer":
                    log(f"knowledge-code: the graph on {branch} is already this one ({head[:12]}); no commit")
                    return "unchanged", head
                word = "confirmed"       # the same graph, now of the newer commit
            if len(g["nodes"]) < before * (1 - MAX_NODE_LOSS):
                raise Refused(f"the new graph has {len(g['nodes'])} nodes, the published one {before}: "
                              f"more than {int(MAX_NODE_LOSS * 100)}% lost")
        commit = make_commit(repo, files, head, len(g["nodes"]))
        p = git(repo, "push", "--porcelain", remote, f"{commit}:refs/heads/{branch}", check=False)
        if p.returncode == 0:
            log(f"knowledge-code: {branch} {word} -> {commit[:12]} ({len(g['nodes'])} nodes, code at {ours[:12]})")
            return word, commit
        log(f"knowledge-code: push refused (attempt {attempt} of {TRIES}): {p.stderr.strip() or p.stdout.strip()}")
    raise Refused(f"the push to {branch} was refused {TRIES} times (the branch kept moving)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--graph", required=True)
    c.add_argument("--again", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--repo", default=".")
    p = sub.add_parser("publish")
    p.add_argument("--graph", required=True)
    p.add_argument("--branch", required=True)
    p.add_argument("--repo", default=".")
    p.add_argument("--remote", default="origin")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            cmd_check(a.repo, a.graph, a.again, a.out)
        else:
            publish(a.repo, a.remote, a.branch, a.graph)
    except (Refused, OSError, ValueError, KeyError, TypeError) as e:
        where = f"; the old graph on {a.branch} is kept" if a.cmd == "publish" else ""
        print(f"::error::knowledge-code: {e}. Nothing was published{where}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
