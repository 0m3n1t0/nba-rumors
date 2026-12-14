"""ONE-OFF measurement for D118 stage 4b (branch measure/4b-history only, never merged): the code
graph of every commit of origin/main that changed code (**.py or .github/workflows/**), oldest
first, built exactly as knowledge-code.yml builds it, normalized by knowledge_code.normalize; the
node count of each and the change from the previous one."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import knowledge_code as kc  # noqa: E402

repo = os.path.dirname(HERE)
commits = subprocess.run(["git", "-C", repo, "log", "--reverse", "--format=%H %cs", "origin/main", "--",
                          "*.py", ".github/workflows/*"], capture_output=True, text=True, check=True).stdout.split("\n")
commits = [c.split() for c in commits if c.strip()]
print(f"HISTORY: {len(commits)} code commits of main")
rows, prev = [], None
for i, (sha, day) in enumerate(commits, 1):
    wt = tempfile.mkdtemp()
    subprocess.run(["git", "-C", repo, "worktree", "add", "-q", "--detach", wt, sha], check=True, capture_output=True)
    p = subprocess.run(["graphify", "update", ".", "--force", "--no-cluster"], cwd=wt, capture_output=True, text=True)
    path = os.path.join(wt, "graphify-out", "graph.json")
    if p.returncode != 0 or not os.path.isfile(path):
        print(f"ROW {i} {sha[:7]} {day} BUILD-FAILED rc={p.returncode} {(p.stderr or p.stdout).strip()[-200:]!r}")
    else:
        with open(path, encoding="utf-8") as f:
            g = kc.normalize(f.read(), wt)
        n = len(g["nodes"])
        links = next((v for k, v in g.items() if k in ("links", "edges") and isinstance(v, list)), [])
        ch = "" if prev is None else f"{(n - prev) / prev * 100:+.1f}%"
        print(f"ROW {i} {sha[:7]} {day} nodes={n} links={len(links)} files={len(kc.node_files(g))} change={ch}")
        rows.append((sha[:7], day, n, prev))
        prev = n
    subprocess.run(["git", "-C", repo, "worktree", "remove", "--force", wt], capture_output=True)
drops = [((p - n) / p * 100, s, d, p, n) for s, d, n, p in rows if p]
drops.sort(reverse=True)
print("SUMMARY built", len(rows), "of", len(commits))
print("SUMMARY largest drops:", [f"{s} {d} {p}->{n} {x:.1f}%" for x, s, d, p, n in drops[:8]])
print("SUMMARY transitions refused at 30%:", sum(1 for x, *_ in drops if x > 30))
for lim in (10, 20, 30, 40, 50):
    print(f"SUMMARY drops over {lim}%:", sum(1 for x, *_ in drops if x > lim))
