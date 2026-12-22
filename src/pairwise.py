"""D124 P0 (design 5.3 and 10.1; decisions 7, 9, 10, 18; his answers 2026-12-15): blind pairwise
comparison of two versions of the same story, for the v2 evaluation. Nothing here is part of a
production run: no stage imports it, and no function in it calls a model by itself (the judge
needs an `ask` given by the caller; his rule 2026-12-15: the real judge does not run yet).

One pair = two versions of one story, "x" and "y", each {"side": who made it (e.g. "v1", "v2"),
"text": what is judged, "gate_fail": optional reason it failed a gate}. Each pair is shown twice,
A-B and B-A (decision 9). The judge (a person or a model) answers A, B or tie per dimension and
never sees "side".

Aggregation (RUBRIC.md, his answers 2026-12-15):
  - a version wins a dimension only when both orders name it; differing orders = a tie and a flip
  - pair winner: more wins on the five creative dimensions (equal weight, decision 18); a tie
    there -> evidence, then promise; still level -> a tie
  - a version that failed a gate loses the pair (decision 9, 18)
  - ties are counted apart and left out of the win share (his answer 6b)
  - uncertainty: Wilson 95% interval of the win share (his answer 6a)
  - flip rate = flipped verdicts / all verdicts; acceptance <= 15% (decision 10)
  - win share criterion 60% (decision 10: an initial criterion, re-evaluated in Shadow)
"""
from __future__ import annotations

import json
import math
import re

CREATIVE = ("curiosity", "emotion", "specificity", "originality", "identity")
TIE_BREAK = ("evidence", "promise")
DIMENSIONS = CREATIVE + TIE_BREAK
ANSWERS = ("A", "B", "tie")
# D124 P0 (his answer 2026-12-15): on evidence and promise only, a person may answer "unsure" when
# the Story Card is not enough to judge (never a guess). It is no win, no loss and no flip, and it
# is left out of the flip rate's count of verdicts; the five creative dimensions, the win share,
# the Wilson interval and the 60% criterion are computed as before.
UNSURE = "unsure"
UNSURE_DIMS = TIE_BREAK


def answers_for(dim: str) -> tuple[str, ...]:
    return ANSWERS + (UNSURE,) if dim in UNSURE_DIMS else ANSWERS
WIN_SHARE = 0.60      # decision 10 (his clarification: an initial criterion)
FLIP_MAX = 0.15       # decision 10
Z95 = 1.959964        # Wilson 95% (his answer 6a)

JUDGE_PROMPT = """You compare two versions, A and B, of the same NBA story for a YouTube Shorts channel
about intrigue, beef, conflict, hype and scandal (smart, respectful, never invented). Aggressive
clickbait is welcome when the evidence carries it; never reward a claim only because it is louder.

For EACH dimension answer exactly "A", "B" or "tie", with one short sentence quoting the words
that decided it:
- curiosity: which makes a viewer need to keep watching?
- emotion: which carries more conflict, tension or surprise?
- specificity: which is clear in 3 seconds, with a name and a concrete detail?
- originality: which tells the viewer something the source article did not?
- identity: which fits intrigue, beef and scandal, smart and respectful?
- evidence: which claim rests on stronger corroboration in the sources?
- promise: which delivers what it promises more fully, and sooner?

Answer ONLY with JSON:
{"curiosity": {"answer": "A", "why": "..."}, "emotion": {...}, "specificity": {...},
 "originality": {...}, "identity": {...}, "evidence": {...}, "promise": {...}}

SOURCES:
SOURCES_TEXT

VERSION A:
A_TEXT

VERSION B:
B_TEXT
"""


def presentations(pairs: list[dict]) -> list[dict]:
    """Every pair twice: first the A-B round in the file's order, then the B-A round (no randomness,
    his rule 7). The key (which version is A) stays out of what the judge sees."""
    shown = []
    for order in ("xy", "yx"):
        for p in pairs:
            a, b = (p["x"], p["y"]) if order == "xy" else (p["y"], p["x"])
            shown.append({"id": f"{p['id']}#{order}", "pair": p["id"], "order": order,
                          "a": a["text"], "b": b["text"], "sources": p.get("sources", "")})
    return shown


