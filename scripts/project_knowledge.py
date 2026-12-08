"""The project's knowledge, indexed so a new task starts from what was decided, not from old
chats or a fresh read of the whole repository.

Each record is a pointer: where it is written (repo, file, lines, sha256 of that text), its
first line as a title, its date and status, and its links (decision numbers, commits, tests,
failure classes, code files). The text itself is not copied: `query` reads the lines from the
source when it needs them.

  decision        DECISIONS.md sections A (B-numbers done) and C (D-numbers), in order
  history         DECISIONS.md section B (runs analysed and what was fixed)
  rule            PROJECT.md sections 1 and 3, the state repo's CLAUDE.md (standing rules)
  decision_log    PROJECT.md section 4 (accepted / rejected, with reasons)
  architecture    PROJECT.md section 5
  lesson          PROJECT.md section 6 (do not reintroduce)
  failure_class   FAILURE_CLASSES.md
  deferred        DEFERRED.md, BACKLOG.md (open work)
  state           HANDOFF.md: the current state only, temporary, never a standing rule
  commit          git log of the code repo (subject, date, files)
  regression      tests/test_regressions.py (the numbered list and the test classes)
  pin             requirements*.txt, workflow pins, model ids in the code, graphify's version
  guide           docs/OPERATIONS.md sections

Two tiers, built apart and never mixed:
  public   only the public code repo: graphify-out/knowledge-public.json, safe to publish
  private  the private state repo (0m3n1t0/nba-rumors-state): knowledge-private.json in the
           private folder that holds its files, never under graphify-out/, never published.
           `check_public` refuses a public artifact that carries a private record or text.
Old chats are not a source: DECISIONS.md section E (the digest of the first chats) and section
D (a copy of git log) are left out.

The private folder is ~/.nba-rumors-private/ (NBA_RUMORS_PRIVATE_DIR, or --private), and is
refused anywhere inside the repository's working tree. A word found as it is counts fully; one
found only by its first five letters (an inflected form: "searched"/"search",
"სურათების"/"სურათები") counts half.

  build  [--private DIR]                     index again what changed (file hash; new commits)
  query  "task" [--files F ...] [--private DIR] [--limit N] [--json]
  check  [--private DIR]                     no public artifact carries private knowledge
  check-staged [--private DIR]               the staged change carries no private knowledge
                                             (the pre-commit hook)
  pull   [--private DIR]                     fetch the state repo's files read-only (gh)
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

SCHEMA = 1
DEFAULT_PRIVATE = Path(os.environ.get("NBA_RUMORS_PRIVATE_DIR") or Path.home() / ".nba-rumors-private")
STEM = 5        # letters a word is compared by
CODE_REPO, STATE_REPO = "nba-rumors", "nba-rumors-state"
STATE_SLUG = "0m3n1t0/nba-rumors-state"
PRIVATE_FILES = ["PROJECT.md", "DECISIONS.md", "DEFERRED.md", "FAILURE_CLASSES.md", "BACKLOG.md",
                 "CLAUDE.md", "HANDOFF.md"]
PUBLIC_OUT, PRIVATE_OUT = "knowledge-public.json", "knowledge-private.json"
WORKFLOW_PINS = re.compile(r"^\s+(CLAUDE_CODE_VERSION|GRAPHIFY_VERSION|CLAUDE_MODEL\w*|GRAPHIFY_CLAUDE_CLI_MODEL|"
                           r"python-version):\s*\"?([^\"#\s]+)")
MODEL_ID = re.compile(r"\bclaude-(?:sonnet|haiku|opus|fable|mythos)-[0-9][\w.-]*")
DNUM = re.compile(r"\b([DB]\d{1,3})(?:\s?([a-z]))?(?![\w-])")
HASH = re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b")
TEST = re.compile(r"\b(?:tests?|regressions?)\s+(\d{1,3})\b", re.I)
CLASS = re.compile(r"\b(P[1-3]|F[12]|S1|E1|Q1|R1)\b")
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
STOP = set("the and for with that this from into are not was but you your its has have had will can any all one "
           "per out who what when how why than then them they their his her him she does did done also only "
           "each every more most some such very just about after before over under same other new old line "
           "lines file files".split())


# ---- text -----------------------------------------------------------------------------------

def norm(text):
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def words(text):
    return re.findall(r"\w{3,}", unicodedata.normalize("NFC", text or "").lower())


def stems(text):
    """The words that count for retrieval, each cut to its first STEM letters (a plain,
    language-neutral way to let inflected forms meet; stop words are left out first)."""
    return [w[:STEM] for w in words(text) if w not in STOP]


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_lines(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")


def decision_ids(text):
    return sorted({a + (b or "") for a, b in DNUM.findall(text)})


def first_id(text, fallback):
    """The first decision number as written (an entry's own number comes first)."""
    m = DNUM.search(text)
    return m.group(1) + (m.group(2) or "") if m else fallback


def record(tier, kind, key, repo, file, lines, a, b, **extra):
    """A pointer to lines a..b (1-based) of a source file."""
    text = "\n".join(lines[a - 1:b])
    title = next((l.strip(" -#*|") for l in lines[a - 1:b] if l.strip(" -#*|")), "")
    return {"id": f"{tier}:{kind}:{key}", "tier": tier, "kind": kind, "key": key, "title": title[:180],
            "date": (DATE.findall(text) or [None])[0],
            "refs": {"decisions": decision_ids(text), "tests": sorted({int(t) for t in TEST.findall(text)}),
                     "classes": sorted(set(CLASS.findall(text))), "commits": sorted(set(HASH.findall(text)))},
            "source": {"repo": repo, "file": file, "lines": [a, b], "sha256": digest(text)}, **extra}


def entries(lines, start, end, head):
    """(first, last) line numbers of the entries in lines start..end-1 (0-based) that begin with
    `head` at the start of a line; an entry goes on over indented lines up to the next head."""
    out, i = [], start
    while i < end:
        if head.match(lines[i]):
            j = i + 1
            while j < end and lines[j].strip() and lines[j][:1].isspace() and not head.match(lines[j]):
                j += 1
            out.append((i + 1, j))
            i = j
        else:
            i += 1
    return out


def paragraphs(lines, start, end, split=None):
    """(first, last) line numbers of the paragraphs in start..end-1: separated by blank lines,
    and also before every line `split` matches."""
    out, i = [], start
    while i < end:
        if lines[i].strip() and not lines[i].startswith("#"):
            j = i + 1
            while j < end and lines[j].strip() and not (split and split.match(lines[j])):
                j += 1
            out.append((i + 1, j))
            i = j
        else:
            i += 1
    return out


def sections(lines, head):
    """[(match, first line index, end index)] of the sections whose heading matches `head`."""
    found = [(i, m) for i, l in enumerate(lines) if (m := head.match(l))]
    return [(m, i, found[k + 1][0] if k + 1 < len(found) else len(lines)) for k, (i, m) in enumerate(found)]


def keyed(records):
    """Gives repeated keys a #2, #3 ... so every record id is unique."""
    seen, out = {}, []
    for r in records:
        n = seen[r["id"]] = seen.get(r["id"], 0) + 1
        if n > 1:
            r = {**r, "id": f"{r['id']}#{n}", "key": f"{r['key']}#{n}"}
        out.append(r)
    return out


# ---- the private tier: the state repo's files ----------------------------------------------

def parse_private(name, lines):
    rec = lambda kind, key, a, b, **x: record("private", kind, key, STATE_REPO, name, lines, a, b, **x)
    out = []
    if name == "DECISIONS.md":
        for m, s, e in sections(lines, re.compile(r"^## ([A-Z])\. ")):
            part = m.group(1)
            if part == "A":
                out += [rec("decision", f"A:{first_id(lines[a - 1], f'L{a}')}", a, b, status="done")
                        for a, b in entries(lines, s, e, re.compile(r"^B\d+[a-z]?\. "))]
            elif part == "B":
                out += [rec("history", f"B:L{a}", a, b)
                        for a, b in paragraphs(lines, s + 1, e, re.compile(r"^(?:Run \d|Analysed |Runs? \d|- )"))]
            elif part == "C":
                for a, b in entries(lines, s, e, re.compile(r"^- ")):
                    first = lines[a - 1]
                    key = first_id(first, f"L{a}")
                    out.append(rec("decision", f"C:{key}", a, b,
                                   status="done" if " DONE" in first else "rejected" if "REJECT" in first else "recorded"))
            # D (a copy of git log) and E (the digest of old chats) are not sources
    elif name == "PROJECT.md":
        kinds = {"1": "rule", "3": "rule", "4": "decision_log", "5": "architecture", "6": "lesson"}
        for m, s, e in sections(lines, re.compile(r"^## (\d+)\. ")):
            kind = kinds.get(m.group(1))
            if not kind:
                continue
            for a, b in entries(lines, s, e, re.compile(r"^- ")):
                labels = [lines[i].strip()[:-1].lower() for i in range(s, a - 1) if lines[i].strip() in ("Accepted:", "Rejected:")]
                extra = {"status": labels[-1]} if kind == "decision_log" and labels else {}
                out.append(rec(kind, f"S{m.group(1)}:L{a}", a, b, section=m.group(0).strip("# ").strip(), **extra))
    elif name == "FAILURE_CLASSES.md":
        out += [rec("failure_class", CLASS.match(lines[a - 1][2:]).group(1), a, b)
                for a, b in entries(lines, 0, len(lines), re.compile(r"^\| (P[1-3]|F[12]|S1|E1|Q1|R1) "))]
    elif name in ("DEFERRED.md", "BACKLOG.md"):
        out += [rec("deferred", f"{name[:-3]}:{first_id(lines[a - 1], f'L{a}')}", a, b, status="open")
                for a, b in entries(lines, 0, len(lines), re.compile(r"^(?:[BD]\d+[a-z]?[.\s(:]|- )"))
                if not lines[a - 1].startswith("- ") or DNUM.match(lines[a - 1][2:])]
    elif name == "CLAUDE.md":
        out += [rec("rule", f"CLAUDE:L{s + 1}", s + 1, e, standing=True)
                for _, s, e in sections(lines, re.compile(r"^# "))]
    elif name == "HANDOFF.md":
        out += [rec("state", f"HANDOFF:L{s + 1}", s + 1, e, temporary=True)
                for _, s, e in sections(lines, re.compile(r"^#{2,3} "))]
    return keyed(out)


# ---- the public tier: the code repo -------------------------------------------------------------

def parse_public_file(root, name, lines):
    rec = lambda kind, key, a, b, **x: record("public", kind, key, CODE_REPO, name, lines, a, b, **x)
    out = []
    if name == "tests/test_regressions.py":
        doc_end = next((i for i, l in enumerate(lines) if i and l.strip().endswith('"""')), 0)
        out += [rec("regression", f"list:{lines[a - 1].split('.')[0].strip()}", a, b)
                for a, b in entries(lines, 0, doc_end + 1, re.compile(r"^\s{1,3}\d{1,3}\. "))]
        for i, l in enumerate(lines):
            m = re.match(r'^class (\w+)\(', l)
            d = re.match(r'^\s+"""(\d{1,3})\. ', lines[i + 1]) if m and i + 1 < len(lines) else None
            if d:
                end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("class ")), len(lines))
                out.append(rec("regression", f"test:{d.group(1)}", i + 1, i + 2, test_class=m.group(1), code_lines=[i + 1, end]))
    elif name.startswith("requirements"):
        out += [rec("pin", f"{name}:{re.split(r'[=<>!~ ]', l.strip())[0]}", i + 1, i + 1)
                for i, l in enumerate(lines) if l.strip() and not l.lstrip().startswith("#")]
    elif name.startswith(".github/workflows/"):
        out += [rec("pin", f"{name}:{m.group(1)}", i + 1, i + 1, value=m.group(2))
                for i, l in enumerate(lines) if (m := WORKFLOW_PINS.match(l))]
    elif name.startswith("src/"):
        out += [rec("pin", f"{name}:{mid}:L{i + 1}", i + 1, i + 1, value=mid)
                for i, l in enumerate(lines) for mid in sorted(set(MODEL_ID.findall(l)))]
    elif name == "docs/OPERATIONS.md":
        out += [rec("guide", f"OPS:L{s + 1}", s + 1, e) for _, s, e in sections(lines, re.compile(r"^## "))]
    return keyed(out)


