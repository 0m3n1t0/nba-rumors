"""D138, only on the branch runner-test/d138-titles: is it KNOWN how many times Claude was asked, and is every answer kept?
Asks nobody anything. Two records that do not know of each other are held against each other: calls.json, written BEFORE every start of
the claude program, and claude_usage.jsonl, written by the pipeline's own code AFTER every call that came back in order. A start with
no such line is a call that did not end well: then nothing is cleared up here, the mark stays and the owner decides.
  python scripts/d138_count.py mark label|system   # out/open.json: what the counts are before Claude is asked
  python scripts/d138_count.py check               # 0 only when everything since the mark is accounted for
  python scripts/d138_count.py begin               # what an earlier run left: no answer without its counted call"""
import json
import os
import sys
from pathlib import Path

OUT = Path("out")
SHORTS = 35
PASSES = {"label": ("label_A", "label_B"), "system": ("new_1", "new_2", "old_2")}
MOST = {"label": 70, "system": 105}
REFUSED = "refused by the limit"
USAGE = (Path("data/claude_usage.jsonl"), Path("old/data/claude_usage.jsonl"))


class Unknown(Exception):
    """Its text goes to a public log: only counts and names of passes."""


def read(name: str) -> dict:
    """{} when the file is not there; a file that cannot be read is never taken for an empty one."""
    p = OUT / f"{name}.json"
    if not p.exists():
        return {}
    try:
        got = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Unknown(f"{name}: unreadable") from None
    if not isinstance(got, dict):
        raise Unknown(f"{name}: unreadable")
    return got


def now() -> dict:
    calls = read("calls")
    if any(type(v) is not int or v < 0 for v in calls.values()) or set(calls) - {REFUSED, *PASSES["label"], *PASSES["system"]}:
        raise Unknown("calls: not a count")
    lines = 0
    for f in USAGE:
        for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else ():
            try:
                lines += isinstance(json.loads(line), dict)
            except ValueError:
                raise Unknown("the record of the finished calls is unreadable") from None
    passes = {p: read(p) for ps in PASSES.values() for p in ps}
    if any(got and not isinstance(got.get("shorts"), dict) for got in passes.values()):
        raise Unknown("a pass is unreadable")
    return {"calls": calls, "finished": lines, "answered": {p: len(got.get("shorts", {})) for p, got in passes.items()},
            "lost": {p: got.get("lost", 0) for p, got in passes.items()}}


def begin() -> None:
    n = now()
    for p, k in n["answered"].items():
        if k > n["calls"].get(p, 0):
            raise Unknown(f"{p}: {k} answers, {n['calls'].get(p, 0)} counted calls")


def mark(phase: str) -> None:
    begin()
    if (OUT / "open.json").exists():
        raise Unknown("already open")
    run = "-".join(os.environ.get(k, "?") for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"))
    (OUT / "open.json").write_text(json.dumps({"phase": phase, "run": run, "before": now()}, indent=1), encoding="utf-8")


def check() -> None:
    was = read("open")
    if was.get("phase") not in PASSES or not isinstance(was.get("before"), dict):
        raise Unknown("no mark to clear")
    a, b, mine = was["before"], now(), PASSES[was["phase"]]
    asked = {p: b["calls"].get(p, 0) - a["calls"].get(p, 0) for p in {*a["calls"], *b["calls"]}}
    if asked.pop(REFUSED, 0):
        raise Unknown("a call was refused by the limit")
    if any(n for p, n in asked.items() if p not in mine):
        raise Unknown("a pass of the other part was counted")
    for p in mine:
        if b["answered"][p] != SHORTS:
            raise Unknown(f"{p}: {b['answered'][p]} of {SHORTS} answers kept")
        if b["lost"][p] != a["lost"][p]:
            raise Unknown(f"{p}: a call gave no answer")
        if asked.get(p, 0) < b["answered"][p] - a["answered"][p]:
            raise Unknown(f"{p}: more answers than counted calls")
    if sum(b["calls"].get(p, 0) for p in mine) > MOST[was["phase"]]:
        raise Unknown("more calls than approved")
    if sum(asked.values()) != b["finished"] - a["finished"]:
        raise Unknown(f"{sum(asked.values())} calls started, {b['finished'] - a['finished']} ended in order")
    print(f"accounted for: {sum(asked.values())} calls")


def main(argv: list[str]) -> int:
    try:
        if argv in (["mark", "label"], ["mark", "system"]):
            mark(argv[1])
        elif argv == ["check"]:
            check()
        elif argv == ["begin"]:
            begin()
        else:
            raise Unknown("mark label, mark system, check or begin")
    except Unknown as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:                           # noqa: BLE001  (a public log: only the kind)
        print(f"STOPPED: {type(exc).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