def judge_prompt(shown: dict) -> str:
    return (JUDGE_PROMPT.replace("SOURCES_TEXT", str(shown.get("sources") or "(none given)"))
            .replace("A_TEXT", shown["a"]).replace("B_TEXT", shown["b"]))


def parse_judge(raw: str) -> dict | None:
    """The judge's JSON -> {dimension: "A"/"B"/"tie"}; None when any dimension is missing or not one
    of the three answers (an unreadable verdict is never guessed)."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    out = {}
    for d in DIMENSIONS:
        v = data.get(d)
        ans = v.get("answer") if isinstance(v, dict) else v
        if ans not in ANSWERS:
            return None
        out[d] = ans
    return out


def judge(shown_list: list[dict], ask) -> dict:
    """Runs `ask(prompt) -> raw text` on every presentation. `ask` is the caller's: this module never
    reaches a model on its own. Returns {presentation id: verdict or None}."""
    return {s["id"]: parse_judge(ask(judge_prompt(s))) for s in shown_list}


def _to_side(answer: str, order: str) -> str:
    """A/B/tie of one presentation -> x/y/tie of the pair (unsure stays unsure)."""
    if answer in ("tie", UNSURE):
        return answer
    return {"xy": {"A": "x", "B": "y"}, "yx": {"A": "y", "B": "x"}}[order][answer]


def pair_result(pair: dict, v_xy: dict | None, v_yx: dict | None) -> dict:
    """One pair's outcome from its two verdicts."""
    fails = {k: bool(pair[k].get("gate_fail")) for k in ("x", "y")}
    if fails["x"] != fails["y"]:
        return {"winner": "y" if fails["x"] else "x", "by": "gate", "dims": {}, "flips": 0, "verdicts": 0}
    if v_xy is None or v_yx is None:
        return {"winner": None, "by": "unreadable", "dims": {}, "flips": 0, "verdicts": 0}
    dims, flips, judged = {}, 0, 0
    for d in DIMENSIONS:
        one, two = _to_side(v_xy[d], "xy"), _to_side(v_yx[d], "yx")
        if UNSURE in (one, two):      # either order unsure: no side, no flip, not a judged verdict
            dims[d] = UNSURE
            continue
        judged += 1
        if one != two:
            flips += 1
            dims[d] = "tie"
        else:
            dims[d] = one
    wins = {s: sum(dims[d] == s for d in CREATIVE) for s in ("x", "y")}
    if wins["x"] != wins["y"]:
        return {"winner": max(wins, key=wins.get), "by": "creative", "dims": dims, "flips": flips,
                "verdicts": judged}
    for d in TIE_BREAK:
        if dims[d] in ("x", "y"):
            return {"winner": dims[d], "by": d, "dims": dims, "flips": flips, "verdicts": judged}
    return {"winner": "tie", "by": "level", "dims": dims, "flips": flips, "verdicts": judged}


def wilson(wins: int, n: int, z: float = Z95) -> tuple[float, float] | None:
    if n <= 0:
        return None
    p = wins / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(max(0.0, mid - half), 4), round(min(1.0, mid + half), 4))


def score(pairs: list[dict], verdicts: dict, side: str) -> dict:
    """Wins, ties and losses of `side` (e.g. "v2"), its win share without ties (his answer 6b), the
    Wilson 95% interval (6a), the sample size, and the position-flip rate."""
    res = {"wins": 0, "losses": 0, "ties": 0, "unreadable": 0, "flips": 0, "verdicts": 0, "pairs": {},
           "unsure": {d: 0 for d in UNSURE_DIMS}}     # "unsure" answers per dimension (his answer)
    for p in pairs:
        for order in ("xy", "yx"):
            v = verdicts.get(f"{p['id']}#{order}") or {}
            for d in UNSURE_DIMS:
                res["unsure"][d] += v.get(d) == UNSURE
        r = pair_result(p, verdicts.get(f"{p['id']}#xy"), verdicts.get(f"{p['id']}#yx"))
        res["pairs"][p["id"]] = r
        res["flips"] += r["flips"]
        res["verdicts"] += r["verdicts"]
        if r["winner"] is None:
            res["unreadable"] += 1
        elif r["winner"] == "tie":
            res["ties"] += 1
        elif p[r["winner"]]["side"] == side:
            res["wins"] += 1
        else:
            res["losses"] += 1
    n = res["wins"] + res["losses"]
    res["n"] = n
    res["win_share"] = round(res["wins"] / n, 4) if n else None
    res["interval95"] = wilson(res["wins"], n)
    res["meets_60"] = res["win_share"] is not None and res["win_share"] >= WIN_SHARE
    res["flip_rate"] = round(res["flips"] / res["verdicts"], 4) if res["verdicts"] else None
    res["flip_ok"] = res["flip_rate"] is not None and res["flip_rate"] <= FLIP_MAX
    return res