def public_files(root):
    found = ["tests/test_regressions.py", "docs/OPERATIONS.md"]
    found += sorted(p.name for p in root.glob("requirements*.txt"))
    found += sorted(f".github/workflows/{p.name}" for p in (root / ".github" / "workflows").glob("*.yml"))
    found += sorted(f"src/{p.name}" for p in (root / "src").glob("*.py"))
    return [f for f in found if (root / f).is_file()]


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def parse_commits(root, since=None):
    """The code repo's commits (newest first), only those after `since` when it is an ancestor."""
    rng = ["HEAD"]
    if since:
        try:
            git(root, "merge-base", "--is-ancestor", since, "HEAD")
            rng = [f"{since}..HEAD"]
        except subprocess.CalledProcessError:
            pass
    out = []
    for block in git(root, "log", *rng, "--date=short", "--name-only", "--format=\x1e%H\x1f%ad\x1f%s").split("\x1e")[1:]:
        head, *names = block.strip("\n").split("\n")
        full, date, subject = head.split("\x1f")
        out.append({"id": f"public:commit:{full[:7]}", "tier": "public", "kind": "commit", "key": full[:7],
                    "title": subject[:180], "date": date,
                    "refs": {"decisions": decision_ids(subject), "tests": sorted({int(t) for t in TEST.findall(subject)}),
                             "classes": sorted(set(CLASS.findall(subject))), "commits": []},
                    "files": [n for n in names if n.strip()],
                    "source": {"repo": CODE_REPO, "commit": full}})
    return out, rng != ["HEAD"]


