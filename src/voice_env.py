"""The voice engine has Python packages of its own; everything else keeps the pipeline's.

Why: chatterbox needs numpy below 2 and brings gradio, which needs Pillow below 13. Installed beside the
rest, they put back an older Pillow with known faults, and every downloaded picture was then opened with it.
The stages speak to each other through files (data/scripts -> data/audio), never by import, so only the
three programs in VOICE need the voice's packages.

  python src/voice_env.py install         makes ~/.voice-env and installs the voice into it, and only there
  python src/voice_env.py run tts.py      runs a stage with the Python it needs

This keeps packages apart, not rights: it is no sandbox. A voice stage never runs with the pipeline's
Python instead: without the voice's own it fails and says so.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
VOICE = ("tts.py", "voice_audition.py", "install_voice_model.py")
TORCH = ("torch==2.6.0", "torchaudio==2.6.0", "--index-url", "https://download.pytorch.org/whl/cpu")


def folder() -> Path:
    return Path(os.environ.get("NBA_VOICE_ENV") or Path.home() / ".voice-env")


def python_for(module: str) -> str:
    return str(folder() / "bin" / "python") if Path(module).name in VOICE else sys.executable


def start(module: str, env: dict | None = None) -> int:
    """Runs one stage; its exit code (127: the voice was never installed)."""
    try:
        done = subprocess.run([python_for(module), str(SRC / module)], env=env, check=False)
    except FileNotFoundError:
        print(f"[!] {module}: no voice environment in {folder()} (python src/voice_env.py install)")
        return 127
    return getattr(done, "returncode", 0) or 0


def install() -> None:
    """Every step must succeed: a half-made voice is a red step, not a surprise later."""
    own = python_for("tts.py")
    for cmd in ([sys.executable, "-m", "venv", "--clear", str(folder())],
                [own, "-m", "pip", "install", *TORCH],
                [own, "-m", "pip", "install", "-r", str(ROOT / "requirements-voice.txt")],
                [own, "-m", "pip", "check"],
                [own, str(SRC / "install_voice_model.py")]):   # the English model: from the cache, else Hugging Face, else GitHub
        subprocess.run(cmd, check=True)


def main(args: list[str]) -> int:
    if args == ["install"]:
        install()
        return 0
    if len(args) == 2 and args[0] == "run" and (SRC / args[1]).is_file():
        return start(args[1])
    print("usage: python src/voice_env.py install | run <stage>.py")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
