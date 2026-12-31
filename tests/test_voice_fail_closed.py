"""A voice that failed, is old, or does not fit its words never becomes a published Short (src/voice_proof.py)."""
import copy
import json
import os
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
import audio_qc  # noqa: E402
import eval_run  # noqa: E402
import fix_after_read as F  # noqa: E402
import gate  # noqa: E402
import render  # noqa: E402
import voice_kit  # noqa: E402
import voice_proof as V  # noqa: E402

SHORT = {"n": 1, "headline": "h", "hook": {"text": "One two three."}, "beats": [{"say": "Four five six."}, {"say": "Seven eight?"}],
         "ready": True, "compliance": {"verdict": "PASS", "checks": {"x": {"verdict": "PASS", "notes": []}}}}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        dirs = {k: self.tmp / k.lower() for k in ("AUDIO", "SCRIPTS", "MEDIA", "VIDEO", "GATE", "REVIEW", "SOURCES", "LEDGER")}
        for d in dirs.values():
            d.mkdir()
        self.mp3, self.timing = dirs["AUDIO"] / "short_1.mp3", dirs["AUDIO"] / "short_1.timing.json"
        self.script, self.review = dirs["SCRIPTS"] / "short_1.json", dirs["REVIEW"] / "short_1.json"
        self.d = dirs
        for m in (audio_qc, F, gate, render):
            for k, v in dirs.items():
                if hasattr(m, k):
                    p = mock.patch.object(m, k, v)
                    p.start()
                    self.addCleanup(p.stop)
        quiet = mock.patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def speak(self, short=SHORT, sound=b"sound", **more):
        self.script.write_text(json.dumps(short))
        voice_kit.lay(self.d["AUDIO"], short, sound=sound, **more)

    def wrong(self):
        return V.problem(json.loads(self.script.read_text()), json.loads(self.timing.read_text()), self.mp3)


class Seal(Case):
    def test_what_it_holds(self):
        self.speak()
        self.assertEqual(self.wrong(), "")
        s = copy.deepcopy(SHORT)
        s["headline"], s["description"], s["beats"][0]["on_screen"] = "other", "credits", "X"      # not spoken: later stages add them
        self.script.write_text(json.dumps(s))
        self.assertEqual(self.wrong(), "")
        s["beats"][1]["say"] = "Seven nine?"
        self.script.write_text(json.dumps(s))
        self.assertIn("other words", self.wrong())
        self.speak()
        self.mp3.write_bytes(b"another take")
        self.assertIn("word times", self.wrong())

    def test_none_is_a_problem(self):
        self.speak(seal=None)
        self.assertIn("no seal", self.wrong())
        self.assertIn("no narration", V.problem(SHORT, None, self.mp3))
        self.speak()
        self.mp3.unlink()
        self.assertIn("no narration", self.wrong())

    def test_a_word_moved_between_beats_is_another_script(self):
        s = copy.deepcopy(SHORT)
        s["beats"][0]["say"], s["beats"][1]["say"] = "Four five", "six. Seven eight?"
        self.assertNotEqual(V.words_seal(s), V.words_seal(SHORT))     # the beats' times would be wrong


class RenderAndGate(Case):
    def judged(self):
        good = {"streams": [{"codec_type": "video", "width": 1080, "height": 1920}, {"codec_type": "audio"}], "format": {"duration": "20"}}
        (self.d["VIDEO"] / "short_1.mp4").write_bytes(b"v")
        # what the real render leaves beside its video
        (self.d["VIDEO"] / "_short_1").mkdir(exist_ok=True)
        timing = V.read(self.timing)
        (self.d["VIDEO"] / "_short_1" / "mix.json").write_text(json.dumps({"voice": timing.get("seal") if isinstance(timing, dict) else None}))
        (self.review).write_text(json.dumps({"verdict": "PASS", "errors": []}))
        with mock.patch.object(gate, "probe", return_value=good), mock.patch.object(gate, "check_visuals", return_value=("PASS", [])):
            gate.main()
        self.assertNotIn("_voice_wrong", self.script.read_text())
        return json.loads((self.d["GATE"] / "short_1.json").read_text())

    def rendered(self):
        with mock.patch.object(render, "render", side_effect=lambda s, t, m, out, *a: out.write_bytes(b"v") and []) as r, mock.patch.object(render, "ERRORS", []):
            (self.d["VIDEO"] / "short_1.mp4").write_bytes(b"v")
            try:
                render.main()
            except SystemExit:
                pass
            return r.called

    def test_the_right_voice(self):
        self.speak()
        self.assertTrue(self.rendered())
        self.assertEqual(self.judged()["verdict"], "PASS")

    def test_an_old_or_strange_voice_makes_no_video_and_is_rejected(self):
        """Even when a video exists and every other check passes."""
        def other_words():
            s = copy.deepcopy(SHORT)
            s["hook"]["text"] = "Never spoken."
            self.script.write_text(json.dumps(s))
        for spoil in (other_words, lambda: self.mp3.write_bytes(b"new take, old times"), lambda: self.speak(seal={}),
                      lambda: self.mp3.unlink(), lambda: self.timing.unlink()):
            self.speak()
            spoil()
            self.assertFalse(self.rendered())
            got = self.judged()
            self.assertEqual((got["verdict"], got["checks"]["technical_quality"]["verdict"]), ("REJECT", "REJECT"))