# ---- building, incrementally -------------------------------------------------------------------

def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"schema": SCHEMA, "sources": {}, "records": {}}


def rebuild(index, sources, parse):
    """Re-parses only the sources whose bytes changed; the rest keep their records."""
    report = {"parsed": [], "reused": [], "added": [], "changed": [], "removed": []}
    old_records, keep = index.get("records", {}), {}
    old_sources, new_sources = index.get("sources", {}), {}
    for name, path in sources:
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if old_sources.get(name, {}).get("sha256") == sha:
            ids = old_sources[name]["records"]
            keep.update({i: old_records[i] for i in ids if i in old_records})
            report["reused"].append(name)
        else:
            ids = []
            for r in parse(name, raw.decode("utf-8").replace("\r\n", "\n").split("\n")):
                keep[r["id"]] = r
                ids.append(r["id"])
            report["parsed"].append(name)
        new_sources[name] = {"sha256": sha, "records": ids}
    for i, r in keep.items():
        if i not in old_records:
            report["added"].append(i)
        elif old_records[i]["source"].get("sha256") != r["source"].get("sha256") or old_records[i]["source"].get("lines") != r["source"].get("lines"):
            report["changed"].append(i)
    report["removed"] = sorted(i for i, r in old_records.items() if r["kind"] != "commit" and i not in keep)
    index["sources"] = new_sources
    index["records"] = {**{i: r for i, r in old_records.items() if r["kind"] == "commit"}, **keep}
    return report


