"""The one judge of a narration: does it say these very words, with this very sound and these very times?

Each file of a narration can be right by itself and wrong beside the others: an old mp3 under a new script, a new
mp3 with the old word times, an mp3 that yt-edit cut before it could write the new times, times that were changed
later. Exit codes stop most of it; this stops the rest, whatever broke. tts.py seals the words, the sound and the
times together in the timing file; audio_qc.py, the only one that may change them, renews the seal, and only if it was
whole; render.py, gate.py, stage 4e, the eval and the smoke test ask check() and accept nothing that does not fit.
render.py leaves the seal beside the video, so gate.py and handover.py know which narration the video was made from."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


def words_seal(short: dict) -> str:
    """The spoken words only: a new title or description changes nothing."""
    said = [str((short.get("hook") or {}).get("text") or "")] + [str(b.get("say") or "") for b in short.get("beats") or []]
    return hashlib.sha256("\n".join(s.strip() for s in said).encode()).hexdigest()


def sound_seal(mp3: Path) -> str:
    return hashlib.sha256(Path(mp3).read_bytes()).hexdigest()


def times_seal(timing: dict) -> str:
    """EVERYTHING in the timing file but the seal itself: a field added later is covered without a word here."""
    rest = {k: v for k, v in timing.items() if k != "seal"}
    return hashlib.sha256(json.dumps(rest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def seal(short: dict, timing: dict, mp3: Path) -> dict:
    """The timing with its seal: the last thing done before it is written."""
    timing["seal"] = {"words": words_seal(short), "sound": sound_seal(mp3), "times": times_seal(timing)}
    return timing


def renew(timing: dict, mp3: Path) -> None:
    """After a rightful change of the sound or the times (audio_qc.py); the words are still the ones that were spoken."""
    timing["seal"].update(sound=sound_seal(mp3), times=times_seal(timing))


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _shape(timing) -> str:
    """'' when the stages after the voice can read it without falling over."""
    if not isinstance(timing, dict) or not _number(timing.get("duration")) or timing["duration"] <= 0:
        return "no length"
    for what in ("beats", "words"):
        rows = timing.get(what)
        if not isinstance(rows, list) or not all(isinstance(r, dict) and _number(r.get("start")) and _number(r.get("end")) for r in rows):
            return f"no usable {what}"
    for k in ("heard", "voice_end"):
        if k in timing and not _number(timing[k]):
            return f"no usable {k}"
    return ""


def intact(timing, mp3: Path) -> str:
    """'' when the times are usable, unchanged, and belong to this sound; else why not. (The script is not asked.)"""
    if timing is None:
        return "no narration: its timing file is missing or no JSON"
    if bad := _shape(timing):
        return f"the timing file is broken: {bad}"
    kept = timing.get("seal")
    if not isinstance(kept, dict) or not all(kept.get(k) for k in ("words", "sound", "times")):
        return "the narration has no seal"
    if kept["times"] != times_seal(timing):
        return "the times were changed after they were sealed"
    try:
        sound = sound_seal(mp3)
    except OSError as exc:
        return f"no narration: the sound cannot be read ({type(exc).__name__})"
    if kept["sound"] != sound:
        return "the sound is not the one the word times were measured on"
    return ""


def problem(short: dict, timing, mp3: Path) -> str:
    """'' when the narration belongs to this script; else why not."""
    if bad := intact(timing, mp3):
        return bad
    if timing["seal"]["words"] != words_seal(short):
        return "the narration says other words than the script"
    return ""


def read(path: Path):
    """The timing file, or None when it is missing or no JSON: one broken Short never stops the others."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def check(short: dict, timing_path: Path, mp3: Path) -> tuple[dict, str]:
    """(the timing, '') when everything fits; ({} or the timing that does not fit, why not) otherwise."""
    timing = read(timing_path)
    return {} if _shape(timing) else timing, problem(short, timing, mp3)
