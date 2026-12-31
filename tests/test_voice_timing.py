"""The times of a narration are sealed too, and the eval, stage 4e, render, the gate and the hand-over ask the one judge
(src/voice_proof.py). Until 2026-12-31 only the words and the sound were sealed: changed times passed every stage."""
import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_env  # noqa: E402,F401  the workflow's settings never reach a test

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import audio_qc  # noqa: E402
import eval_run  # noqa: E402
import handover  # noqa: E402
import test_voice_fail_closed as T  # noqa: E402
import voice_kit  # noqa: E402
import voice_proof as V  # noqa: E402

SHORT = T.SHORT


def set_in(*keys_and_value):
    """A change of one field: set_in("words", 0, "start", 0.1)."""
    *keys, last, value = keys_and_value

    def change(t):
        for k in keys:
            t = t[k]
        t[last] = value
    return change


ALTERED = {"duration": set_in("duration", 19.0), "a tiny change": set_in("duration", 20.01), "voice_end": set_in("voice_end", 12.0),
           "no voice_end": lambda t: t.pop("voice_end"), "heard": set_in("heard", 0.95), "engine": set_in("engine", "kokoro"),
           "a word's start": set_in("words", 1, "start", 1.1), "a word's end": set_in("words", 1, "end", 1.2),
           "a word itself": set_in("words", 1, "word", "other"), "a word fewer": lambda t: t["words"].pop(),
           "words in another order": lambda t: t["words"].reverse(), "a beat's start": set_in("beats", 1, "start", 7.0),
           "a beat's end": set_in("beats", 0, "end", 7.0), "a beat's text": set_in("beats", 1, "on_screen", "X"),
           "yt-edit's cuts": set_in("yt_edit_cuts", [{"start": 1.0, "end": 2.0}]), "a field nobody knows yet": set_in("later", 1)}
BROKEN = {"no JSON": "{", "empty": "", "a list": "[]", "null": "null", "a number": "7", "text for a length": '{"duration": "20"}',
          "no words": '{"duration": 20, "beats": []}', "words that are no rows": '{"duration": 20, "beats": [], "words": [1]}',
          "a NaN": '{"duration": NaN, "beats": [], "words": []}', "text for heard": '{"duration": 20, "beats": [], "words": [], "heard": "x"}'}


class Files(T.Case):
    def alter(self, change):
        t = json.loads(self.timing.read_text())
        change(t)
        self.timing.write_text(json.dumps(t, indent=2))

    def spoils(self):
        """Every way a narration can be wrong; each is laid on a whole one."""
        yield from ((n, lambda c=c: self.alter(c)) for n, c in ALTERED.items())
        yield from ((n, lambda b=b: self.timing.write_text(b)) for n, b in BROKEN.items())
        yield "no timing", lambda: self.timing.unlink()
        yield "no mp3", lambda: self.mp3.unlink()
        yield "no seal", lambda: self.alter(lambda t: t.pop("seal"))
        yield "a seal that is no seal", lambda: self.alter(set_in("seal", "x"))
        yield "the older seal, without the times", lambda: self.alter(lambda t: t["seal"].pop("times"))
        yield "old times, new sound", lambda: self.mp3.write_bytes(b"new")
        yield "other words", lambda: self.script.write_text(json.dumps({**SHORT, "hook": {"text": "Never spoken."}}))