def build_public(root, out_dir):
    """The public tier, from the code repo only. It is never given a private path."""
    root, path = Path(root), Path(out_dir) / PUBLIC_OUT
    index = load(path)
    report = rebuild(index, [(f, root / f) for f in public_files(root)], lambda n, l: parse_public_file(root, n, l))
    commits, partial = parse_commits(root, index.get("git_head"))
    # A shallow checkout (the CI's) sees only its newest commits: the ones already indexed
    # stay, and the shallow boundary's file list (every file, as if added there) is not taken.
    shallow = git(root, "rev-parse", "--is-shallow-repository").strip() == "true"
    boundary = set()
    if shallow:
        cut = Path(git(root, "rev-parse", "--git-path", "shallow").strip())
        cut = cut if cut.is_absolute() else root / cut
        boundary = set(cut.read_text().split()) if cut.is_file() else set()
    elif not partial:
        index["records"] = {i: r for i, r in index["records"].items() if r["kind"] != "commit"}
    for c in commits:
        if shallow and c["id"] in index["records"]:
            continue
        if c["source"]["commit"] in boundary:
            c = {**c, "files": [], "files_unknown": True}
        if c["id"] not in index["records"]:
            report["added"].append(c["id"])
        index["records"][c["id"]] = c
    report["commits_parsed"], report["shallow"] = len(commits), shallow
    index.update(schema=SCHEMA, tier="public", git_head=git(root, "rev-parse", "HEAD").strip())
    check_records(index, "public")
    write(path, index)
    return report


def build_private(private_dir):
    """The private tier, from the state repo's files in `private_dir`, kept beside them."""
    private_dir = Path(private_dir)
    path = private_dir / PRIVATE_OUT
    index = load(path)
    sources = [(f, private_dir / f) for f in PRIVATE_FILES if (private_dir / f).is_file()]
    report = rebuild(index, sources, parse_private)
    index.update(schema=SCHEMA, tier="private")
    check_records(index, "private")
    write(path, index)
    return report