def agreement(one: dict, two: dict) -> dict:
    """How often two judges' scored pairs name the same winner (decision 10: >= 70% with his own
    blind labels). Pairs either judge could not read are left out and counted."""
    same = total = 0
    left_out = 0
    for pid, r in one["pairs"].items():
        o = two["pairs"].get(pid)
        if not o or r["winner"] is None or o["winner"] is None:
            left_out += 1
            continue
        total += 1
        same += r["winner"] == o["winner"]
    return {"agree": same, "n": total, "share": round(same / total, 4) if total else None,
            "left_out": left_out}


def form(pairs: list[dict]) -> tuple[str, dict]:
    """The blind form for a person: a Markdown page with every presentation, and an empty answer
    sheet {presentation id: {dimension: null}} to fill with "A", "B" or "tie" ("unsure" too on
    evidence and promise). The sides are not in
    it; the caller keeps the pairs file (the key) apart, in the private repository."""
    shown = presentations(pairs)
    # D124 P0 (his answer 2026-12-15, Story Card): a pair's optional "context" is the same for both
    # versions, so it is printed ONCE, after the items, and both orders of the pair point to it;
    # a pair without context gives the form exactly as before
    cards = {p["id"]: str(p["context"]).strip() for p in pairs if str(p.get("context") or "").strip()}
    lines = ["# Blind comparison", "",
             "For each item answer A, B or tie on every dimension, in the answer sheet. On evidence and "
             "promise only, answer unsure when what you have is not enough to judge (never a guess).", ""]
    for s in shown:
        lines += [f"## {s['id']}", ""]
        if s["pair"] in cards:
            lines += [f"Story card: {s['pair']} (below)", ""]
        lines += ["**A:** " + s["a"], "", "**B:** " + s["b"], ""]
    if cards:
        lines += ["# Story cards", ""]
        for pid in [p["id"] for p in pairs if p["id"] in cards]:
            lines += [f"## Story card {pid}", "", cards[pid], ""]
    sheet = {s["id"]: {d: None for d in DIMENSIONS} for s in shown}
    return "\n".join(lines), sheet


def read_sheet(sheet: dict) -> dict:
    """A filled answer sheet -> verdicts; an item with any empty or wrong answer stays None
    ("unsure" is right only on evidence and promise). A sheet filled before "unsure" existed is
    read exactly as before."""
    out = {}
    for pid, row in sheet.items():
        ok = isinstance(row, dict) and all(row.get(d) in answers_for(d) for d in DIMENSIONS)
        out[pid] = {d: row[d] for d in DIMENSIONS} if ok else None
    return out


LABEL_VALUES = {   # the approved design's verdict words (3.1, 2.7, 5.3; decision 14)
    "v2_verdict": {"SUPPORTS", "PARTIAL", "STRETCHED", "CONTEXT_CHANGED", "ATTRIBUTION_ONLY", "NOT_SUPPORTED"},
    "origin": {"ORIGINAL", "DERIVED", "SYNDICATED", "UNKNOWN"},
    "expected_winner": {"a", "b", "tie"},
    "include": {True, False},
}


def check_labels(data) -> dict:
    """Walks a label file: every field named in LABEL_VALUES must be empty (still to label) or one
    of its allowed words. Returns {"filled", "empty", "bad": [paths]}."""
    res = {"filled": 0, "empty": 0, "bad": []}

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in LABEL_VALUES:
                    if v is None:
                        res["empty"] += 1
                    elif isinstance(v, (str, bool)) and v in LABEL_VALUES[k]:
                        res["filled"] += 1
                    else:
                        res["bad"].append(f"{path}/{k}")
                else:
                    walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(data, "")
    return res