class TimesSeal(Files):
    def test_every_field_is_sealed(self):
        for name, change in ALTERED.items():
            with self.subTest(name):
                self.speak()
                self.assertEqual(self.wrong(), "")
                sound = self.mp3.read_bytes()
                self.alter(change)
                self.assertEqual(self.mp3.read_bytes(), sound)                       # only the times differ
                self.assertEqual(json.loads(self.timing.read_text())["seal"]["words"], V.words_seal(SHORT))
                self.assertIn("times were changed", self.wrong())

    def test_the_same_times_have_the_same_seal(self):
        """The order of the fields, the spaces and a trip through the file change nothing."""
        self.speak(words=[{"word": "Dončić’s", "start": 0.1 + 0.2, "end": 1e-7}, {"word": "x", "start": 1.0, "end": 2}])
        t = json.loads(self.timing.read_text())
        self.timing.write_text(json.dumps(dict(reversed(list(t.items()))), ensure_ascii=False))
        self.assertEqual(self.wrong(), "")

    def test_a_seal_does_not_make_impossible_numbers_right(self):
        for x in (float("nan"), float("inf")):
            self.speak(voice_end=x)
            self.assertIn("broken", self.wrong())

    def test_what_is_broken_is_told_not_raised(self):
        for name, spoil in self.spoils():
            with self.subTest(name):
                self.speak()
                spoil()
                timing, why = V.check(json.loads(self.script.read_text()), self.timing, self.mp3)
                self.assertTrue(why)
                self.assertIsInstance(timing, dict)


class RenderAndGate(Files):
    rendered, judged = T.RenderAndGate.rendered, T.RenderAndGate.judged

    def test_nothing_wrong_is_rendered_or_passes(self):
        for name, spoil in self.spoils():
            with self.subTest(name):
                self.speak()
                self.assertTrue(self.rendered())
                spoil()
                self.assertFalse(self.rendered())
                self.assertFalse((self.d["VIDEO"] / "short_1.mp4").exists())         # nor is an older video left to pass for it
                got = self.judged()                                                 # even when someone puts one there
                self.assertEqual((got["verdict"], got["checks"]["technical_quality"]["verdict"]), ("REJECT", "REJECT"))

    def test_one_broken_timing_does_not_stop_the_other_shorts(self):
        voice_kit.lay(self.d["AUDIO"], SHORT, "short_2")
        (self.d["SCRIPTS"] / "short_2.json").write_text(json.dumps(SHORT))
        self.speak()
        self.timing.write_text("{")
        with mock.patch.object(T.render, "ERRORS", []) as errors, mock.patch.object(
                T.render, "render", side_effect=lambda s, t, m, out, *a: out.write_bytes(b"v") and []) as made:
            T.render.main()
            self.assertEqual((made.call_count, made.call_args[0][3].name, len(errors)), (1, "short_2.mp4", 1))

    def test_a_render_that_dies_leaves_no_video(self):
        for death in (subprocess.CalledProcessError(1, "ffmpeg", stderr=b""), ValueError("x")):
            self.speak()

            def die(s, t, m, out, *a):
                out.write_bytes(b"half")
                raise death
            with mock.patch.object(T.render, "ERRORS", []), mock.patch.object(T.render, "render", side_effect=die), \
                    mock.patch("traceback.print_exc"), self.assertRaises(SystemExit):
                T.render.main()
            self.assertFalse((self.d["VIDEO"] / "short_1.mp4").exists())

    def test_the_real_render_leaves_the_seal_beside_its_video(self):
        """render() itself, only ffmpeg is not called."""
        self.speak()
        t = json.loads(self.timing.read_text())
        work = self.d["VIDEO"] / "_short_1"
        with mock.patch.object(T.render, "run"), mock.patch.object(T.render, "sfx_track", return_value=None):
            T.render.render(SHORT, t, self.mp3, self.d["VIDEO"] / "short_1.mp4", work)
        self.assertEqual(json.loads((work / "mix.json").read_text())["voice"], t["seal"])

    def test_a_video_of_an_earlier_voice_is_rejected(self):
        """The voice was made again after the video: each fits the script, but not the other."""
        self.speak()
        self.assertEqual(self.judged()["verdict"], "PASS")
        real, old = json.dumps, json.loads(self.timing.read_text())["seal"]
        self.speak(sound=b"another take")
        with mock.patch.object(T.json, "dumps", lambda x, *a, **k: real({"voice": old} if set(x) == {"voice"} else x, *a, **k)):
            got = self.judged()
        self.assertEqual(got["verdict"], "REJECT")
        self.assertIn("another narration", str(got["checks"]["technical_quality"]["notes"]))