def check_records(index, tier):
    wrong = [i for i, r in index["records"].items() if r["tier"] != tier or not i.startswith(tier + ":")]
    if wrong:
        raise ValueError(f"{len(wrong)} record(s) of another tier in the {tier} index: {wrong[:3]}")


def write(path, index):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


# ---- privacy ---------------------------------------------------------------------------------

PRIVATE_MARK = re.compile(r'"(?:tier|id)"\s*:\s*"private\b')


def private_lines(private_dir, root):
    """The normalised lines (40+ characters) of the private files that are not also in the
    repo's committed text files (HEAD; neither the index nor the working tree, which may hold
    what is being checked): the text a public artifact must never carry."""
    public = set()
    try:
        tracked = git(root, "ls-tree", "-r", "--name-only", "HEAD").split("\n")
    except (subprocess.CalledProcessError, OSError):
        tracked = []           # no commit yet, or not a repository: nothing is public already
    for f in tracked:
        if f.endswith((".md", ".txt", ".yml", ".py")):
            try:
                public.update(norm(l) for l in git(root, "show", f"HEAD:{f}").split("\n"))
            except (subprocess.CalledProcessError, OSError):
                pass
    found = set()
    for f in PRIVATE_FILES:
        p = Path(private_dir) / f
        if p.is_file():
            found.update(n for l in read_lines(p) if len(n := norm(l)) >= 40 and n not in public)
    return found


def check_public(paths, private_dir=None, root="."):
    """Problems that would make a public artifact carry private knowledge: a private record,
    or a line of the private files. [] when the artifacts are clean."""
    secret = private_lines(private_dir, root) if private_dir and Path(private_dir).is_dir() else set()
    problems = []
    for p in map(Path, paths):
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if PRIVATE_MARK.search(text):
            problems.append(f"{p.name}: a private record")
        flat = norm(text.replace("\\n", " ").replace('\\"', '"'))
        hits = [s for s in secret if s in flat]
        if hits:
            problems.append(f"{p.name}: {len(hits)} line(s) of the private files, e.g. {hits[0][:60]!r}")
    return problems


# ---- retrieval ---------------------------------------------------------------------------------

def family(i):
    return re.sub(r"[a-z]$", "", i)


