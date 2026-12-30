"""D124 P1_MEASUREMENT (his decision 2026-12-22): the five protections around ONE measuring series of at
most 20 new stories. Specification: docs/P1_MEASUREMENT.md. This is no PASS of P1 and opens nothing after it.

The order is the protection: research and dossier -> core result -> frozen (sha256) -> the owner's blind
assessment of the 10 stories picked beforehand -> only then the auditor, in another process, on a copy
-> the frozen files are checked again and the core result is computed again. The auditor's notes do not
exist while anything that they could influence is still being decided.

This module reaches no model and no network by itself: `ask` and the search handlers come from the caller
and run only through call() and handlers(). An article's text is never written by this module: it goes to the
`store` the caller gives, and src/ has none until stage 3 (decision 20), so no series opens. It writes only under <private repo>/nba/v2/measure/p1. Errors
carry fixed codes, never a text of a story: the code repository's logs are public.
"""
from __future__ import annotations

import ast
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import dossier
import final_read
import investigate

MODE, LABEL = "P1_MEASUREMENT", "UNVALIDATED"
LIMIT, PICKED = 20, 10                      # his conditions 2026-12-22
PRIVATE = "0m3n1t0/nba-rumors-state"
PLACE = Path("nba/v2/measure/p1")           # one place = one series
SRC = Path(__file__).resolve().parent
PARTS = ("dossier.py", "identity.py", "investigate.py", "quote_diff.py", "final_read.py", "script.py",
         "evidence_audit.py", "audit_worker.py", "measure.py", "source_reader.py", "page_worker.py", "robots.py")
RULE = ("the 10 lowest sha256(seed:number), seed = sha256 of the sealed story list and the code commit; "
        "a picked story without a dossier is not replaced")

SERIES = ("NOT_STARTED", "RUNNING", "PAUSED", "COMPLETED")
STORY = ("WAITING", "STARTED", "FROZEN", "ASSESSED", "AUDITED", "DEFERRED")
CRITERION = ("NOT_RUN", "INSUFFICIENT", "MET", "NOT_MET")       # there is no PASS, so none can be written
PAUSES = ("STATUS_REFUSED", "CORE_CHANGED", "AFTER_FREEZE", "UNKNOWN_FIELD", "VERSION_CHANGED", "MODEL_CHANGED",
          "PAID_ACCESS", "PRIVATE_IN_LOG", "AUDITOR_LIMIT", "JOURNAL_CHANGED")
KINDS = ("RESEARCH", "AUDIT")
CONSENTS = ("NO_EXTRA_COST", *KINDS)        # each one the owner's own words, given separately
ENDS = ("CLAUDE_LIMIT", "BAD_ANSWER", "SOURCES_UNREADABLE", "BAD_DOSSIER", "TECHNICAL")     # no dossier: why
# criterion -> (the report's part, the D124 rule on k of n; None = no rule, or it may not be judged here)
CRITERIA = {
    "background_coverage": ("research", None),
    "eids_support": ("research", lambda k, n: 100 * k >= 95 * n),
    "single_never_corroborated": ("research", lambda k, n: k == 0),
    "known_errors": ("auditor", lambda k, n: k == n),
    "repeat_disagreement": ("auditor", lambda k, n: 100 * k <= 5 * n),
    "false_alarms": ("auditor", None),      # 7/94: stays INSUFFICIENT (his decision 2026-12-22)
}
PAID = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_BEDROCK_BASE_URL",
        "ANTHROPIC_VERTEX_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
        "ANTHROPIC_FOUNDRY_API_KEY", "AWS_BEARER_TOKEN_BEDROCK")
PRODUCTION = ("YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")     # the upload rights: never beside a measurement
SUPPORTED = ("YES", "NO", "CANNOT_TELL")


class Stop(Exception):
    """Refused. args[0] is a fixed code; a story's text never gets into an exception."""


def canon(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def sha(x: str | bytes) -> str:
    return hashlib.sha256(x.encode("utf-8") if isinstance(x, str) else x).hexdigest()


def now() -> str:
    """Tbilisi time (UTC+4)."""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=4))).isoformat(timespec="seconds")


def _git(where: Path, *args) -> str | None:
    r = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


# ---------- protection 4: what exactly made a result ----------

