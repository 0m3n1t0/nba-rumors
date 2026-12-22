"""D124 P1, preparation only (his answer 2026-12-22, question 3; docs/P1_IDENTITY_AND_QUOTES.md): what
exactly differs between a quoted sentence and the source it is said to come from.

The 0.85 match (final_read.EVIDENCE_MATCH) only finds the place: it counts how many words of the QUOTE are
in the source, so a dropped "not" still scores 1.00. This module shows EVERY difference, and the part of
the sentence the quote left out. It never says whether a difference matters: that is the auditor's (AI).
The hints below are word lists, so they can never be complete: they decide nothing, they are not shown to the
auditor, and a difference without a hint needs an answer exactly like one with a hint.
"""
from __future__ import annotations

import re
import unicodedata

TOKEN = re.compile(r"\w+(?:[.'’,]\w+)*|[^\w\s]", re.UNICODE)
SAME_SIGN = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
WORD, SIGN, CASE = 10, 3, 1          # alignment costs: a word, a punctuation mark, only a capital letter

HINTS = {
    "NEGATION": "no not never none nor neither nobody nothing nowhere without cannot".split(),
    "MODALITY": "may might could can would should will shall must likely unlikely possibly probably perhaps maybe "
                "expected if unless".split(),
    "ATTRIBUTION": "said says told according per report reports reported reportedly source sources claims claimed "
                   "via cited".split(),
    "DATE": "january february march april may june july august september october november december monday tuesday "
            "wednesday thursday friday saturday sunday".split(),
    "TIME": "today yesterday tomorrow tonight now then last next ago before after since until year years month months week "
            "weeks day days season summer winter spring fall quarter minute minutes hour hours".split(),
    "NUMBER": "one two three four five six seven eight nine ten hundred thousand million billion half double twice "
              "first second third".split(),
}


def tokens(text: str) -> list[tuple[str, int, int]]:
    """(token, start, end); the same sign in another typographic form, and spaces, make no difference."""
    return [(unicodedata.normalize("NFKC", m.group()).translate(SAME_SIGN), m.start(), m.end())
            for m in TOKEN.finditer(text or "")]


def _is_word(t: str) -> bool:
    return any(c.isalnum() for c in t)


def _cost(t: str) -> int:
    return WORD if _is_word(t) else SIGN


def _swap(a: str, b: str) -> int:
    if a == b:
        return 0
    if a.casefold() == b.casefold():
        return CASE
    return max(_cost(a), _cost(b)) if _is_word(a) == _is_word(b) else _cost(a) + _cost(b)


def _align(q: list[str], s: list[str]) -> tuple[list[tuple[int | None, int | None]], int]:
    """The cheapest alignment of the whole quote with any stretch of the source, the earliest of equals, and
    how many stretches are equally good (ends side by side are one stretch). Pairs (quote index, source index); None = missing on that side."""
    prev = [0] * (len(s) + 1)
    rows = [prev]
    for a in q:
        cur = [prev[0] + _cost(a)]
        for j, b in enumerate(s, 1):
            cur.append(min(prev[j - 1] + _swap(a, b), prev[j] + _cost(a), cur[j - 1] + _cost(b)))
        rows.append(cur)
        prev = cur
    low = min(prev)
    j = prev.index(low)
    i, out = len(q), []
    while i:
        here = rows[i][j]
        if j and here == rows[i - 1][j - 1] + _swap(q[i - 1], s[j - 1]):
            i, j = i - 1, j - 1
            out.append((i, j))
        elif here == rows[i - 1][j] + _cost(q[i - 1]):
            i -= 1
            out.append((i, None))
        else:
            j -= 1
            out.append((None, j))
    return out[::-1], sum(c == low and not (k and prev[k - 1] == low) for k, c in enumerate(prev))