class Knowledge:
    def __init__(self, root=".", out_dir="graphify-out", private_dir=None, graph=None):
        self.root, self.private_dir = Path(root), Path(private_dir) if private_dir else None
        self.records = dict(load(Path(out_dir) / PUBLIC_OUT)["records"])
        if self.private_dir and (self.private_dir / PRIVATE_OUT).is_file():
            self.records.update(load(self.private_dir / PRIVATE_OUT)["records"])
        self.graph = Path(graph) if graph else Path(out_dir) / "graph.json"
        self._lines = {}

    def text(self, r):
        src = r["source"]
        if src.get("commit"):
            return r["title"]
        base = self.private_dir if src["repo"] == STATE_REPO else self.root
        if base is None:
            return r["title"]
        key = (src["repo"], src["file"])
        if key not in self._lines:
            p = base / src["file"]
            self._lines[key] = read_lines(p) if p.is_file() else []
        a, b = src["lines"]
        return "\n".join(self._lines[key][a - 1:b]) or r["title"]

    def code_files(self, task, top=4):
        """Code files whose graph nodes' labels share the most words with the task."""
        if not self.graph.is_file():
            return []
        want = set(stems(task))
        score = {}
        for n in json.loads(self.graph.read_text(encoding="utf-8"))["nodes"]:
            f = n.get("source_file") or ""
            if f.startswith(("src/", "scripts/")):
                hit = len(want & set(stems(n.get("label") or "")))
                if hit >= 2:
                    score[f] = score.get(f, 0) + hit
        return [f for f, _ in sorted(score.items(), key=lambda x: -x[1])[:top]]

    def query(self, task, files=(), limit=12):
        """What to read before the task: the records that bear on it, with their sources."""
        ids = {family(i) for i in decision_ids(task)}
        tests = {int(t) for t in TEST.findall(task)}
        classes = set(CLASS.findall(task))
        files = set(files) | {w for w in re.findall(r"[\w./-]+\.(?:py|md|yml|json|txt)", task)}
        files |= set(self.code_files(task)) if not files else set()
        terms = {w for w in words(task) if w not in STOP}
        recs = [r for r in self.records.values() if r["kind"] != "state"]
        docs, cut, size = {}, {}, {}
        for r in recs:      # the kind and the key are words too ("pin", "claude_model", "d108")
            ws = [w for w in words(f"{r['kind']} {r['key']} {r['key'].replace('_', ' ')} {r['title']} {self.text(r)}")
                  if w not in STOP]
            docs[r["id"]], cut[r["id"]], size[r["id"]] = set(ws), {w[:STEM] for w in ws}, len(ws) or 1
        df, dfc = {}, {}
        for i in docs:
            for w in docs[i]:
                df[w] = df.get(w, 0) + 1
            for w in cut[i]:
                dfc[w] = dfc.get(w, 0) + 1
        n, avg = len(docs) or 1, (sum(size.values()) / len(size)) if size else 1

        def match(i):
            """A word found as it is counts fully; found only by its first STEM letters (an
            inflected form: "searched"/"search", "სურათების"/"სურათები"), half."""
            return sum(math.log(1 + n / df[w]) if w in docs[i]
                       else 0.5 * math.log(1 + n / dfc[w[:STEM]]) if w[:STEM] in cut[i] else 0
                       for w in terms)
        # BM25 (k1 1.2, b 0.75) on word presence: a long record does not win by length alone
        weight = lambda i: 2.2 / (1 + 1.2 * (0.25 + 0.75 * size[i] / avg))
        touched = {}                       # decision family -> files its commits touched
        for r in recs:
            if r["kind"] == "commit":
                for d in r["refs"]["decisions"]:
                    touched.setdefault(family(d), set()).update(r.get("files", []))
        scored = []
        for r in recs:
            fams = {family(d) for d in r["refs"]["decisions"]}
            s = weight(r["id"]) * match(r["id"])
            s += 10 * len(fams & ids) + 8 * len(set(r["refs"]["tests"]) & tests) + 4 * len(set(r["refs"]["classes"]) & classes)
            if r["kind"] == "commit" and files & set(r.get("files", [])):
                s += 6
            if r["kind"] == "decision" and any(files & touched.get(f, set()) for f in fams):
                s += 6
            if r["kind"] == "regression" and r.get("test_class") and files & {"tests/test_regressions.py"}:
                s += 2
            if s > 0:
                scored.append((s, r["id"]))
        top = [i for _, i in sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]]
        # The other side of each top record: a decision's own commits and regression tests, a
        # commit's or test's decisions (by the decision's own number, not every one it mentions).
        own = lambda r: {family(r["key"].split(":")[-1])} if r["kind"] in ("decision", "deferred") else \
            {family(d) for d in r["refs"]["decisions"]}
        linked = set()
        for i in top:
            mine = own(self.records[i])
            for r in recs:
                if (r["kind"] == "failure_class" and self.records[i]["kind"] in ("decision", "deferred", "regression")
                        and r["key"] in self.records[i]["refs"]["classes"] and r["id"] not in top):
                    linked.add(r["id"])
                if r["id"] in top or r["kind"] not in ("decision", "commit", "regression"):
                    continue
                theirs = own(r) if r["kind"] == "decision" else {family(d) for d in r["refs"]["decisions"]}
                if self.records[i]["kind"] in ("decision", "deferred") and r["kind"] != "decision":
                    hit = mine & theirs
                else:
                    hit = mine & own(r) if r["kind"] == "decision" else set()
                if hit:
                    linked.add(r["id"])
        standing = sorted(i for i, r in self.records.items() if r.get("standing"))
        state = sorted(i for i, r in self.records.items() if r["kind"] == "state")
        return {"task": task, "files": sorted(files), "records": [self.brief(i) for i in top],
                "linked": [self.brief(i) for i in sorted(linked)][:limit],
                "standing_rules": [self.brief(i) for i in standing],
                "current_state": [self.brief(i) for i in state][:3]}

    def brief(self, i):
        r = self.records[i]
        src = r["source"]
        where = (f"{src['repo']}@{src['commit'][:7]}" if src.get("commit")
                 else f"{src['repo']}:{src['file']}:L{src['lines'][0]}-L{src['lines'][1]}")
        out = {"id": i, "kind": r["kind"], "title": r["title"], "read": where}
        for k in ("date", "status", "test_class"):
            if r.get(k):
                out[k] = r[k]
        refs = {k: v for k, v in r["refs"].items() if v}
        if r.get("files"):
            refs["files"] = r["files"][:6]
        if refs:
            out["refs"] = refs
        if r.get("temporary"):
            out["temporary"] = True
        return out