class YtEdit(Case):
    CUT = {"kind": "DEAD", "start": 2.0, "end": 3.0}

    def run_it(self):
        words = [{"word": "a", "start": 0.0, "end": 2.0}, {"word": "b", "start": 3.0, "end": 5.0}]
        self.script.write_text(json.dumps(SHORT))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:d=2,apad=pad_dur=1", "-f", "lavfi", "-i",
                        "sine=f=220:d=2", "-filter_complex", "[0][1]concat=n=2:v=0:a=1", str(self.mp3)], check=True)
        beats = [{"start": 0.0, "end": 2.0}, {"start": 2.0, "end": 3.0}, {"start": 3.0, "end": 5.0}]
        self.timing.write_text(json.dumps(V.seal(SHORT, {"duration": 5.0, "heard": 1.0, "words": words, "beats": beats}, self.mp3)))
        with mock.patch.object(audio_qc, "tool", return_value={"cuts": [self.CUT]}), mock.patch.object(audio_qc, "summary"):
            audio_qc.main()

    def test_a_cut_renews_the_seal(self):
        self.run_it()
        t = json.loads(self.timing.read_text())
        self.assertTrue(t.get("yt_edit_cuts"))
        self.assertLess(t["duration"], 5.0)
        self.assertEqual(self.wrong(), "")

    def test_a_death_between_the_cut_and_its_times_shows(self):
        """The disk filled after the sound was cut: the captions ran on the old times and the gate said PASS (2026-12-31)."""
        real = Path.write_text

        def full(p, *a, **k):
            if p == self.timing and p.exists():
                raise OSError(28, "No space left on device")
            return real(p, *a, **k)
        with mock.patch.object(Path, "write_text", full), self.assertRaises(OSError):
            self.run_it()
        self.assertIn("word times", self.wrong())

    def test_it_never_seals_a_strange_sound(self):
        seal = V.seal

        def strange(short, timing, mp3):
            timing = seal(short, timing, mp3)
            timing["seal"]["sound"] = "of another file"
            return timing
        with mock.patch.object(V, "seal", strange), self.assertRaisesRegex(SystemExit, "no narration is whole"):
            self.run_it()
        self.assertIn("word times", self.wrong())