def hints(*parts: str) -> list[str]:
    """What the words of a difference look like, for the reader of a note only (see the module's head)."""
    toks = [t for p in parts for t, _, _ in tokens(p)]
    low = {t.casefold() for t in toks}
    found = {k for k, words in HINTS.items() if low & set(words)}
    if any(t.endswith("n't") for t in low):
        found.add("NEGATION")
    if any(c.isdigit() for t in toks for c in t):
        found.add("NUMBER")
    if any(re.fullmatch(r"(?:19|20)\d\d", t) for t in toks):
        found.add("DATE")
    if any(t[0].isupper() and t != "I" for t in toks):
        found.add("NAME")
    return sorted(found)


def _left_out(text: str, start: int, end: int) -> tuple[str, str]:
    """The rest of the paragraph's sentence before and after text[start:end]. A full stop inside a name or an
    abbreviation may end the sentence early here: the auditor always sees the whole paragraph as well."""
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", end)
    stops = [m.end() for m in re.compile(r"[.!?][\"'”’)\]]*\s+(?=[\"'“‘(\[]*[A-Z0-9])").finditer(text, a) if m.end() <= start]
    before, after = text[stops[-1] if stops else a:start], text[end:len(text) if b < 0 else b]
    if re.search(r"[.!?][\"'”’)\]]*\s*$", text[start:end]) and not re.match(r"\w", after):
        after = ""
    else:
        m = re.search(r"[.!?](?=[\"'”’)\]]*(?:\s|$))", after)
        after = after[:m.start()] if m else after
    return tuple(p.strip() if any(_is_word(t) for t, _, _ in tokens(p)) else "" for p in (before, after))


def compare(quote: str, text: str) -> dict:
    """{"places": how many equally good places, "start", "end", "source": the source's own words there,
    "differences": [...]}. A quote that fits several places equally well is itself a difference to settle.
    A difference = {"n", "op", "quote", "source", "hints"}; op: CHANGED, MISSING (the source has it, the quote
    not), ADDED (the quote has it, the source not), CUT_BEFORE / CUT_AFTER (the sentence goes on in the source),
    SEVERAL_PLACES.
    No difference = the quote is the source's whole sentence(s), word for word, sign for sign."""
    q, s = tokens(quote), tokens(text)
    if not q or not s:
        return {"places": 0, "start": 0, "end": 0, "source": "", "differences": [
            {"n": 1, "op": "ADDED", "quote": quote or "", "source": "", "hints": hints(quote or "")}]}
    pairs, places = _align([t for t, _, _ in q], [t for t, _, _ in s])
    used = [j for _, j in pairs if j is not None]
    out: list[dict] = []

    def add(op, a, b):
        out.append({"n": len(out) + 1, "op": op, "quote": a, "source": b, "hints": hints(a, b)})

    span = (s[used[0]][1], s[used[-1]][2]) if used else (0, 0)
    before, after = _left_out(text, *span) if used else ("", "")
    if before:
        add("CUT_BEFORE", "", before)
    run: list = []
    for pair in pairs + [None]:
        if pair is not None and (None in pair or q[pair[0]][0] != s[pair[1]][0]):
            run.append(pair)
            continue
        if run:
            a, b = [i for i, _ in run if i is not None], [j for _, j in run if j is not None]
            add("CHANGED" if a and b else "ADDED" if a else "MISSING",
                quote[q[a[0]][1]:q[a[-1]][2]] if a else "", text[s[b[0]][1]:s[b[-1]][2]] if b else "")
            run = []
    if after:
        add("CUT_AFTER", "", after)
    if places > 1:
        add("SEVERAL_PLACES", "", f"{places} places in the source fit this quote equally well")
    return {"places": places, "start": span[0], "end": span[1], "source": text[span[0]:span[1]], "differences": out}


def exact(quote: str, text: str) -> bool:
    """The quote's words and signs stand in the text exactly; a part of a sentence is allowed here."""
    return bool(tokens(quote)) and all(d["op"] in ("CUT_BEFORE", "CUT_AFTER", "SEVERAL_PLACES")
                                       for d in compare(quote, text)["differences"])
