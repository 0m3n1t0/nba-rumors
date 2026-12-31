"""Hands the finished Shorts over to the private side, which lays our own music under them (his order
2026-12-25: public workflows never read the private music; the chosen tracks and the quality stay).

One direction only: this side writes INTO the private state repository (it already keeps the history there) and
reads nothing of the music. For each Short made by this run (collect.yml, MUSIC_MIX=private):
  short_N.mp4        the Short with voice and effects, without music
  short_N_voice.mp3  the voice alone, short_N_sfx.wav the effects alone: the private side mixes from them exactly
                     as render.py does, so the picture is never encoded twice
  short_N_reserve.*  the Openverse track found for it, only a reserve
They become files of a DRAFT release of the private repository; then <channel>/handover/<run>.json, with the
sha256 and size of each, is pushed there: that push starts the private workflow. The list goes last, so what it
names is already there. Any failure: exit 1 (a Short that was not handed over is not silently lost).

--test (smoke.yml, by hand only): the stored Short goes the same way as a trial. Its draft release is called
mixtest-<run> and holds the list too (handover.json); nothing is pushed, so no history changes and nothing starts.

Usage: python src/handover.py [--build-only | --test]"""
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

import state

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "handover"
REPO = "0m3n1t0/nba-rumors-state"                  # fixed: never an argument
API = f"https://api.github.com/repos/{REPO}"
SCHEMA = 1


class Failed(Exception):
    pass


def load(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def pack(data: Path, out: Path, root: Path, run: str, commit: str) -> dict:
    """Copies what each Short needs into out and returns the list (the manifest)."""
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shorts = []
    for script in sorted((data / "scripts").glob("short_*.json")):
        name = script.stem
        video, work = data / "video" / f"{name}.mp4", data / "video" / f"_{name}"
        mix, gate = load(work / "mix.json"), load(data / "gate" / f"{name}.json")
        if not video.exists():
            continue                                   # not rendered: the run's own report says why
        if not mix or not gate:
            raise Failed(f"{name}: a video without its mix.json or its gate result")
        voice = data / "audio" / f"{name}.mp3"
        if not voice.exists():
            raise Failed(f"{name}: voice is missing")
        seal = mix.get("voice") if isinstance(mix, dict) else None
        if not isinstance(seal, dict) or not seal.get("sound"):
            raise Failed(f"{name}: no voice seal beside the video")
        if seal["sound"] != hashlib.sha256(voice.read_bytes()).hexdigest():
            raise Failed(f"{name}: the voice is not the one in the video")      # the private side mixes from both
        if load(data / "media" / f"{name}_music.json"):
            raise Failed(f"{name}: music is already mixed into this video")
        short, reserve = load(script, {}), load(data / "media" / f"{name}_reserve.json", {}) or {}
        track = reserve.get("track") or None
        files = {"video": (video, f"{name}.mp4"), "voice": (data / "audio" / f"{name}.mp3", f"{name}_voice.mp3")}
        if mix.get("sfx"):
            files["sfx"] = (work / mix["sfx"], f"{name}_sfx.wav")
        if track and (root / track["file"]).exists():
            files["reserve"] = (root / track["file"], f"{name}_reserve{Path(track['file']).suffix.lower()}")
        else:
            track = None
        rec = {"name": name, "mood": reserve.get("mood") or "", "mix": {k: mix[k] for k in ("total", "lifts", "under_db")},
               "gate": gate["verdict"], "headline": short.get("headline", ""),
               "title": (short.get("titles") or [{}])[0].get("title", ""), "description": short.get("description", ""),
               "reserve": {k: v for k, v in track.items() if k != "file"} if track else None, "files": {}}
        for what, (src, dst) in files.items():
            if not src.exists():
                raise Failed(f"{name}: {what} is missing")
            shutil.copy2(src, out / dst)
            body = (out / dst).read_bytes()
            rec["files"][what] = {"name": dst, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        shorts.append(rec)
    return {"schema": SCHEMA, "run": run, "commit": commit, "release": f"handover-{run}", "shorts": shorts}


def call(method: str, url: str, token: str, body: bytes | None = None, kind: str = "application/json") -> dict:
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": kind,
        "User-Agent": "nba-rumors-pipeline"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        code = getattr(exc, "code", "")
        raise Failed(f"{method} to the private repository failed ({type(exc).__name__} {code})")    # never the address or the token


def send(manifest: dict, out: Path, token: str, api=call) -> None:
    rel = api("POST", f"{API}/releases", token, json.dumps(
        {"tag_name": manifest["release"], "name": manifest["release"], "draft": True,
         "body": "Shorts without music, for the private side."}).encode())
    base = str(rel.get("upload_url", "")).split("{")[0]
    if not rel.get("draft") or not base.startswith(f"https://uploads.github.com/repos/{REPO}/releases/"):
        raise Failed("the private repository did not answer with a draft release")
    manifest["release_id"] = rel["id"]
    for short in manifest["shorts"]:
        for f in short["files"].values():
            got = api("POST", f"{base}?name={f['name']}", token, (out / f["name"]).read_bytes(), "application/octet-stream")
            if got.get("size") != f["bytes"]:
                raise Failed(f"{f['name']} did not arrive whole")
    if manifest.get("test"):                           # a trial is not pushed: its list goes last, beside the files
        body = json.dumps(manifest, indent=1, ensure_ascii=False).encode()
        if api("POST", f"{base}?name=handover.json", token, body, "application/json").get("size") != len(body):
            raise Failed("the list did not arrive whole")


def main(argv: list[str]) -> int:
    run = os.environ.get("GITHUB_RUN_ID", "local")
    if os.environ.get("GITHUB_RUN_ATTEMPT", "1") != "1":
        run += f"-{os.environ['GITHUB_RUN_ATTEMPT']}"                # a repeated run is a handover of its own
    try:
        if not re.fullmatch(r"(local|\d+)(-\d+)?", run):
            raise Failed("the run has no number")
        manifest = pack(DATA, OUT, ROOT, run, os.environ.get("GITHUB_SHA", ""))
        test = "--test" in argv
        if test:
            manifest |= {"test": True, "release": f"mixtest-{run}"}
        if not manifest["shorts"]:
            if test:
                raise Failed("the stored Short was not made")
            print("[i] no finished Short to hand over")
            return 0
        if "--build-only" not in argv:
            token = os.environ.get("STATE_REPO_TOKEN", "")
            if not token or not (state.STATE / ".git").exists():
                raise Failed("the private state repository is not available")
            send(manifest, OUT, token)
            if test:
                print(f"[+] trial {run}: handed over, nothing was pushed")
                return 0
            target = state.HOME / "handover" / f"{run}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            state.commit_and_push(f"{state.CHANNEL}: handover {run}")
        print(f"[+] {len(manifest['shorts'])} Short(s) handed over to the private side for their music")
    except (Failed, OSError, KeyError) as exc:
        print(f"::error::handover: {exc}. The Shorts of this run have no music yet and were not handed over.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
