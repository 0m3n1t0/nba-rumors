"""A whole narration for the tests: sound, times and seal, as tts.py leaves them."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import voice_proof  # noqa: E402


def lay(audio: Path, short: dict, name: str = "short_1", sound: bytes = b"sound", **more) -> dict:
    """Writes the mp3 and its sealed timing; a "seal" in more replaces the real one."""
    mp3 = Path(audio) / f"{name}.mp3"
    mp3.write_bytes(sound)
    n = 1 + len(short.get("beats") or [])
    timing = {"duration": 20.0, "heard": 1.0, "engine": "chatterbox", "voice_end": 19.5,
              "words": [{"word": f"w{i}", "start": float(i), "end": i + 0.5} for i in range(n)],
              "beats": [{"index": i, "say": "s", "on_screen": "", "start": 20.0 * i / n, "end": 20.0 * (i + 1) / n} for i in range(n)]}
    timing.update({k: v for k, v in more.items() if k != "seal"})
    voice_proof.seal(short, timing, mp3)
    if "seal" in more:
        timing["seal"] = more["seal"]
    (Path(audio) / f"{name}.timing.json").write_text(json.dumps(timing, indent=2))
    return timing