class YtEdit(Files):
    def qc(self, cuts=(), end=19.0):
        with mock.patch.object(audio_qc, "tool", return_value={"cuts": list(cuts)}), mock.patch.object(audio_qc, "summary"), \
                mock.patch.object(audio_qc, "sound_end", return_value=end), mock.patch.dict(os.environ, {"NBA_ONLY": ""}):
            audio_qc.main()

    def test_the_new_end_of_the_voice_is_sealed(self):
        self.speak()
        self.qc()
        self.assertEqual((json.loads(self.timing.read_text())["voice_end"], self.wrong()), (19.0, ""))

    def test_a_real_cut_seals_the_new_sound_and_the_new_times(self):
        T.YtEdit.run_it(self)
        t = json.loads(self.timing.read_text())
        self.assertTrue(t["yt_edit_cuts"] and t["voice_end"])
        self.assertEqual(self.wrong(), "")
    CUT = T.YtEdit.CUT

    def test_what_was_wrong_before_is_never_made_right(self):
        for name, spoil in self.spoils():
            if name == "other words":                         # the script is asked by the later stages
                continue
            with self.subTest(name):
                self.speak()
                spoil()
                before = {p: p.read_bytes() for p in (self.timing, self.mp3) if p.exists()}
                with self.assertRaisesRegex(SystemExit, "no narration is whole"):
                    self.qc()
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertTrue(V.check(SHORT, self.timing, self.mp3)[1])

    def test_one_bad_narration_does_not_stop_the_others(self):
        self.speak()
        voice_kit.lay(self.d["AUDIO"], SHORT, "short_2")
        self.alter(ALTERED["duration"])
        self.qc()
        self.assertEqual(json.loads((self.d["AUDIO"] / "short_2.timing.json").read_text())["voice_end"], 19.0)


class Eval(Files):
    def run_eval(self, tts, qc=lambda: None):
        ran = []
        self.script.write_text(json.dumps(SHORT))

        def start(module, env=None):
            ran.append(module)
            {"tts.py": tts, "audio_qc.py": qc}.get(module, lambda: None)()
            return 0                                         # every stage says that all went well
        with mock.patch.object(eval_run, "DATA", self.tmp), mock.patch.object(eval_run.voice_env, "start", start):
            try:
                eval_run.run_stages()
                return ran, ""
            except RuntimeError as exc:
                return ran, str(exc)

    def test_a_whole_voice(self):
        self.assertEqual(self.run_eval(self.speak), (list(eval_run.STAGES), ""))

    def test_tts_ends_well_but_the_voice_is_not_whole(self):
        def then(spoil):
            return lambda: (self.speak(), spoil())
        only_timing = then(lambda: self.mp3.unlink())
        only_mp3 = then(lambda: self.timing.unlink())
        for name, tts in [("only a timing", only_timing), ("only an mp3", only_mp3), ("nothing", lambda: None)] \
                + [(n, then(s)) for n, s in self.spoils()]:
            with self.subTest(name):
                for p in (self.mp3, self.timing):
                    p.unlink(missing_ok=True)
                ran, why = self.run_eval(tts)
                self.assertEqual(ran, ["tts.py"])
                self.assertIn("no voice after tts.py", why)

    def test_audio_qc_ends_well_but_leaves_the_voice_broken(self):
        for name, spoil in self.spoils():
            with self.subTest(name):
                ran, why = self.run_eval(self.speak, spoil)
                self.assertEqual(ran, ["tts.py", "audio_qc.py"])                   # no picture search, no Claude
                self.assertIn("no voice after audio_qc.py", why)

    def test_a_rejected_video_is_no_good_short(self):
        """A voice or a video lost AFTER these two stages: the gate said REJECT, the eval "no problem"."""
        for d in ("scripts", "review", "gate"):
            (self.tmp / d).mkdir(exist_ok=True)
        self.script.write_text(json.dumps(SHORT))
        self.review.write_text(json.dumps({"verdict": "PASS", "errors": []}))
        for verdict, problem in (("PASS", False), ("REVIEW", False), ("REJECT", True)):
            (self.d["GATE"] / "short_1.json").write_text(json.dumps({"verdict": verdict, "checks": {"technical_quality": {"verdict": verdict}}}))
            with mock.patch.object(eval_run, "DATA", self.tmp):
                r = eval_run.result_of({"id": "a", "headline": "h"}, SHORT)
            self.assertEqual((r["problem"], eval_run.classes_of(r)), (problem, ["R1"] if problem else []))