class FixAfterRead(Case):
    ERROR = {"line": 1, "kind": "NONSENSE", "what": "x", "evidence": "x"}

    def fix(self, tts, qc=0):
        """tts(short): what the voice stage leaves behind; returns its exit code."""
        self.speak(sound=b"old sound")
        os.utime(self.timing, (10 ** 9, 10 ** 9))
        (self.d["SOURCES"] / "short_1.json").write_text("[]")
        self.review.write_text(json.dumps({"verdict": "REVIEW", "errors": [self.ERROR]}))
        self.old = {p: p.read_bytes() for p in (self.mp3, self.timing)}
        ran = []

        def stage(module, name):
            ran.append(module)
            if module == "tts.py":
                return tts(json.loads(self.script.read_text()))
            if module == "audio_qc.py":
                if qc:
                    self.mp3.write_bytes(b"cut, its times not written")
                return qc
            if module == "final_read.py":
                self.review.write_text(json.dumps({"verdict": "PASS", "errors": []}))
            return 0
        new = copy.deepcopy(SHORT)
        new["beats"][0]["say"] = "Four five seven."
        with mock.patch.object(F, "stage", stage), mock.patch.object(F, "fix_text", return_value=(new, "")):
            tries = F.fix_short("short_1")
        return tries, ran

    def new_voice(self, short):
        self.speak(short, b"new sound")
        return 0

    def test_success(self):
        tries, ran = self.fix(self.new_voice)
        self.assertEqual(ran, ["tts.py", "audio_qc.py", "media.py", "final_read.py"])
        self.assertNotIn("stopped", tries[-1])
        self.assertIn("seven", self.script.read_text())
        self.assertEqual((self.wrong(), json.loads(self.review.read_text())["verdict"]), ("", "PASS"))

    def test_every_failure_leaves_the_short_as_it_was_and_held(self):
        def between(short):
            self.mp3.write_bytes(b"new sound")                 # died before the timing
            return 1

        def at_the_end(short):
            self.new_voice(short)
            return 134
        cases = {"no voice environment": (lambda s: 127, 0), "tts failed": (lambda s: 3, 0), "nothing made, yet it ended well": (lambda s: 0, 0),
                 "died half way": (between, 0), "died at its end": (at_the_end, 0), "yt-edit died": (self.new_voice, 1)}
        for name, (tts, qc) in cases.items():
            with self.subTest(name):
                tries, ran = self.fix(tts, qc)
                self.assertIn("stays as it was", tries[-1]["stopped"])
                self.assertNotIn("media.py", ran)
                self.assertEqual({p: p.read_bytes() for p in self.old}, self.old)
                self.assertEqual(json.loads(self.script.read_text())["beats"], SHORT["beats"])
                self.assertEqual((self.wrong(), json.loads(self.review.read_text())["verdict"]), ("", "REVIEW"))

    def test_a_voice_there_never_was_is_not_left_behind(self):
        path = self.tmp / "x.mp3"
        path.write_bytes(b"left")
        F.put_back({path: None})
        self.assertFalse(path.exists())

    def test_the_exit_code_reaches_the_caller(self):
        with mock.patch.object(F.voice_env, "start", return_value=127):
            self.assertEqual(F.stage("tts.py", "short_1"), 127)


class Eval(Case):
    def run_eval(self, codes, timing=True):
        ran = []

        def start(module, env=None):
            ran.append(module)
            if module == "tts.py" and timing:
                self.speak()
            return codes.get(module, 0)
        with mock.patch.object(eval_run, "DATA", self.tmp), mock.patch.object(eval_run.voice_env, "start", start):
            try:
                eval_run.run_stages()
                return ran, ""
            except RuntimeError as exc:
                return ran, str(exc)

    def test_a_story_without_a_voice_is_not_judged(self):
        """It was counted as a Short with no problem, after three Claude stages (2026-12-31)."""
        for codes, timing, n in (({"tts.py": 127}, False, 1), ({"tts.py": 3}, True, 1), ({}, False, 1), ({"audio_qc.py": 1}, True, 2)):
            self.timing.unlink(missing_ok=True)
            ran, why = self.run_eval(codes, timing)
            self.assertEqual(ran, list(eval_run.STAGES[:n]))
            self.assertIn("no voice", why)
        r = eval_run.result_of({"id": "a", "headline": "h"}, None, why)
        self.assertEqual((r["made"], r["problem"], eval_run.classes_of(r)), (False, True, ["R1"]))

    def test_the_others_go_on_as_before(self):
        self.assertEqual(self.run_eval({"media.py": 1, "render.py": 1}), (list(eval_run.STAGES), ""))


class Production(unittest.TestCase):
    def test_a_red_voice_step_stops_the_run(self):
        """GitHub skips every later step whose condition does not ask for more (seen in run 45772374347). The hand-over
        must never ask for more."""
        import re
        text = (ROOT / ".github/workflows/collect.yml").read_text(encoding="utf-8")
        steps = re.split(r"\n      - ", text[text.index("\n    steps:"):])
        at = next(i for i, s in enumerate(steps) if "run tts.py" in s)
        self.assertIn("run tts.py || status=$?", steps[at])
        self.assertTrue(re.sub(r"\n *#.*", "", steps[at]).rstrip().endswith("exit ${status:-0}"))
        self.assertNotIn("continue-on-error", steps[at])
        later = [s for s in steps[at + 1:] if re.search(r"src/(audio_qc|media|final_read|fix_after_read|render|gate|handover)\.py", s)]
        self.assertEqual(len(later), 7)
        for s in later:
            self.assertNotRegex("".join(re.findall(r"\n        if:(.*)", s)), r"always|failure|cancelled", s[:80])


if __name__ == "__main__":
    unittest.main()
