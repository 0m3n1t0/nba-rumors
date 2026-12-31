"""Does this narration say these very words, and is it the very file its timing was measured on?

Each file of a narration can be right by itself and wrong beside the others: an old mp3 under a new script, a new
mp3 with the old word times, an mp3 that yt-edit cut before it could write the new times. Exit codes stop most of it;
this stops the rest, whatever broke: tts.py seals the words and the sound together in the timing file, audio_qc.py
renews the seal with the times it changed, and render.py and gate.py accept nothing whose seal does not fit."""
from __future__ import annotations

import hashlib
from pathlib import Path


def words_seal(short: dict) -> str:
    """The spoken words only: a new title or description changes nothing."""
    said = [str((short.get("hook") or {}).get("text") or "")] + [str(b.get("say") or "") for b in short.get("beats") or []]
    return hashlib.sha256("\n".join(s.strip() for s in said).encode()).hexdigest()


def sound_seal(mp3: Path) -> str:
    return hashlib.sha256(Path(mp3).read_bytes()).hexdigest()


def seal(short: dict, mp3: Path) -> dict:
    return {"words": words_seal(short), "sound": sound_seal(mp3)}


def problem(short: dict, timing: dict | None, mp3: Path) -> str:
    """'' when the narration belongs to this script; else why not."""
    if not timing or not Path(mp3).exists():
        return "no narration"
    kept = timing.get("seal") or {}
    if not kept.get("words") or not kept.get("sound"):
        return "the narration has no seal"
    if kept["words"] != words_seal(short):
        return "the narration says other words than the script"
    if kept["sound"] != sound_seal(mp3):
        return "the sound is not the one the word times were measured on"
    return ""