class FixAfterRead(Files):
    ERROR = T.FixAfterRead.ERROR
    fix = T.FixAfterRead.fix

    def test_a_voice_that_is_not_whole_leaves_the_short_as_it_was(self):
        for name, spoil in list(self.spoils()):
            if name == "other words":
                continue

            def tts(short, spoil=spoil):
                self.speak(short, b"new sound")
                spoil()
                return 0
            with self.subTest(name):
                tries, ran = self.fix(tts)
                self.assertIn("stays as it was", tries[-1]["stopped"])
                self.assertNotIn("media.py", ran)
                self.assertEqual({p: p.read_bytes() for p in self.old}, self.old)
                self.assertEqual((self.wrong(), json.loads(self.script.read_text())["beats"]), ("", SHORT["beats"]))

    def test_a_voice_of_other_words(self):
        tries, ran = self.fix(lambda short: self.speak(copy.deepcopy(SHORT), b"new sound") or self.script.write_text(json.dumps(short)) and 0)
        self.assertIn("stays as it was", tries[-1]["stopped"])
        self.assertEqual(self.wrong(), "")


class HandOver(Files):
    def whole(self) -> Path:
        """A finished Short, ready to go; returns its mix.json."""
        self.speak()
        put = {"video/short_1.mp4": b"v", "gate/short_1.json": b'{"verdict": "PASS"}'}
        for p, x in put.items():
            (self.tmp / p).write_bytes(x)
        work = self.d["VIDEO"] / "_short_1"
        work.mkdir()
        mix = {"voice": json.loads(self.timing.read_text())["seal"], "total": 20, "lifts": [], "under_db": 14.0}
        (work / "mix.json").write_text(json.dumps(mix))
        return work / "mix.json"

    def refused(self, why):
        with self.assertRaisesRegex(handover.Failed, why):
            handover.pack(self.tmp, self.tmp / "out", self.tmp, "1", "")
        self.assertEqual(list((self.tmp / "out").iterdir()), [])                # nothing of it was even copied

    def test_a_whole_one_goes(self):
        self.whole()
        got = handover.pack(self.tmp, self.tmp / "out", self.tmp, "1", "")
        self.assertEqual(set(got["shorts"][0]["mix"]), {"total", "lifts", "under_db"})      # the private side's list is as it was

    def test_no_mp3(self):
        self.whole()
        self.mp3.unlink()
        self.refused("voice is missing")

    def test_no_seal_beside_the_video(self):
        mix = self.whole()
        kept = json.loads(mix.read_text())
        for name, voice in (("no field", ...), ("null", None), ("empty", {}), ("text", "x"), ("a list", [1]),
                            ("no sound in it", {"words": "w", "times": "t"}), ("an empty sound", {"sound": ""})):
            with self.subTest(name):
                mix.write_text(json.dumps({k: v for k, v in {**kept, "voice": voice}.items() if v is not ...}))
                self.refused("no voice seal")

    def test_another_voice_than_in_the_video(self):
        self.whole()
        self.mp3.write_bytes(b"another take")
        self.refused("not the one in the video")


if __name__ == "__main__":
    unittest.main()