def render(result):
    line = lambda b: (f"- [{b['kind']}] {b['title'][:120]}"
                      + (f" ({b['date']})" if b.get("date") else "") + (f" [{b['status']}]" if b.get("status") else "")
                      + f"\n  read {b['read']}" + (f"  links {json.dumps(b['refs'], ensure_ascii=False)}" if b.get("refs") else ""))
    parts = [f"# Knowledge for: {result['task']}", f"files: {', '.join(result['files']) or '-'}", "", "## Most relevant"]
    parts += [line(b) for b in result["records"]] or ["- nothing indexed matches"]
    if result["linked"]:
        parts += ["", "## Linked (same decisions)"] + [line(b) for b in result["linked"]]
    if result["standing_rules"]:
        parts += ["", "## Standing rules (always)"] + [f"- {b['title'][:120]}  ({b['read']})" for b in result["standing_rules"]]
    if result["current_state"]:
        parts += ["", "## Current state (temporary, may be out of date)"] + [f"- {b['title'][:120]}  ({b['read']})" for b in result["current_state"]]
    return "\n".join(parts)


def guard_private(private_dir, root, out_dir):
    """Refuses a private folder inside the repository's working tree or the public output."""
    p = Path(private_dir).resolve()
    try:
        top = Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve()
    except (subprocess.CalledProcessError, OSError):
        top = Path(root).resolve()
    for public in (top, Path(out_dir).resolve()):
        if p == public or p.is_relative_to(public):
            raise SystemExit(f"the private folder {p} must stay outside the public repository ({public})")


def check_staged(root, private_dir):
    """Problems that would put private knowledge into a commit: a private index file staged,
    a private record, or a line of the private files among the staged lines. [] when clean."""
    names = git(root, "diff", "--cached", "--name-only").split("\n")
    problems = [f"{n}: a private index is never committed" for n in names if Path(n).name == PRIVATE_OUT]
    added = "\n".join(l[1:] for l in git(root, "diff", "--cached", "-U0", "--no-color").split("\n")
                      if l.startswith("+") and not l.startswith("+++"))
    if PRIVATE_MARK.search(added):
        problems.append("a private knowledge record")
    secret = private_lines(private_dir, root) if private_dir and Path(private_dir).is_dir() else set()
    flat = norm(added)
    hits = sorted(s for s in secret if s in flat)
    if hits:
        problems.append(f"{len(hits)} line(s) of the private files, e.g. {hits[0][:60]!r}")
    return problems


def pull(private_dir):
    """Reads the state repo's knowledge files into `private_dir` (read-only GitHub calls)."""
    private_dir = Path(private_dir)
    private_dir.mkdir(parents=True, exist_ok=True)
    for f in PRIVATE_FILES:
        data = subprocess.run(["gh", "api", f"repos/{STATE_SLUG}/contents/{f}", "-H", "Accept: application/vnd.github.raw"],
                              capture_output=True, check=True).stdout
        (private_dir / f).write_bytes(data)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["build", "query", "check", "check-staged", "pull"])
    ap.add_argument("task", nargs="?", default="")
    ap.add_argument("--private", default=str(DEFAULT_PRIVATE))
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="graphify-out")
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    guard_private(a.private, a.root, a.out)
    have_private = Path(a.private).is_dir()
    if a.command == "pull":
        pull(a.private)
    elif a.command == "build":
        print(json.dumps({"public": {k: len(v) if isinstance(v, list) else v for k, v in build_public(a.root, a.out).items()},
                          **({"private": {k: len(v) for k, v in build_private(a.private).items()}} if have_private else {})}))
    elif a.command == "check-staged":
        problems = check_staged(a.root, a.private)
        if not have_private:
            print(f"(no private folder at {a.private}: only private records are looked for; "
                  "run `python scripts/project_knowledge.py pull` for the full check)", file=sys.stderr)
        print("\n".join(problems) or "the staged change carries no private knowledge")
        sys.exit(1 if problems else 0)
    elif a.command == "check":
        out = Path(a.out)
        problems = check_public([p for p in out.iterdir() if p.is_file()], a.private, a.root)
        print("\n".join(problems) or "public artifacts carry no private knowledge")
        sys.exit(1 if problems else 0)
    else:
        result = Knowledge(a.root, a.out, a.private if have_private else None).query(a.task, a.files, a.limit)
        print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else render(result))


if __name__ == "__main__":
    main()
