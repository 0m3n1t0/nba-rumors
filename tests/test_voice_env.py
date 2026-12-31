"""The voice's packages stay in an environment of their own (src/voice_env.py)."""
import ast
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_env  # noqa: E402,F401  the workflow's settings never reach a test

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import eval_run  # noqa: E402
import fix_after_read  # noqa: E402
import smoke  # noqa: E402
import voice_env as V  # noqa: E402
import voice_kit  # noqa: E402

PACKAGES = {"soundfile", "torch", "torchaudio", "kokoro", "chatterbox", "faster_whisper"}
STAGES = sorted(f.name for f in (ROOT / "src").glob("*.py"))


def imports(path: Path) -> set[str]:
    out = set()
    for x in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(x, ast.Import):
            out |= {a.name.split(".")[0] for a in x.names}
        elif isinstance(x, ast.ImportFrom) and x.module:
            out.add(x.module.split(".")[0])
    return out


class Boundary(unittest.TestCase):
    def test_only_the_voice_programs_need_the_voices_packages(self):
        need = {name for name in STAGES if imports(ROOT / "src" / name) & PACKAGES}
        self.assertEqual(need, {"tts.py", "voice_audition.py"})
        for name in V.VOICE:
            self.assertIn(name, STAGES)
            self.assertFalse(imports(ROOT / "src" / name) & {"PIL", "cv2", "media", "render", "pictures"}, name)   # it opens no picture
        for name in set(STAGES) - set(V.VOICE):
            self.assertFalse(imports(ROOT / "src" / name) & {"tts", "voice_audition"}, name)   # files, never an import

    def test_each_stage_gets_its_own_python(self):
        with mock.patch.dict("os.environ", {"NBA_VOICE_ENV": "/some/where"}):
            for name in STAGES:
                self.assertEqual(V.python_for(name), "/some/where/bin/python" if name in V.VOICE else sys.executable)

    def test_the_workflows_know_no_other_way(self):
        for f in (ROOT / ".github" / "workflows").glob("*.yml"):
            code = "\n".join(line.split(" #")[0] for line in f.read_text(encoding="utf-8").split("\n") if not line.lstrip().startswith("#"))
            self.assertIsNone(re.search(r"pip install .*(torch|chatterbox|kokoro|requirements-voice)", code), f.name)
            for name in V.VOICE:
                self.assertNotIn(f"python src/{name}", code, f.name)
            if "voice_env.py run" in code:
                self.assertLess(code.index("voice_env.py install"), code.index("voice_env.py run"), f.name)
        for name in ("collect", "eval", "smoke", "voice-samples"):
            self.assertIn("python src/voice_env.py install", (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8"))


class Start(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict("os.environ", {"NBA_VOICE_ENV": str(self.tmp / "v")})
        self.env.start()
        self.addCleanup(self.env.stop)

    def voice(self, code: int = 0):
        """A stand-in for the voice's Python that writes down what it was asked."""
        p = self.tmp / "v" / "bin" / "python"
        p.parent.mkdir(parents=True)
        p.write_text(f'#!/bin/sh\necho "$NBA_ONLY $(basename "$1")" >> "{self.tmp}/ran"\nexit {code}\n')
        p.chmod(0o755)

    def test_both_callers_use_the_voices_python(self):
        self.voice()
        fix_after_read.stage("tts.py", "short_1")
        (self.tmp / "audio").mkdir()
        (self.tmp / "scripts").mkdir()
        (self.tmp / "scripts" / "short_1.json").write_text("{}")
        voice_kit.lay(self.tmp / "audio", {})       # a voice that leaves nothing whole is a failure of its own
        with mock.patch.object(eval_run, "DATA", self.tmp):
            eval_run.run_stages(modules=("tts.py",))
        self.assertEqual([x.strip() for x in (self.tmp / "ran").read_text().splitlines()], ["short_1 tts.py", "tts.py"])

    def test_the_other_stages_never_do(self):
        with mock.patch.object(subprocess, "run") as run:
            for name in ("audio_qc.py", "media.py", "final_read.py", "render.py", "gate.py"):
                fix_after_read.stage(name, "short_1")
                self.assertEqual(run.call_args[0][0][0], sys.executable)

    def test_its_failure_is_told(self):
        self.voice(3)
        self.assertEqual(V.main(["run", "tts.py"]), 3)

    def test_without_the_voice_nothing_else_is_used_instead(self):
        with mock.patch("builtins.print") as said:
            self.assertEqual(V.main(["run", "tts.py"]), 127)
        self.assertIn("no voice environment", said.call_args[0][0])
        fix_after_read.stage("tts.py", "short_1")       # stage 4e goes on: "no new voice could be made"
        with mock.patch("builtins.print"):
            self.assertEqual([V.main(x) for x in ([], ["run"], ["run", "nothing.py"], ["install", "x"])], [2] * 4)

    def test_the_install_touches_only_its_own_folder(self):
        with mock.patch.object(subprocess, "run") as run:
            V.install()
        cmds = [c[0][0] for c in run.call_args_list]
        self.assertTrue(all(c[1] == {"check": True} for c in run.call_args_list))
        self.assertEqual(cmds[0], [sys.executable, "-m", "venv", "--clear", str(self.tmp / "v")])
        self.assertEqual({c[0] for c in cmds[1:]}, {str(self.tmp / "v" / "bin" / "python")})
        self.assertEqual([c[3] for c in cmds[1:4]], ["install", "install", "check"])
        self.assertEqual(Path(cmds[4][1]).name, "install_voice_model.py")


class TheRealVoiceCheck(unittest.TestCase):
    """smoke.check_voice, on sound that ffmpeg really makes."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "audio").mkdir()
        self.data = mock.patch.object(smoke, "DATA", self.tmp)
        self.data.start()
        self.addCleanup(self.data.stop)

    def told(self, engine="chatterbox", heard=0.98, words=30, sound="sine=f=220:d=10", names=("pillow",), pillow="13.0.0"):
        if sound:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", sound, str(self.tmp / "audio" / "short_1.mp3")], check=True)
        (self.tmp / "scripts").mkdir(exist_ok=True)
        (self.tmp / "scripts" / "short_1.json").write_text("{}")
        mp3 = self.tmp / "audio" / "short_1.mp3"
        voice_kit.lay(self.tmp / "audio", {}, sound=mp3.read_bytes() if sound else b"", engine=engine, heard=heard,
                      words=[{"word": "w", "start": 0.0, "end": 1.0}] * words)
        if not sound:
            mp3.unlink()
        with mock.patch("importlib.metadata.distributions", return_value=[mock.Mock(metadata={"Name": n}) for n in names]), \
                mock.patch("importlib.metadata.version", return_value=pillow):
            return smoke.check_voice()

    def test_a_good_one(self):
        self.assertEqual(self.told(), [])

    def test_each_failure(self):
        for how, say in (({"engine": "kokoro"}, "made by kokoro"), ({"heard": 0.5}, "0.5 of the words"),
                         ({"sound": "anullsrc=d=10"}, "dB"), ({"words": 300}, "300 words"), ({"words": 0}, "0 words"),
                         ({"names": ("pillow", "gradio")}, "gradio"), ({"pillow": "12.3.0"}, "12.3.0")):
            with self.subTest(how):
                got = self.told(**how)
                self.assertEqual(len(got), 1, got)
                self.assertIn(say, got[0])

    def test_no_sound_or_no_result(self):
        got = " ".join(self.told(sound=""))
        self.assertIn("no sound", got)
        self.assertIn("no narration", got)
        (self.tmp / "audio" / "short_1.timing.json").unlink()
        self.assertTrue(any("no narration" in x for x in smoke.check_voice()))

    def test_a_malformed_timing_is_a_problem_told_not_a_crash(self):
        self.assertEqual(self.told(), [])
        timing = self.tmp / "audio" / "short_1.timing.json"
        for name, body, say in (("a list", "[]", "timing file is broken"), ("null", "null", "missing or no JSON"), ("a number", "7", "timing file is broken"),
                                ("broken JSON", '{"duration": 20,', "no JSON"), ("empty", "", "no JSON"), ("text", '"x"', "timing file is broken"),
                                ("not UTF-8", b"\xff\xfe{", "no JSON"), ("an empty object", "{}", "timing file is broken"),
                                ("words that are no list", '{"duration": 20, "beats": [], "words": 5}', "timing file is broken"),
                                ("text for heard", '{"duration": 20, "beats": [], "words": [], "heard": "x"}', "timing file is broken")):
            with self.subTest(name):
                timing.write_bytes(body if isinstance(body, bytes) else body.encode())
                out = io.StringIO()
                with mock.patch.object(smoke, "check", return_value=[]), mock.patch.object(smoke.sys, "argv", ["smoke.py", "check"]), \
                        contextlib.redirect_stdout(out):
                    self.assertEqual(smoke.main(), 1)
                self.assertRegex(out.getvalue(), r"\[smoke\] FAILED: .*voice: ")
                self.assertIn(say, out.getvalue())
                self.assertNotIn("None", out.getvalue())                     # one clear reason, no noise after it


if __name__ == "__main__":
    unittest.main()
