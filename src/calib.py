"""D81b (his answers 2026-11-19 and 2026-11-26): measure two checks against labelled real cases,
before any change to their prompts is accepted.

The final read (stage 4d): one case = one whole Short with every line (his answer), read from the
STORED final verdict of the receipts2 and factsheet evals (the one after the second checks, D76/D80;
his answer), so it needs no Claude call. A catch = the error's line AND kind match the label (his
answer); a line-only match is shown apart. Lines whose rule changed after the verdict (D94 speaker,
D90b time) and lines quoted as examples in a prompt (D85 item 6) are excluded from the numbers and
shown apart (his answers). Catches, misses and false alarms are counted separately, never one total
accuracy (D85 item 2).

The hook truth check (D17): one case = the chosen hook of every Short of the receipts2 and classfix
bases (his answer). An accepted hook leaves no mark and failed reads left none either, so the stored
data cannot tell "read and accepted" from "never read": the check is run again on the cases (his
answer; a Claude job, only with his yes, after the limit resets), and that fresh verdict is measured.

Cases and labels live in the private repository (nba/eval/calib/: articles). Labels are written by
hand after the limit resets, with the blind labelling of D85 item 4.

  python src/calib.py build      # the case lists (no Claude, no network)
  python src/calib.py hooks      # run the hook truth check on the hook cases (Claude; his yes)
  python src/calib.py measure    # compare verdicts with labels
  python src/calib.py titles OUT # B1: the title truth check on the 105 labelled titles, into the file OUT (Claude; his yes)
  python src/calib.py pairwise-form | pairwise-score | labels-check   # D124 P0, v2_step() below
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
EVAL = STATE / "nba" / "eval"
CALIB = EVAL / "calib"
FINAL_READ_EVALS = ("receipts2", "factsheet")   # his answer: the stored final verdicts
HOOK_BASES = ("receipts2", "classfix")          # his answer: every Short's chosen hook


def load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def final_read_cases(evals: Path = EVAL) -> list[dict]:
    """Every made Short of the chosen evals, with its lines and the stored final verdict."""
    out = []
    for label in FINAL_READ_EVALS:
        for f in sorted((evals / "results" / label).glob("*.json")):
            r = load(f, {})
            if not r.get("made"):
                continue
            sc = r.get("script") or {}
            out.append({"case": f"{label}/{r['id']}", "eval": label, "id": r["id"], "headline": r.get("headline", ""),
                        "lines": [sc.get("hook", "")] + list(sc.get("beats") or []),
                        "pictures": r.get("picture_choice") or [],
                        "verdict": [{"line": e.get("line"), "kind": e.get("kind", "")}
                                    for e in (r.get("final_read_full") or {}).get("errors") or [] if isinstance(e, dict)]})
    return out


def hook_cases(evals: Path = EVAL) -> list[dict]:
    """The chosen hook of every Short of the chosen bases, with where its sources are kept."""
    out = []
    for base in HOOK_BASES:
        for d in sorted(p for p in (evals / "base" / base).iterdir() if (p / "script.json").exists()):
            s = load(d / "script.json", {})
            hook = (s.get("hook") or {}).get("text", "")
            if hook:
                out.append({"case": f"{base}/{d.name}", "base": base, "id": d.name, "hook": hook,
                            "sources": f"base/{base}/{d.name}/sources.json"})
    return out


def score(cases: list[dict], verdicts: dict, labels: dict) -> dict:
    """Catches (line and kind), line-only matches, misses and false alarms, apart; excluded lines
    (rule changed after the verdict, a prompt's example) are left out of all of them and listed."""
    res = {"catch": [], "line_only": [], "miss": [], "false_alarm": [], "excluded": [], "unlabelled": []}
    for c in cases:
        lab = labels.get(c["case"])
        if lab is None:
            res["unlabelled"].append(c["case"])
            continue
        out = {(x["line"], x.get("why", "")) for x in lab.get("excluded") or []}
        skip = {line for line, _ in out}
        res["excluded"] += [(c["case"], line, why) for line, why in sorted(out, key=lambda t: (t[0], t[1]))]
        real = [(x["line"], x.get("kind", "")) for x in lab.get("errors") or [] if x["line"] not in skip]
        said = [(x["line"], x.get("kind", "")) for x in verdicts.get(c["case"], []) if x["line"] not in skip]
        used = set()
        for line, kind in real:
            if (line, kind) in said:
                res["catch"].append((c["case"], line, kind))
                used.add((line, kind))
            elif any(sl == line for sl, _ in said):
                res["line_only"].append((c["case"], line, kind))
                used |= {(sl, sk) for sl, sk in said if sl == line}
            else:
                res["miss"].append((c["case"], line, kind))
        res["false_alarm"] += [(c["case"], line, kind) for line, kind in said if (line, kind) not in used]
    return res


def report(name: str, res: dict) -> str:
    n = {k: len(v) for k, v in res.items()}
    lines = [f"## {name}", "",
             f"- catches (line and kind): {n['catch']}", f"- caught on the line, wrong kind: {n['line_only']}",
             f"- missed: {n['miss']}", f"- false alarms: {n['false_alarm']}",
             f"- excluded lines (rule changed / prompt example): {n['excluded']}", f"- not labelled yet: {n['unlabelled']}", ""]
    for k in ("miss", "false_alarm", "line_only", "excluded"):
        lines += [f"- {k}: {x}" for x in res[k]]
    return "\n".join(lines) + "\n"


def hook_flags(verdicts: dict) -> dict:
    """The check's verdict per hook case: "overstated" and "fixed" (overstated, then rewritten) both
    mean it flagged the hook; a call that could not be read (D83 marks it "overstated" with this
    reason) is no verdict at all and is left out of the measure."""
    out = {}
    for case, v in verdicts.items():
        if v.get("why") == "the truth check could not read it":
            continue
        out[case] = [{"line": 0, "kind": "OVERSTATED"}] if v.get("verdict") in ("overstated", "fixed") else []
    return out


def run_hooks(cases: list[dict]) -> dict:
    """The hook truth check, as the pipeline runs it, on every hook case (Claude)."""
    sys.path.insert(0, str(ROOT / "src"))
    import script                                      # noqa: E402  (the pipeline's own check)
    got, seen = {}, {}
    ask = script.ask_claude

    def keep(prompt, model="", where="script"):       # D103: the parts are kept to compare runs
        answer = ask(prompt, model, where)
        if prompt.startswith(script.HOOK_TRUTH[:60]):
            seen["answer"] = answer
        return answer
    script.ask_claude = keep
    try:
        for c in cases:
            hook, seen["answer"] = {"text": c["hook"]}, None
            verdict = script.check_hook_truth(hook, load(EVAL / c["sources"], []))
            got[c["case"]] = {"verdict": verdict, "why": hook.get("overstated", "") or hook.get("truth_fixed", ""),
                              "parts": (seen["answer"] or {}).get("parts") if isinstance(seen["answer"], dict) else None,
                              # D104 b (his answer 2026-12-01): the whole-line reading too, for the library
                              "whole": (seen["answer"] or {}).get("whole") if isinstance(seen["answer"], dict) else None}
    finally:
        script.ask_claude = ask
    return got


def run_titles(cases: list[dict], out: Path) -> dict:
    """B1: the title truth check as the pipeline runs it, one call a Short. Kept after every Short: a run that the
    Claude limit stops goes on where it stopped, and no Short once asked is asked again. Each title gets one state:
    "read" (a whole answer in the check's own form for this very title), "malformed" (Claude answered, but this title is
    missing or its form is broken) or "missing" (no usable answer came). Only "read" is a verdict: the check holds an
    unread title, which is right for a Short and would be a false catch here (his remark 2026-12-26). A Short whose
    answer never came ("missing": the call itself failed) is asked again by the next run; one that was answered, well or
    badly, never is. The file belongs to one question (prompt, form, model, cases, their sources): readings of another one are never
    mixed in. "held": what the pipeline itself would do with the title, read or not."""
    sys.path.insert(0, str(ROOT / "src"))
    import script                                      # noqa: E402  (the pipeline's own check)
    asked = hashlib.sha256(json.dumps([script.TITLE_TRUTH, getattr(script, "TITLE_TRUTH_SCHEMA", None),
                                       script.CLAUDE_MODEL, cases, [load(EVAL / f, []) for f in sorted({c["sources"] for c in cases})]],
                                      sort_keys=True).encode()).hexdigest()[:16]
    got, shorts, ask, seen = load(out, None) if out.exists() else {"_asked": asked}, {}, script.ask_claude, {}
    if not isinstance(got, dict) or got.get("_asked") != asked:
        raise RuntimeError(f"{out.name}: unreadable, or read with another prompt, form or model; nothing is asked")
    for c in cases:
        shorts.setdefault(c["short"], []).append(c)

    def keep(prompt, model="", where="script"):
        try:
            seen["answer"] = ask(prompt, model, where)
        except ValueError:                 # Claude's words came, and were no JSON: answered, and broken. (When the
            seen["answer"] = "not JSON" if seen["came"] else None      # program's own envelope is broken, nothing came.)
            raise
        return seen["answer"]

    def once(*a, **k):
        text = ask_once(*a, **k)
        seen["came"] = True
        return text
    ask_once, script._ask_once, script.ask_claude = script._ask_once, once, keep
    try:
        for c in cases:                    # before any question: without its sources a title would be a false catch
            if not load(EVAL / c["sources"], []):
                raise RuntimeError("a case has no sources; nothing is asked")
        for cs in shorts.values():
            if all(got.get(c["case"], {}).get("state", "missing") != "missing" for c in cs):
                continue
            seen["came"], seen["answer"], titles = False, None, [{"title": c["title"]} for c in cs]
            sources = load(EVAL / cs[0]["sources"], [])
            try:
                script.check_title_truth(titles, sources)
            except script.UsageLimit:
                raise
            except Exception:                  # noqa: BLE001  (today's check cannot take every answer, {"overstated": 5}: answered, and
                if seen["answer"] is None:     # broken; the run goes on, and does not ask it again for ever)
                    raise
            for n, (c, t) in enumerate(zip(cs, titles), 1):
                state = title_state(script, seen["answer"], n)
                got[c["case"]] = {"state": state, "why": t.get("overstated", ""),
                                  "verdict": ("overstated" if t.get("overstated") else "ok") if state == "read" else None,
                                  "held": bool(t.get("overstated")),
                                  "loose": state == "read" and loose_gap(script, c["title"], seen["answer"], n),
                                  **(title_grounds(script, c["title"], seen["answer"], n) if state == "read" else {})}
            got[cs[0]["case"]]["answer"] = seen["answer"]
            part = out.with_suffix(".part")                      # whole or not at all: a cut write loses no reading
            part.write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
            part.replace(out)
    finally:
        script.ask_claude, script._ask_once = ask, ask_once
    return got


def title_state(script, answer, n: int) -> str:
    """Was title n read? Asked of the answer itself, never of the verdict. Two forms: today's check on main
    ({"overstated": [numbers], "why": ...}: one answer for all titles) and the new one (TITLE_TRUTH_SCHEMA: one entry a title)."""
    if answer is None:
        return "missing"
    if not isinstance(answer, dict):
        return "malformed"
    if not hasattr(script, "TITLE_TRUTH_SCHEMA"):
        bad = answer.get("overstated")
        good = isinstance(bad, list) and all(type(x) is int or (isinstance(x, str) and x.strip().isdigit()) for x in bad)
        return "read" if good else "malformed"
    return "malformed" if script.title_claims(answer, n) is None else "read"


def loose_gap(script, title: str, answer, n: int) -> bool:
    """Claude saw a gap but named no words of the title for it. By his rule (2026-12-26) that is no fault; counted
    apart, so that the same answers also show what holding such a title would have done, with no second reading."""
    if not hasattr(script, "title_claims"):
        return False
    return any(c["gap"] != "none" and not script.quote_in_sources(c["title_words"], [{"text": title}])
               for c in script.title_claims(answer, n) or [])


def title_grounds(script, title: str, answer, n: int) -> dict:
    """On what the verdict stands (the new form only). "quote_only": held although Claude saw no gap, only because its sentence is
    in no source: Claude miscopied, a catch by luck or a false alarm of another kind. "thin": a claim called shown rests on fewer
    than five words of a source, which prove little ("the" is in every article). Counted, no verdict changes by it."""
    if not hasattr(script, "title_claims"):
        return {}
    claims = script.title_claims(answer, n) or []
    gap = any(c["gap"] != "none" and script.quote_in_sources(c["title_words"], [{"text": title}]) for c in claims)
    return {"quote_only": not gap, "thin": any(c["gap"] == "none" and len(script._norm(c["quote"]).split()) < 5 for c in claims)}


def title_numbers(got: dict, labels: dict) -> dict:
    """Two views of one pass. The CHECK: caught and missed of the overstated titles, false alarms of the true ones; an unread title
    is in none of them. The PIPELINE: "true_held" and "false_passed", unread titles too, because an unread title is held there and a
    true title pays for it. Then on what the verdicts stand: quote_only and thin (title_grounds), and titles that passed though
    Claude saw a gap it named no title words for (loose_gap)."""
    n = dict.fromkeys(("caught", "missed", "false_alarms", "true", "not_read", "true_held", "false_passed", "caught_quote_only",
                       "false_quote_only", "passed_thin", "missed_loose", "true_loose"), 0)
    for case, label in labels.items():
        v = got.get(case)
        if v and v.get("state", "missing") != "missing":
            n["true_held"] += bool(v.get("held")) and not label["errors"]
            n["false_passed"] += not v.get("held") and bool(label["errors"])
        if not v or v.get("state") != "read":
            n["not_read"] += 1
            continue
        if v.get("quote_only") and v["verdict"] == "overstated":
            n["caught_quote_only" if label["errors"] else "false_quote_only"] += 1
        n["passed_thin"] += bool(v.get("thin")) and v["verdict"] == "ok"
        if v.get("loose") and v["verdict"] == "ok":
            n["missed_loose" if label["errors"] else "true_loose"] += 1
        if label["errors"]:
            n["caught" if v["verdict"] == "overstated" else "missed"] += 1
        else:
            n["true"] += 1
            n["false_alarms"] += v["verdict"] == "overstated"
    return n


def titles_step(out: Path) -> int:
    """One pass, for a PUBLIC log: only counts and the kind of an error are printed, never a title, a source sentence or
    an error's own text. 0 = the pass went to its end; 3 = the Claude limit, go on later; 1 = anything else."""
    cases, labels = load(CALIB / "title_cases.json", []), load(CALIB / "title_labels.json", {})
    if not cases or len({c["case"] for c in cases}) != len(cases) or {c["case"] for c in cases} != set(labels):
        print("STOPPED: the cases and the labels do not match; nothing was asked", file=sys.stderr)
        return 1
    code = 0
    try:
        run_titles(cases, out)
    except (Exception, SystemExit) as exc:             # noqa: BLE001  (its text may hold private words: only its kind)
        code = 3 if type(exc).__name__ == "UsageLimit" else 1
        print(f"STOPPED: {type(exc).__name__}; what was read is kept", file=sys.stderr)
    got = load(out, None) if out.exists() else {}
    if not isinstance(got, dict):
        return 1
    n = {s: sum(got.get(c["case"], {}).get("state") == s for c in cases) for s in ("read", "malformed", "missing")}
    n["not asked"] = len(cases) - sum(n.values())
    print(f"{out.stem}: " + ", ".join(f"{k} {v}" for k, v in n.items()), file=sys.stderr)
    out.with_suffix(".numbers.json").write_text(json.dumps(title_numbers(got, labels)), encoding="utf-8")
    return code


PASSES = ("new_1", "today_1", "new_2", "today_2")


def titles_whole(folder: Path) -> int:
    """The last step of the measurement: green only when all four passes hold an answer for every title."""
    cases = load(CALIB / "title_cases.json", [])
    whole = bool(cases)
    for name in PASSES:
        got = load(folder / f"{name}.json", {})
        left = sum(got.get(c["case"], {}).get("state", "missing") == "missing" for c in cases)
        whole = whole and not left
        print(f"{name}: without an answer {left} of {len(cases)}", file=sys.stderr)
    return 0 if whole else 1


def titles_report(folder: Path) -> dict:
    """The four passes side by side, for the private branch: each pass's numbers, the titles on which the two passes of ONE check
    differ (what differs there is the check's own unsteadiness, so a smaller difference between the two checks says nothing), and
    in how many of its two passes each check caught every overstated title and held every true one."""
    labels = load(CALIB / "title_labels.json", {})
    got = {name: load(folder / f"{name}.json", {}) for name in PASSES}
    out = {"numbers": {name: title_numbers(g, labels) for name, g in got.items()}}
    for check in ("new", "today"):
        one, two = got[f"{check}_1"], got[f"{check}_2"]
        says = {c: [g.get(c, {}).get("verdict") for g in (one, two)] for c in labels}
        out[check] = {"differ": sorted(c for c, (a, b) in says.items() if a != b),
                      "caught": {c: v.count("overstated") for c, v in says.items() if labels[c]["errors"]},
                      "false_alarms": {c: v.count("overstated") for c, v in says.items() if not labels[c]["errors"] and "overstated" in v}}
    return out


def quiet(step, *args) -> int:
    """For a PUBLIC log: whatever goes wrong, only the kind of the error is said (a traceback can hold a title)."""
    try:
        return step(*args)
    except Exception as exc:                           # noqa: BLE001
        print(f"STOPPED: {type(exc).__name__}", file=sys.stderr)
        return 1


def quote_sheet(got: dict, cases: list[dict]) -> tuple[list[dict], dict]:
    """Does the sentence really carry the claim? The code cannot say (his remark 2026-12-26), so it is judged apart: every
    claim that passed as shown, with its sentence and what stands around it, in a mixed but fixed order, WITHOUT the
    title, the verdict or the label (the key is a second file). "signs" are hints for the reader, never a verdict."""
    sys.path.insert(0, str(ROOT / "src"))
    import compliance                                  # noqa: E402
    import script                                      # noqa: E402
    rows, by_short = [], {}
    for c in cases:
        by_short.setdefault(c["short"], []).append(c)
    for cs in by_short.values():
        answer, sources = got.get(cs[0]["case"], {}).get("answer"), load(EVAL / cs[0]["sources"], [])
        for n, c in enumerate(cs, 1):
            for k, x in enumerate(script.title_claims(answer, n) or []):
                if x["gap"] != "none" or not script.quote_in_sources(x["quote"], sources):
                    continue
                words, around = script._norm(x["quote"]).split(), ""
                for s in sources:
                    text = " ".join((s.get("text") or "").split())
                    at = text.lower().find(" ".join(x["quote"].split()).lower()[:40])
                    if at >= 0:
                        around = text[max(0, at - 300):at + len(x["quote"]) + 300]
                        break
                signs = (["short quote"] if len(words) < 5 else []) \
                    + [f"number not in it: {v}" for v in sorted(script.numbers(x["claim"]) - script.numbers(x["quote"]))] \
                    + [f"name not in it: {v}" for v in sorted(compliance.names_in(x["claim"]) - compliance.names_in(x["quote"]))]
                uid = hashlib.sha256(f"{c['case']}|{k}".encode()).hexdigest()[:10]
                rows.append(({"id": uid, "claim": x["claim"], "quote": x["quote"], "around": around, "signs": signs, "supports": ""}, c["case"]))
    rows.sort(key=lambda r: r[0]["id"])
    return [r[0] for r in rows], {r[0]["id"]: r[1] for r in rows}


V2_STEPS = ("pairwise-form", "pairwise-score", "labels-check")


def v2_step(step: str, args: list[str]) -> str | None:
    """D124 P0 (his answers 2026-12-15): the v2 evaluation's offline steps, all on files the caller
    names (the private repository's nba/v2/p0/...); none calls a model or the network.
      pairwise-form  <pairs.json> <out folder>        the blind form (form.md + sheet.json)
      pairwise-score <pairs.json> <sheet.json> <side> wins/ties/losses, share, Wilson 95%, flips
      labels-check   <label file> ...                 filled / empty / wrong label values
    Returns an error text, or None when done."""
    import pairwise
    if step == "pairwise-form" and len(args) == 2:
        text, sheet = pairwise.form(load(Path(args[0]), []))
        out = Path(args[1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "form.md").write_text(text, encoding="utf-8")
        (out / "sheet.json").write_text(json.dumps(sheet, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"[+] {len(sheet)} items to judge: {out / 'form.md'}")
        return None
    if step == "pairwise-score" and len(args) == 3:
        res = pairwise.score(load(Path(args[0]), []), pairwise.read_sheet(load(Path(args[1]), {})), args[2])
        print(json.dumps({k: v for k, v in res.items() if k != "pairs"}, indent=1))
        return None
    if step == "labels-check" and args:
        for a in args:
            print(a, json.dumps(pairwise.check_labels(load(Path(a), None))))
        return None
    return ("usage: python src/calib.py pairwise-form <pairs.json> <out folder> | "
            "pairwise-score <pairs.json> <sheet.json> <side> | labels-check <file>...")


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step in V2_STEPS:          # D124 P0: before anything else, so the three steps above stay as they were
        sys.exit(v2_step(step, sys.argv[2:]))
    CALIB.mkdir(parents=True, exist_ok=True)
    if step == "build":
        (CALIB / "final_read_cases.json").write_text(json.dumps(final_read_cases(), indent=1, ensure_ascii=False), encoding="utf-8")
        (CALIB / "hook_cases.json").write_text(json.dumps(hook_cases(), indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"[+] {len(final_read_cases())} final read cases, {len(hook_cases())} hook cases")
    elif step == "hooks":
        cases = load(CALIB / "hook_cases.json", [])
        (CALIB / "hook_verdicts.json").write_text(json.dumps(run_hooks(cases), indent=1, ensure_ascii=False), encoding="utf-8")
    elif step == "titles" and len(sys.argv) == 3:
        sys.exit(quiet(titles_step, Path(sys.argv[2]).resolve()))
    elif step == "titles-whole" and len(sys.argv) == 3:
        sys.exit(quiet(titles_whole, Path(sys.argv[2])))
    elif step == "titles-report" and len(sys.argv) == 3:
        folder = Path(sys.argv[2])
        sys.exit(quiet(lambda: (folder / "report.json").write_text(json.dumps(titles_report(folder), indent=1), encoding="utf-8") and 0))
    elif step == "title-quotes" and len(sys.argv) == 4:
        sheet, key = quote_sheet(load(Path(sys.argv[2]), {}), load(CALIB / "title_cases.json", []))
        Path(sys.argv[3]).write_text(json.dumps(sheet, indent=1, ensure_ascii=False), encoding="utf-8")
        Path(sys.argv[3]).with_suffix(".key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    elif step == "measure":
        fr = load(CALIB / "final_read_cases.json", [])
        text = report("final read", score(fr, {c["case"]: c["verdict"] for c in fr}, load(CALIB / "final_read_labels.json", {})))
        hk = load(CALIB / "hook_cases.json", [])
        hv = hook_flags(load(CALIB / "hook_verdicts.json", {}))
        text += report("hook truth", score([c for c in hk if c["case"] in hv], hv, load(CALIB / "hook_labels.json", {})))
        (CALIB / "report.md").write_text(text, encoding="utf-8")
        print(text)
    else:
        sys.exit("usage: python src/calib.py build | hooks | titles OUT | titles-whole FOLDER | titles-report FOLDER | title-quotes READING SHEET | measure")


if __name__ == "__main__":
    main()