def _constant(file: str, name: str) -> str:
    """A module's constant, read without importing the module (the auditor is never imported here)."""
    for node in ast.parse((SRC / file).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == name:
            return ast.literal_eval(node.value)
    raise KeyError(name)


def thresholds() -> dict:
    return {"copy_cut": dossier.COPY_CUT, "quote_place": final_read.EVIDENCE_MATCH, "searches": investigate.SEARCHES,
            "articles": investigate.ARTICLES, "rounds": investigate.ROUNDS,
            "extra": [investigate.EXTRA_SEARCHES, investigate.EXTRA_ARTICLES, investigate.EXTRA_PER_STORY,
                      investigate.EXTRA_PER_RUN], "limit": LIMIT, "picked": PICKED}


def code_version() -> dict:
    """The committed code that runs. An uncommitted change in src/ has no version, so nothing may run."""
    commit, dirty = _git(SRC, "rev-parse", "HEAD"), _git(SRC, "status", "--porcelain", "--untracked-files=all", "--", ".")
    if not commit or dirty is None or dirty.strip():
        raise Stop("CODE_NOT_COMMITTED")
    return {"commit": commit.strip(), "files": {f: sha((SRC / f).read_bytes()) for f in PARTS},
            "prompts": {f: sha(_constant(f, "PROMPT")) for f in ("identity.py", "evidence_audit.py")},
            "thresholds": sha(canon(thresholds()))}


STAMP = ("mode", "label", "series", "story", "part", "version", "model", "returned_models", "cli", "texts", "made", "files")


def stamp_problem(s) -> str | None:
    if not isinstance(s, dict) or set(s) != set(STAMP):
        return "STAMP_INCOMPLETE"
    return "STAMP_INCOMPLETE" if any(v in (None, "", [], {}) for v in s.values()) else None


def for_next_stage(folder: Path) -> dict:
    """What any later stage must call to take a result of this mode: it never gets one."""
    try:
        stamp = json.loads((folder / "stamp.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop("STAMP_INCOMPLETE") from None
    if stamp_problem(stamp) or stamp["mode"] == MODE or stamp["label"] == LABEL:
        raise Stop("UNVALIDATED")
    return stamp


# ---------- where it may run ----------

def paid_access(env=None) -> str | None:
    """The first sign that a call could be billed apart from the subscription. It cannot see the account's
    "usage credits" switch: only the owner can (consent NO_EXTRA_COST)."""
    env = os.environ if env is None else env
    for name in PAID:
        if env.get(name):
            return name
    home = Path(env.get("CLAUDE_CONFIG_DIR") or Path(env.get("HOME") or "/") / ".claude")
    for f in (home / "settings.json", home / "settings.local.json", Path(".claude/settings.json"), Path(".claude/settings.local.json"),
              SRC.parent / ".claude/settings.json", Path("/etc/claude-code/managed-settings.json")):
        with contextlib.suppress(OSError):
            text = f.read_text(encoding="utf-8", errors="replace")
            for name in ("apiKeyHelper", *PAID):
                if name in text:
                    return name
    return None


def not_private(repo: Path, env=None) -> str | None:
    """Only the private repository, and on GitHub Actions only a run of a private one."""
    env = os.environ if env is None else env
    top, url = _git(repo, "rev-parse", "--show-toplevel"), _git(repo, "remote", "get-url", "origin")
    if not top or Path(top.strip()).resolve() != repo.resolve() or not url:
        return "NOT_PRIVATE"
    if not re.search(rf"[/:]{re.escape(PRIVATE)}(\.git)?/?$", url.strip()):
        return "NOT_PRIVATE"
    if env.get("GITHUB_ACTIONS"):
        try:
            if json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["repository"]["private"] is not True:
                return "PUBLIC_RUN"
        except (OSError, ValueError, KeyError, TypeError):
            return "PUBLIC_RUN"
    return "PRODUCTION_ACCESS" if any(env.get(n) for n in PRODUCTION) else None


# ---------- which stories are new ----------

def seen(repo: Path) -> set[str]:
    """Every link and every whole title kept in the private repository's checkout: the history, the evals, the
    kept runs, the v2 folders. Exact only: the same story under another title and link is not found here."""
    out: set[str] = set()

    def walk(x, key=""):
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str) and (x.startswith(("http://", "https://")) or key in ("title", "headline")):
            out.add(_same(x))

    def read(name: str, data: bytes):
        text = data.decode("utf-8", errors="replace")
        for part in (text.splitlines() if name.endswith(".jsonl") else [text]):
            with contextlib.suppress(ValueError):
                walk(json.loads(part))

    base = repo / "nba"
    for f in sorted(base.rglob("*")):
        if repo / PLACE in f.parents or not f.is_file():
            continue
        if f.suffix in (".json", ".jsonl"):
            read(f.name, f.read_bytes())
        elif f.name.endswith(".tar.gz"):
            with tarfile.open(f) as tar:
                for m in tar:
                    if m.isfile() and m.name.endswith((".json", ".jsonl")):
                        read(m.name, tar.extractfile(m).read())
    return out


def _same(x: str) -> str:
    return " ".join(x.split()).casefold()


def pick(stories: list[dict], commit: str) -> list[str]:
    seed = sha(canon([stories, commit]))
    return sorted(sorted((s["id"] for s in stories), key=lambda i: sha(f"{seed}:{i}"))[:PICKED])


# ---------- the core result: a pure function, the auditor is no parameter of it ----------

def core_result(d: dict, texts: dict[str, str], readings: dict[str, dict], plan: dict, review: dict, spent: dict) -> dict:
    """readings = {sid: how the reader read it}, the reader's own records; plan = the sealed plan, review = the completeness review's answer (investigate.review_problem), spent =
    next_step's own counters. Nothing else is accepted, and nothing here is believed that the dossier can show."""
    if not isinstance(spent, dict) or set(spent) != {"gap_requests", "story_extra", "run_extra", "claude_limit", "stopped"}:
        raise Stop("UNKNOWN_FIELD")
    if dossier.schema_problems(d):
        raise Stop("BAD_DOSSIER")
    bad = investigate.plan_problem(plan) or investigate.review_problem(review, plan, d)
    if bad:
        raise Stop(bad)
    sids = [s["sid"] for s in d["sources"]]
    if not isinstance(readings, dict) or set(readings) != set(sids):
        raise Stop("NO_READING")
    for r in readings.values():
        if dossier.reading_problem(r, None) != "no text":       # whole, and a record of a text: FAILED has none
            raise Stop("NO_READING")
    pairs = dossier.settle(dossier.copies(texts))       # nobody answers the copy question yet: all in doubt
    v = dossier.standing(d, readings)                   # what is left once PARTIAL sources carry nothing
    table = {r["eid"]: r for r in dossier.corroboration_table(v, pairs)}
    problems, n = dossier.check(v, texts), review["angle"]["index"]
    problems += [x for x in (dossier.check(d, texts) if v != d else []) if x not in problems]       # a false quote stays false
    problems += [("source", f"source {s['sid']}", "read as another text than this one") for s in d["sources"]
                 if readings[s["sid"]]["text_sha256"] != s["text_sha256"]]
    c = investigate.completeness(v, problems, dossier.roots(v, pairs), plan, review)
    try:
        step = investigate.next_step(c, **spent)
    except TypeError:
        raise Stop("BAD_ANSWER") from None
    return {"mode": MODE, "label": LABEL,
            "claims": [{"eid": e["eid"], "type": e["type"], "level": table[e["eid"]]["level"],
                        "groups": table[e["eid"]]["groups"]} for e in d["evidence"]],
            "mechanical": [list(x) for x in problems],
            # the source's own words around a quote stay out: this file goes to git (decision 20)
            "open_questions": _ours(dossier.quote_differences(d, texts)),
            # never "whole": a met check means that no gap was FOUND in what was really read
            "source_limits": [{"sid": s, "code": LIMITS[readings[s]["status"]]} for s in dict.fromkeys(sids)
                              if readings[s]["status"] in LIMITS], "copies_in_doubt": [list(x) for x in pairs],
            "angle": {"index": n, "eids": d["angles"][n]["eids"]}, "completeness": c["met"], **step}


def _ours(differences: list[dict]) -> list[dict]:
    """The differences without the source's own words: its hash and the quote's id are enough to find them again."""
    return [{k: x for k, x in q.items() if k != "source"} for q in differences]


LIMITS = {"PARTIAL": "SOURCE_PARTIAL", "UNPROVEN": "SOURCE_END_UNPROVEN"}


# ---------- the series ----------

class Series:
    """status() and every story's state are computed from the journal; nothing writes a status by hand."""

    def __init__(self, repo: str | Path, store=None):
        """store: put(story, {sid: text}) and get(story) -> {sid: text}. The only place an article's text may go."""
        self.repo, self.store = Path(repo), store
        self.root = self.repo / PLACE
        self.journal, self.head = self.root / "journal.jsonl", self.root / "head.json"

    # files -------------------------------------------------------------------------------------------

    def _write(self, path: Path, text: str, *, inside: Path | None = None) -> None:
        """The only writer, never outside its folder. _save() keeps it off everything the journal names."""
        base = (inside or self.root).resolve()
        if base != path.resolve() and base not in path.resolve().parents:
            raise Stop("OUTSIDE")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)

    @contextlib.contextmanager
    def _lock(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / ".lock", "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            yield

    # journal -----------------------------------------------------------------------------------------

    def events(self) -> list[dict]:
        """The chained journal. A changed, removed or cut line is JOURNAL_CHANGED: against its own hashes,
        against head.json, and against what git already keeps."""
        lines = self.journal.read_text(encoding="utf-8").splitlines() if self.journal.exists() else []
        out, prev = [], ""
        try:
            for i, line in enumerate(lines):
                e = json.loads(line)
                h = e.pop("hash")
                if e["n"] != i or e["prev"] != prev or sha(canon(e)) != h:
                    raise ValueError
                out.append({**e, "hash": h})
                prev = h
            head = json.loads(self.head.read_text(encoding="utf-8")) if self.head.exists() else {"n": 0, "hash": ""}
            # one line more than the head: the run died between the two writes; the chain still holds
            late = {"n": len(out) - 1, "hash": out[-2]["hash"] if len(out) > 1 else ""}
            if head != {"n": len(out), "hash": prev} and head != late:
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Stop("JOURNAL_CHANGED") from None
        kept = _git(self.repo, "show", f"HEAD:{(PLACE / 'journal.jsonl').as_posix()}")
        if kept and lines[:len(kept.splitlines())] != kept.splitlines():
            raise Stop("JOURNAL_CHANGED")
        if not out and (self.root / "stories").exists():
            raise Stop("JOURNAL_CHANGED")
        return out

    def _add(self, event: str, **data) -> dict:
        old = self.events()
        e = {"n": len(old), "prev": old[-1]["hash"] if old else "", "at": now(), "event": event, "data": data}
        e["hash"] = sha(canon({k: v for k, v in e.items()}))
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.journal, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self._write(self.head, canon({"n": len(old) + 1, "hash": e["hash"]}))
        return e

    def _pause(self, reason: str):
        """Writes the pause (once) and refuses. A damaged journal cannot hold one: status() says PAUSED."""
        assert reason in PAUSES
        if reason != "JOURNAL_CHANGED":
            ev = self.events()
            if ev and self._paused(ev) is None:
                self._add("PAUSED", reason=reason)
        raise Stop(reason)

    # states ------------------------------------------------------------------------------------------

    @staticmethod
    def _paused(ev: list[dict]) -> dict | None:
        last = next((e for e in reversed(ev) if e["event"] in ("PAUSED", "RESUMED")), None)
        return last if last and last["event"] == "PAUSED" else None

    @staticmethod
    def _opened(ev: list[dict]) -> dict:
        if not ev or ev[0]["event"] != "OPENED":
            raise Stop("NOT_STARTED")
        return ev[0]["data"]

    def stories(self, ev: list[dict] | None = None) -> dict[str, str]:
        ev = self.events() if ev is None else ev
        out = {s["id"]: "WAITING" for s in self._opened(ev)["stories"]}
        for e in ev:
            sid = e["data"].get("story")
            if e["event"] == "CALL" and out[sid] == "WAITING":
                out[sid] = "STARTED"            # counted from its first model call, whatever comes of it
            elif e["event"] in ("FROZEN", "DEFERRED", "ASSESSED", "AUDITED") and out[sid] != "AUDITED":
                out[sid] = e["event"]
        return out

    def status(self) -> str:
        try:
            ev = self.events()
        except Stop:
            return "PAUSED"
        if not ev:
            return "NOT_STARTED"
        if self._paused(ev):
            return "PAUSED"
        return "COMPLETED" if set(self.stories(ev).values()) <= {"AUDITED", "DEFERRED"} else "RUNNING"

    def _version(self, ev: list[dict]) -> dict:
        """The sealed version, or the one a resumption put in its place."""
        got = self._opened(ev)["version"]
        for e in ev:
            if e["event"] == "RESUMED" and e["data"]["version"]:
                got = e["data"]["version"]
        return got

    def _intact(self, ev: list[dict]) -> bool:
        """Every frozen file is there, unchanged, and nothing was added beside it."""
        for e in ev:
            if e["event"] in ("FROZEN", "ASSESSED", "AUDITED"):
                folder = self.root / "stories" / e["data"]["story"]
                for name, h in e["data"]["files"].items():
                    f = folder / name
                    if not f.is_file() or sha(f.read_bytes()) != h:
                        return False
                if e["event"] == "FROZEN" and {f"core/{f.name}" for f in (folder / "core").iterdir()} != set(e["data"]["files"]):
                    return False
        return True

    def _ready(self, cli: str | None = None) -> list[dict]:
        """Every door goes through here (inside the lock): private place, journal, state, frozen files, version,
        paid access. Whatever does not agree stops the series BEFORE anything else happens."""
        bad = not_private(self.repo)
        if bad:
            raise Stop(bad)
        ev = self.events()
        self._opened(ev)
        if self._paused(ev):
            raise Stop("PAUSED")
        if not self._intact(ev):
            self._pause("CORE_CHANGED")
        if code_version() != self._version(ev) or (cli is not None and cli != self._opened(ev)["cli"]):
            self._pause("VERSION_CHANGED")
        if paid_access():
            self._pause("PAID_ACCESS")
        return ev

    # the owner's words ---------------------------------------------------------------------------------

    @staticmethod
    def _words(words, date) -> dict:
        """The code can demand his words and their date; it cannot prove that he wrote them."""
        try:
            datetime.date.fromisoformat(date)
            assert words.strip()
        except (ValueError, TypeError, AttributeError, AssertionError):
            raise Stop("NO_CONSENT") from None
        return {"words": words, "date": date}

    def consent(self, kind: str, words: str, date: str) -> None:
        with self._lock():
            self._ready()
            if kind not in CONSENTS:
                raise Stop("NO_CONSENT")
            self._add("CONSENT", kind=kind, **self._words(words, date))

    def pause_id(self) -> str | None:
        p = self._paused(self.events())
        return p["hash"] if p else None

    def resume(self, pause: str, words: str, date: str, new_version: bool = False) -> None:
        """Only with his consent to exactly this pause. It gives no permission for a model and repairs
        nothing: a changed frozen file pauses the series again at the next step."""
        with self._lock():
            ev = self.events()
            p = self._paused(ev)
            if not p or p["hash"] != pause:
                raise Stop("NO_CONSENT")
            self._add("RESUMED", pause=pause, version=code_version() if new_version else None, **self._words(words, date))

    # opening -------------------------------------------------------------------------------------------

    def open(self, stories: list[dict], novelty: dict[int, dict], model: str, cli: str) -> list[str]:
        """Seals the whole list, its order and the 10 stories the owner will assess, before any result.
        stories: [{"title", "links"}], 10 to 20 of them; novelty: {position from 0: {"verdict": "NEW", "by", "why"}},
        the answer of a check by MEANING, made outside this code: without it no series opens."""
        bad = not_private(self.repo)
        if bad:
            raise Stop(bad)
        if self.store is None:
            raise Stop("NO_TEXT_STORE")
        with self._lock():
            if self.events() or _git(self.repo, "log", "--all", "--oneline", "-1", "--", str(PLACE)):
                raise Stop("ALREADY_OPENED")
            if paid_access():
                raise Stop("PAID_ACCESS")
            if not isinstance(stories, list) or not PICKED <= len(stories) <= LIMIT:
                raise Stop("STORY_COUNT")
            if not all(isinstance(x, str) and x.strip() for x in (model, cli)):
                raise Stop("VERSION_CHANGED")
            old, rows = seen(self.repo), []
            for i, s in enumerate(stories):
                if (not isinstance(s, dict) or set(s) != {"title", "links"} or not isinstance(s["title"], str) or not s["title"].strip()
                        or not isinstance(s["links"], list) or not s["links"] or not all(isinstance(x, str) and x.strip() for x in s["links"])):
                    raise Stop("BAD_STORY")
                mine = {_same(x) for x in (s["title"], *s["links"])}
                if mine & old:
                    raise Stop("ALREADY_SEEN")
                old |= mine
                v = novelty.get(i)
                if (not isinstance(v, dict) or set(v) != {"verdict", "by", "why"} or v["verdict"] != "NEW"
                        or not all(isinstance(v[k], str) and v[k].strip() for k in ("by", "why"))):
                    raise Stop("NOVELTY_NOT_CHECKED")
                rows.append({"id": f"{i + 1:02d}", "title": s["title"], "links": s["links"], "novelty": v})
            version = code_version()
            picked = pick(rows, version["commit"])
            self._add("OPENED", mode=MODE, limit=LIMIT, stories=rows, rule=RULE, picked=picked, version=version,
                      thresholds=thresholds(), model=model, cli=cli, seen=len(old))
            return picked

    # the only way to a model -----------------------------------------------------------------------------

    def call(self, kind: str, story: str, prompt: str, ask, cli: str) -> str:
        """ask(prompt) -> the CLI's JSON answer. The call is in the journal BEFORE it is made, so a crash cannot
        hide a started story; the story's place is used by it."""
        with self._lock():
            ev = self._ready(cli)
            if kind not in KINDS:
                raise Stop("NO_CONSENT")
            states, given = self.stories(ev), {e["data"]["kind"] for e in ev if e["event"] == "CONSENT"}
            if not {"NO_EXTRA_COST", kind} <= given:
                raise Stop("NO_CONSENT")
            if kind == "RESEARCH":
                self._may_research(states, story)
            else:
                self._may_audit(ev, states, story)
            n = self._add("CALL", kind=kind, story=story, prompt=sha(prompt), cli=cli)["n"]
        try:
            got = json.loads(ask(prompt))
            text, models, cost = got["result"], sorted(got["modelUsage"]), got.get("total_cost_usd")
            assert isinstance(text, str) and models and not got.get("is_error")
        except Exception as exc:        # whatever it was, its text stays out of the log
            with self._lock():
                self._add("CALL_FAILED", call=n, story=story, error=type(exc).__name__)
            raise Stop("CALL_FAILED") from None
        with self._lock():
            # cost: the CLI's computed figure, kept as it is; it neither proves nor excludes a bill
            self._add("ANSWER", call=n, kind=kind, story=story, answer=sha(text), models=models, computed_cost_usd=cost)
            if models != [self._opened(self.events())["model"]]:
                self._pause("MODEL_CHANGED")
        return text

    @staticmethod
    def _may_research(states: dict[str, str], story: str) -> None:
        """Strictly in the sealed order, one story at a time: none is skipped, none is replaced."""
        open_ = next((s for s in sorted(states) if states[s] in ("WAITING", "STARTED")), None)
        if story not in states or story != open_:
            raise Stop("OUT_OF_ORDER")

    def _may_audit(self, ev: list[dict], states: dict[str, str], story: str) -> None:
        """Only when no story is still being researched and every picked dossier has its assessment."""
        if set(states.values()) & {"WAITING", "STARTED"}:
            raise Stop("STORIES_OPEN")
        done = {e["data"]["story"] for e in ev if e["event"] == "ASSESSED"}
        if any(s not in done and states[s] != "DEFERRED" for s in self._opened(ev)["picked"]):
            raise Stop("NOT_ASSESSED")
        if states.get(story) not in ("FROZEN", "ASSESSED"):
            raise Stop("OUT_OF_ORDER")

    def handlers(self, story: str, given: dict) -> dict:
        """The research's search functions, each one working only while this story is being researched."""
        if set(given) - set(investigate.REQUESTS):
            raise Stop("UNKNOWN_FIELD")

        def door(kind, f):
            def run(params):
                with self._lock():
                    ev = self._ready()
                    if self.stories(ev).get(story) != "STARTED":
                        raise Stop("RESEARCH_CLOSED")
                    self._plan(ev, story)       # nothing is searched before the plan is sealed
                got = f(params)
                if kind == "article_read":
                    self._note_reading(story, params["link"], got)
                return got
            return run
        return {k: door(k, f) for k, f in given.items()}

    def _note_reading(self, story: str, link: str, got) -> None:
        """How an article was read goes into the journal at once, without its text: nobody can change it later."""
        one = got[0] if isinstance(got, list) and len(got) == 1 and isinstance(got[0], dict) else {}
        if dossier.reading_problem(one.get("reading"), one.get("text")):
            raise Stop("NO_READING")
        with self._lock():
            ev = self._ready()
            if self.stories(ev).get(story) != "STARTED":
                raise Stop("RESEARCH_CLOSED")
            self._add("READ", story=story, link=link, reading=one["reading"])

    @staticmethod
    def _readings(ev: list[dict], story: str, d) -> dict[str, dict]:
        """{sid: the journal's record of exactly this text}; the strictest, when one text was read twice."""
        if dossier.schema_problems(d):
            raise Stop("BAD_DOSSIER")
        kept = [e["data"]["reading"] for e in ev if e["event"] == "READ" and e["data"]["story"] == story]
        out = {}
        for s in d["sources"]:
            mine = [r for r in kept if r["text_sha256"] == s["text_sha256"]]
            if not mine:
                raise Stop("NO_READING")
            out[s["sid"]] = min(mine, key=lambda r: dossier.READ.index(r["status"]))
        return out

    # the sealed plan ------------------------------------------------------------------------------------

    @staticmethod
    def _plan(ev: list[dict], story: str) -> dict:
        """The plan as the journal holds it: the one sealed first, with every point added later."""
        got = next((e["data"]["plan"] for e in ev if e["event"] == "PLANNED" and e["data"]["story"] == story), None)
        if got is None:
            raise Stop("NO_PLAN")
        more = [p for e in ev if e["event"] == "PLAN_EXTENDED" and e["data"]["story"] == story for p in e["data"]["points"]]
        return {**got, "must_have": [*got["must_have"], *more]}

    def _form(self, bad: str | None) -> None:
        """Refuses an answer of a wrong form; a field nobody knows stops the series (his condition 5)."""
        if bad == "UNKNOWN_FIELD":
            self._pause(bad)
        if bad:
            raise Stop(bad)

    def plan(self, story: str, plan: dict) -> None:
        """Seals the research plan, once, after the story's first call and before its first search."""
        with self._lock():
            ev = self._ready()
            self._not_closed(ev, story)
            self._form(investigate.plan_problem(plan))
            if any(e["event"] == "PLANNED" and e["data"]["story"] == story for e in ev):
                raise Stop("ALREADY_PLANNED")
            self._add("PLANNED", story=story, plan=plan)

    def extend_plan(self, story: str, points: list[dict]) -> None:
        """Adds must-have points. No function takes one away or rewrites it."""
        with self._lock():
            ev = self._ready()
            self._not_closed(ev, story)
            self._form(investigate.points_problem(points) or (None if points else "BAD_ANSWER"))
            if {p["id"] for p in points} & {p["id"] for p in self._plan(ev, story)["must_have"]}:
                raise Stop("BAD_ANSWER")
            self._add("PLAN_EXTENDED", story=story, points=points)

    # the core -------------------------------------------------------------------------------------------

    def _stamp(self, ev: list[dict], story: str, part: str, texts: dict[str, str], files: dict) -> dict:
        o, kind = self._opened(ev), {"core": "RESEARCH", "audit": "AUDIT"}[part]
        s = {"mode": MODE, "label": LABEL, "series": ev[0]["hash"], "story": story, "part": part, "version": self._version(ev),
             "model": o["model"], "cli": o["cli"], "made": now(), "texts": {k: sha(t) for k, t in texts.items()}, "files": files,
             "returned_models": sorted({m for e in ev if e["event"] == "ANSWER" and e["data"]["story"] == story
                                        and e["data"]["kind"] == kind for m in e["data"]["models"]})}
        if stamp_problem(s):
            raise Stop("STAMP_INCOMPLETE")
        return s

    def freeze(self, story: str, d: dict, texts: dict[str, str], review: dict, spent: dict) -> dict:
        """Computes the core result and closes the story. Never a second time. The plan and the reader's records come from
        the journal; the texts go to the store and only their hashes stay here."""
        if self.store is None:
            raise Stop("NO_TEXT_STORE")
        with self._lock():
            ev = self._ready()
            self._not_closed(ev, story)
            plan = self._plan(ev, story)
            try:
                readings = self._readings(ev, story, d)
                result = core_result(d, texts, readings, plan, review, spent)
            except Stop as exc:
                if exc.args[0] == "UNKNOWN_FIELD":
                    self._pause("UNKNOWN_FIELD")
                raise
            if result["provisional_step"] == "EXTRA_ROUND":
                raise Stop("RESEARCH_OPEN")
            files = {"core/dossier.json": canon(d), "core/readings.json": canon(readings),
                     "core/judged.json": canon({"plan": plan, "review": review, "spent": spent}), "core/result.json": canon(result)}
            files["core/stamp.json"] = canon(self._stamp(ev, story, "core", texts, {k: sha(v) for k, v in files.items()}))
            kept = {k: sha(t) for k, t in texts.items()}
            self._stored(lambda: self.store.put(story, dict(texts)))
            self._texts(story, kept)                    # what cannot be read back is not frozen
            self._save(story, "core", files)
            self._add("FROZEN", story=story, files={k: sha(v) for k, v in files.items()})
            return result

    def _not_closed(self, ev: list[dict], story: str) -> None:
        state = self.stories(ev).get(story)
        if state in ("FROZEN", "ASSESSED", "AUDITED"):
            self._pause("AFTER_FREEZE")         # somebody tries to change a story's fate after its freeze
        if state != "STARTED":
            raise Stop("OUT_OF_ORDER")

    def defer(self, story: str, why: str) -> None:
        """A started story that ends without a dossier. It keeps its place among the 20."""
        with self._lock():
            ev = self._ready()
            self._not_closed(ev, story)
            if why not in ENDS:
                raise Stop("UNKNOWN_FIELD")
            self._add("DEFERRED", story=story, why=why)

    def _save(self, story: str, part: str, files: dict[str, str]) -> None:
        """A file the journal already names is never written again; one a dead run left without its line is."""
        folder = self.root / "stories" / story
        named = {f for e in self.events() if e["data"].get("story") == story for f in e["data"].get("files", ())}
        if named & set(files):
            raise Stop("EXISTS")
        for name, text in files.items():
            self._write(folder / name, text, inside=folder / part)

    @staticmethod
    def _stored(f):
        """The store's own error may name a story: only the code goes on."""
        try:
            return f()
        except Exception:
            pass
        raise Stop("TEXTS_GONE")

    def _texts(self, story: str, want: dict[str, str] | None = None) -> dict[str, str]:
        """The story's texts from the store, exactly those that were frozen, or TEXTS_GONE. Never fetched again: the
        page may have changed since."""
        if self.store is None:
            raise Stop("NO_TEXT_STORE")
        if want is None:
            want = json.loads((self.root / "stories" / story / "core/stamp.json").read_text(encoding="utf-8"))["texts"]
        got = self._stored(lambda: self.store.get(story))
        if not isinstance(got, dict) or {k: sha(t) if isinstance(t, str) else None for k, t in got.items()} != want:
            raise Stop("TEXTS_GONE")
        return got

    def _core(self, story: str) -> dict[str, dict]:
        return {n: json.loads((self.root / "stories" / story / "core" / f"{n}.json").read_text(encoding="utf-8"))
                for n in ("dossier", "readings", "judged", "result")}

    # protection 5: the owner's blind assessment -----------------------------------------------------------

    def form(self, story: str) -> dict:
        """What the owner sees before he answers: claims, sentences, sources. No type, no level, no mechanical
        or research verdict, no next step, no hint."""
        with self._lock():
            ev = self._ready()
            if story not in self._opened(ev)["picked"] or self.stories(ev)[story] != "FROZEN":
                raise Stop("NOT_TO_ASSESS")
        c, texts = self._core(story), self._texts(story)
        d, claims = c["dossier"], {e["eid"]: e["claim"] for e in c["dossier"]["evidence"]}
        return {"story": story, "title": d["story"]["title"],
                "claims": [{"id": e["eid"], "claim": e["claim"], "sentences": e["quotes"],
                            "stands_on": [claims.get(p, "") for p in e["premises"]]} for e in d["evidence"]],
                "background": [b["text"] for b in d["background"]],
                "sources": [{"sid": s["sid"], "publisher": s["publisher"], "url": s["url"], "text": texts.get(s["sid"], "")}
                            for s in d["sources"]],
                "answer": {"claims": {"<id>": {"supported": list(SUPPORTED), "type": list(dossier.TYPES)}},
                           "important_background_missing": list(SUPPORTED), "note": "free text, may be empty"}}

    def assess(self, story: str, answer: dict) -> int:
        """Keeps his answer; a later one is added beside the first and never replaces it. The report counts
        the first. Returns the answer's number."""
        with self._lock():
            ev = self._ready()
            state = self.stories(ev).get(story)
            if story not in self._opened(ev)["picked"] or state not in ("FROZEN", "ASSESSED", "AUDITED"):
                raise Stop("NOT_TO_ASSESS")
            self._texts(story)                          # an assessment without the sources in sight is none
            ids = {e["eid"] for e in self._core(story)["dossier"]["evidence"]}
            try:
                ok = (set(answer) == {"claims", "important_background_missing", "note"} and set(answer["claims"]) == ids
                      and answer["important_background_missing"] in SUPPORTED and isinstance(answer["note"], str)
                      and all(set(a) == {"supported", "type"} and a["supported"] in SUPPORTED and a["type"] in dossier.TYPES
                              for a in answer["claims"].values()))
            except (TypeError, KeyError, AttributeError):
                ok = False
            if not ok:
                raise Stop("ANSWER_INCOMPLETE")
            n = 1 + sum(e["event"] == "ASSESSED" and e["data"]["story"] == story for e in ev)
            after = any(e["event"] == "CALL" and e["data"]["kind"] == "AUDIT" for e in ev)
            files = {f"assessment/{n}.json": canon({"answer": answer, "number": n, "after_audit": after})}
            self._save(story, "assessment", files)
            self._add("ASSESSED", story=story, number=n, after_audit=after, files={k: sha(v) for k, v in files.items()})
            return n

    # protections 1 and 2: the auditor, last and apart -------------------------------------------------------

    @staticmethod
    def _worker(what: str, folder: Path, answer: str = "") -> str:
        """The auditor's code in its own process, with a copy of the core and an empty environment."""
        r = subprocess.run([sys.executable, "-B", str(SRC / "audit_worker.py"), what, str(folder)], input=answer,
                           capture_output=True, text=True, cwd=folder, env={"PATH": "/usr/bin:/bin", "PYTHONIOENCODING": "utf-8"})
        if r.returncode:
            raise Stop("AUDIT_FAILED")
        return r.stdout

    def audit(self, story: str, ask, cli: str) -> None:
        """Returns nothing: no caller gets a verdict from here to act on."""
        with self._lock():
            ev = self._ready(cli)
            self._may_audit(ev, self.stories(ev), story)
            texts = {s: self._texts(s) for s in self.stories(ev) if (self.root / "stories" / s / "core").exists()}
        copy = {"dossier": self._core(story)["dossier"], "texts": texts[story]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for n, x in copy.items():
                (folder / f"{n}.json").write_text(canon(x), encoding="utf-8")
            raw = self.call("AUDIT", story, self._worker("prompt", folder), ask, cli)
            notes = json.loads(self._worker("notes", folder, raw))
        with self._lock():
            ev = self._ready()                      # the frozen files once more, after the auditor ran
            files = {"audit/notes.json": canon([{**n, "differences": _ours(n["differences"])} for n in notes])}
            files["audit/stamp.json"] = canon(self._stamp(ev, story, "audit", texts[story], {k: sha(v) for k, v in files.items()}))
            self._save(story, "audit", files)
            for s in self.stories(ev):              # with the notes there, every core result comes out the same
                if s in texts:
                    c = self._core(s)
                    if canon(core_result(c["dossier"], texts[s], c["readings"], **c["judged"])) != canon(c["result"]):
                        self._pause("CORE_CHANGED")
            self._add("AUDITED", story=story, files={k: sha(v) for k, v in files.items()})

    # protection 3: criteria -----------------------------------------------------------------------------------

    def criterion(self, name: str, status: str, k: int | None = None, n: int | None = None) -> None:
        """One criterion's state. MET and NOT_MET only as D124's rule on k of n gives them. A state that is not
        in the list (PASS, READY, anything) stops the series; so does an auditor's limit that is not met."""
        with self._lock():
            self._ready()
            if status not in CRITERION or name not in CRITERIA:
                self._pause("STATUS_REFUSED")
            part, rule = CRITERIA[name]
            if status in ("MET", "NOT_MET"):
                counted = all(isinstance(x, int) and not isinstance(x, bool) for x in (k, n)) and 0 <= k <= n and n > 0
                if rule is None or not counted or rule(k, n) != (status == "MET"):
                    self._pause("STATUS_REFUSED")
            self._add("CRITERION", name=name, status=status, k=k, n=n)
            if part == "auditor" and status == "NOT_MET":
                self._pause("AUDITOR_LIMIT")

    def criteria(self, ev: list[dict]) -> dict[str, dict]:
        out = {c: {"status": "INSUFFICIENT" if c == "false_alarms" else "NOT_RUN", "k": None, "n": None} for c in CRITERIA}
        for e in ev:
            if e["event"] == "CRITERION" and e["data"]["name"] != "false_alarms":
                out[e["data"]["name"]] = {x: e["data"][x] for x in ("status", "k", "n")}
        return out

    # the log and the report -----------------------------------------------------------------------------------

    WORDS = frozenset((MODE, LABEL, "story", *SERIES, *STORY, *CRITERION, *PAUSES, *KINDS, *ENDS, *CRITERIA))

    def log(self, line: str) -> str:
        """The only line a run may print: numbers and the fixed words. Anything else stops the series."""
        if any(w not in self.WORDS and not re.fullmatch(r"\d{1,4}", w) for w in line.split()):
            with self._lock():
                self._pause("PRIVATE_IN_LOG")
        print(line)
        return line

    def report(self) -> dict:
        """Four separate parts and no overall mark (his condition 6). PRIVATE. Nothing in the core reads it."""
        ev = self.events()
        o, states, crit = self._opened(ev), self.stories(ev), self.criteria(ev)
        core = {s: self._core(s)["result"] for s in states if states[s] in ("FROZEN", "ASSESSED", "AUDITED")}
        first, notes = {}, {}
        for s in core:
            f = self.root / "stories" / s
            if (f / "assessment/1.json").exists():
                first[s] = json.loads((f / "assessment/1.json").read_text(encoding="utf-8"))["answer"]
            if (f / "audit/notes.json").exists():
                notes[s] = json.loads((f / "audit/notes.json").read_text(encoding="utf-8"))

        def count(xs) -> dict:
            xs = list(xs)
            return {x: xs.count(x) for x in sorted(set(xs))}
        pairs = [(first[s]["claims"][x["eid"]]["supported"], x["verdict"]) for s in first if s in notes for x in notes[s]]
        types = [(r["type"], first[s]["claims"][r["eid"]]["type"]) for s in first for r in core[s]["claims"]]
        return {
            "mode": MODE, "label": LABEL, "status": self.status(), "note": "no PASS of P1, no permission for a later stage",
            "technical": {"stories": count(states.values()), "started": sum(v != "WAITING" for v in states.values()),
                          "calls": sum(e["event"] == "CALL" for e in ev), "failed_calls": sum(e["event"] == "CALL_FAILED" for e in ev),
                          "pauses": [e["data"]["reason"] for e in ev if e["event"] == "PAUSED"],
                          "deferred": {e["data"]["story"]: e["data"]["why"] for e in ev if e["event"] == "DEFERRED"},
                          "dossiers_with_mechanical_problems": sorted(s for s in core if core[s]["mechanical"])},
            "research": {"steps": count(r["provisional_step"] for r in core.values()), "research": count(r["research"] for r in core.values()),
                         "types": count(c["type"] for r in core.values() for c in r["claims"]),
                         "levels": count(c["level"] for r in core.values() for c in r["claims"]),
                         "owner_supported": count(a["supported"] for x in first.values() for a in x["claims"].values()),
                         "owner_background_missing": count(x["important_background_missing"] for x in first.values()),
                         "types_same_as_owner": [sum(a == b for a, b in types), len(types)],
                         "picked_without_dossier": [s for s in o["picked"] if states[s] == "DEFERRED"],
                         "criteria": {c: v for c, v in crit.items() if CRITERIA[c][0] == "research"}},
            "auditor": {"verdicts": count(x["verdict"] for v in notes.values() for x in v),
                        "owner_and_auditor": count(f"{a} / {b}" for a, b in pairs),
                        "criteria": {c: v for c, v in crit.items() if CRITERIA[c][0] == "auditor"}},
            "insufficient": sorted([c for c, v in crit.items() if v["status"] in ("INSUFFICIENT", "NOT_RUN")]
                                   + ["semantic half of check D", "who is who", "the copy question", "new story by its meaning"]),
        }
