"""Every picture from outside is checked before Pillow or OpenCV sees it (src/pictures.py)."""
import ast
import io
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_env  # noqa: E402,F401  the workflow's settings never reach a test

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import media  # noqa: E402
import photo_tags  # noqa: E402
import pictures as P  # noqa: E402
import render  # noqa: E402
import wiki_http  # noqa: E402

_rng = np.random.default_rng(7)
PHOTO = Image.fromarray(np.kron(_rng.integers(0, 255, (8, 6, 3)), np.ones((100, 100, 1))).astype("uint8"), "RGB")   # 600x800


def made(im: Image.Image, kind: str, **how) -> bytes:
    out = io.BytesIO()
    im.save(out, kind, **how)
    return out.getvalue()


def exif() -> Image.Exif:
    e = Image.Exif()
    e[0x0112], e[0x011A], e[0x010E] = 6, 72.0, "words"
    return e


def segment(kind: int, body: bytes) -> bytes:
    return bytes([0xFF, kind]) + struct.pack(">H", len(body) + 2) + body


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def jpeg_of(w: int, h: int, frame: int = 0xC0, deep: int = 8) -> bytes:
    """Only a header: enough to be judged, nothing to decode."""
    return b"\xff\xd8" + segment(frame, struct.pack(">BHHB", deep, h, w, 1) + b"\1\x11\0") + segment(0xDA, b"\1\1\0\0\x3f\0") + b"\xff\xd9"


def png_of(w: int, h: int, *more: bytes) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + b"".join(more) \
        + chunk(b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b"")


def webp_of(w: int, h: int) -> bytes:
    body = b"\x2f" + ((w - 1) | (h - 1) << 14).to_bytes(4, "little") + b"\0"
    inside = b"WEBPVP8L" + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", len(inside)) + inside


OTHER = {   # every other kind Pillow can write here, all under a .jpg name
    "GIF": PHOTO, "TIFF": PHOTO, "JPEG2000": PHOTO, "BMP": PHOTO, "PPM": PHOTO, "PCX": PHOTO, "TGA": PHOTO, "SGI": PHOTO,
    "ICO": PHOTO, "EPS": PHOTO, "DDS": PHOTO, "IM": PHOTO, "PDF": PHOTO, "ICNS": PHOTO.resize((512, 512)),
    "MSP": PHOTO.convert("1"), "XBM": PHOTO.convert("1"), "SPIDER": PHOTO.convert("F"), "AVIF": PHOTO}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = self.tmp / "b0_p0.jpg"

    def nothing_decodes(self):
        """Pillow and OpenCV are not allowed to start at all."""
        import cv2
        return (mock.patch.object(Image, "open", side_effect=AssertionError("Pillow was asked")),
                mock.patch.object(cv2, "imdecode", side_effect=AssertionError("OpenCV was asked")),
                mock.patch.object(cv2, "imread", side_effect=AssertionError("OpenCV was asked")))

    def refused(self, raw: bytes, why: str = ""):
        """By every door of the project, before any reader starts."""
        self.p.write_bytes(raw)
        render._faces.clear()
        a, b, c = self.nothing_decodes()
        with a, b, c:
            with self.assertRaises(P.BadPicture) as e:
                P.clean(raw)
            self.assertIn(why, str(e.exception))
            self.assertFalse(media.image_ok(self.p))
            self.assertFalse(photo_tags.readable(self.p))
            self.assertIsNone(media.picture_hash(self.p))
            self.assertIsNone(render.picture_hash(self.p))
            self.assertIsNone(render.face_focus(self.p))
            self.assertFalse(render.sharp_enough({"file": str(self.p)}))
            for door in (lambda: media.tile_of(self.p, 100), lambda: render.photo_bg(self.p), lambda: P.for_opencv(self.p),
                         lambda: photo_tags.sheets([{}], [self.p], self.tmp, lambda x: "")):
                self.assertRaises(P.BadPicture, door)


class TheThreeKinds(Case):
    def test_the_pixels_stay_exactly_the_same(self):
        import cv2
        grey, clear = PHOTO.convert("L"), PHOTO.convert("RGBA")
        clear.putalpha(grey)
        kinds = {
            "jpeg": made(PHOTO, "JPEG"), "progressive": made(PHOTO, "JPEG", progressive=True), "4:4:4": made(PHOTO, "JPEG", subsampling=0),
            "grey": made(grey, "JPEG"), "cmyk": made(PHOTO.convert("CMYK"), "JPEG"), "restarts": made(PHOTO, "JPEG", restart_marker_rows=1),
            "jpeg, all it can carry": made(PHOTO, "JPEG", exif=exif(), icc_profile=b"i" * 70000, comment=b"c", xmp=b"<x/>", dpi=(72, 72)),
            "two pictures (MPO)": made(PHOTO, "MPO", save_all=True, append_images=[PHOTO.rotate(180)]),
            "png": made(PHOTO, "PNG", exif=exif(), icc_profile=b"i" * 500), "png grey": made(grey, "PNG"), "png clear": made(clear, "PNG"),
            "png palette": made(PHOTO.quantize(64), "PNG", transparency=3), "png 1 bit": made(PHOTO.convert("1"), "PNG"),
            "png 16 bit": made(grey.convert("I;16"), "PNG"), "webp": made(PHOTO, "WEBP", exif=exif(), icc_profile=b"i" * 501, xmp=b"<x/>"),
            "webp lossless": made(PHOTO, "WEBP", lossless=True), "webp clear": made(clear, "WEBP")}
        for name, raw in kinds.items():
            with self.subTest(name):
                self.p.write_bytes(raw)
                with Image.open(io.BytesIO(raw)) as im:
                    was = im.convert("RGB")
                with P.opened(self.p) as im:
                    self.assertEqual(im.convert("RGB").tobytes(), was.tobytes())
                    self.assertFalse({"exif", "icc_profile", "comment", "xmp", "mp"} & set(im.info), im.info.keys())
                old = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
                self.assertTrue(np.array_equal(P.for_opencv(self.p), old))
                self.assertTrue(media.image_ok(self.p) and photo_tags.readable(self.p))

    def test_the_exif_reader_never_runs(self):
        from PIL import TiffImagePlugin
        for kind in ("JPEG", "PNG", "WEBP"):
            self.p.write_bytes(made(PHOTO, kind, exif=exif()))
            with mock.patch.object(TiffImagePlugin.ImageFileDirectory_v2, "load", side_effect=AssertionError("EXIF was read")):
                self.assertTrue(media.image_ok(self.p))
                render.photo_bg(self.p)
                media.tile_of(self.p, 200)

    def test_the_face_is_looked_for_in_the_picture_the_viewer_sees(self):
        """OpenCV turned a photo by its EXIF, Pillow did not: the face's place then belonged to another picture."""
        self.p.write_bytes(made(PHOTO, "JPEG", exif=exif()))
        self.assertEqual(P.for_opencv(self.p).shape[:2], (800, 600))
        with P.opened(self.p) as im:
            self.assertEqual(im.size, (600, 800))


class Refused(Case):
    def test_every_other_kind(self):
        done = 0
        for kind, im in OTHER.items():
            try:
                raw = made(im, kind)
            except (KeyError, OSError, ValueError):
                continue                             # this Pillow cannot write it
            with self.subTest(kind):
                self.refused(raw, "not a JPEG")
                done += 1
        self.assertGreater(done, 14)
        for raw in (b"", b"\xff\xd8", b"<html>not a picture</html>", b"\x1c\x03\x3c\0\2\1\0", b"RIFF\0\0\0\0AVI "):
            self.refused(raw)

    def test_too_many_pixels_or_too_long(self):
        for make in (jpeg_of, png_of):
            self.refused(make(P.MOST_SIDE + 1, 600), "too large")
            self.refused(make(600, P.MOST_SIDE + 1), "too large")
            self.refused(make(10_000, 8_948), "too large")
            P.clean(make(10_000, 8_947))              # just under both limits
            self.refused(make(0, 600), "no size")
        self.refused(webp_of(16_000, 16_000), "too large")

    def test_too_many_bytes(self):
        with mock.patch.object(P, "MOST_BYTES", 1000):
            self.refused(made(PHOTO, "JPEG"), "more than 1000")
        self.p.write_bytes(b"x" * 2000)
        with mock.patch.object(P, "MOST_BYTES", 1000), mock.patch.object(Path, "read_bytes", side_effect=AssertionError("read")):
            self.assertRaises(P.BadPicture, P.load, self.p)      # by the file's size, before it is in memory

    def test_animated_ones(self):
        self.refused(made(PHOTO, "PNG", save_all=True, append_images=[PHOTO.rotate(180)]), "animated")
        self.refused(png_of(600, 600, chunk(b"acTL", struct.pack(">II", 2, 0))), "animated")
        self.refused(png_of(600, 600, chunk(b"fcTL", b"\0" * 26)), "animated")
        self.refused(made(PHOTO, "WEBP", save_all=True, append_images=[PHOTO.rotate(180)]), "animated")

    def test_unusual_jpegs(self):
        for frame in (0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            self.refused(jpeg_of(600, 600, frame), "not a usual")
        self.refused(jpeg_of(600, 600, deep=12), "not a usual")
        good = jpeg_of(600, 600)
        self.refused(good[:2] + good[2:15] + good[2:], "not a usual")          # two frames
        self.refused(good[:2] + good[15:], "no size")
        self.refused(good[:-2] + b"\xff\xda" * P.MOST_SCANS + b"\xff\xd9", "scans")
        self.refused(good[:2] + b"\xff\xe1\xff\xff" + good[2:], "broken")      # a part longer than the file

    def test_broken_ones(self):
        for raw in (made(PHOTO, "PNG"), made(PHOTO, "WEBP")):
            for n in (13, 20, 40, len(raw) // 2, len(raw) - 5):
                self.refused(raw[:n])
        self.refused(png_of(600, 600, chunk(b"IHDR", b"\0" * 13)), "broken")
        self.refused(png_of(600, 600, chunk(b"ABCD", b"")), "unknown")
        two = made(PHOTO, "WEBP")
        inside = two[8:] + two[12:]
        self.refused(b"RIFF" + struct.pack("<I", len(inside)) + inside, "not one")

    def test_a_size_the_reader_does_not_confirm(self):
        self.p.write_bytes(made(PHOTO, "JPEG"))
        with mock.patch.object(P, "load", return_value=(made(PHOTO, "JPEG"), (1, 1))), self.assertRaises(P.BadPicture):
            with P.opened(self.p):
                pass


class Answer:
    def __init__(self, body, said=None):
        self.body, self.headers, self.asked = io.BytesIO(body), {} if said is None else {"Content-Length": str(said)}, []

    def read(self, n=-1):
        self.asked.append(n)
        return self.body.read(n)

    __enter__ = lambda self: self
    __exit__ = lambda self, *a: None


class Download(Case):
    def got(self, answer, name="b0_p0.jpg", url="https://live.staticflickr.com/1/x.jpg"):
        media._dead_urls.discard(url)
        path = self.tmp / name
        path.unlink(missing_ok=True)
        with mock.patch("urllib.request.urlopen", return_value=answer), mock.patch.object(P, "MOST_BYTES", 1000), \
                mock.patch("builtins.print"):
            return media.download(url, path), path

    def test_a_long_answer_is_never_taken_whole(self):
        for url in ("https://live.staticflickr.com/1/x.jpg", "https://upload.wikimedia.org/x.jpg"):
            a = Answer(b"x" * 5000, 5000)
            ok, path = self.got(a, url=url)
            self.assertEqual((ok, path.exists(), a.asked), (False, False, []))      # it said so: not one byte read
            a = Answer(b"x" * 5000)
            ok, path = self.got(a, url=url)
            self.assertEqual((ok, path.exists(), a.asked), (False, False, [1001]))  # it did not say: stopped at the limit
            self.assertTrue(self.got(Answer(b"x" * 1000, 1000), url=url)[0])

    def test_a_cut_answer_is_refused(self):
        self.assertFalse(self.got(Answer(b"x" * 500, 900))[0])

    def test_clips_and_music_are_taken_as_before(self):
        for name in ("b0_v1.mp4", "b0_r0.webm", "music.mp3"):
            a = Answer(b"x" * 5000, 5000)
            self.assertTrue(self.got(a, name)[0])
            self.assertEqual(a.asked, [-1])

    def test_the_tag_thumbnails_too(self):
        big, good = Answer(b"x" * 5000), Answer(made(PHOTO.resize((60, 80)), "JPEG", quality=20))
        with mock.patch("urllib.request.urlopen", side_effect=[big, good]), mock.patch.object(P, "MOST_BYTES", 4000), \
                mock.patch.object(photo_tags, "_sleep"):
            got = photo_tags.fetch_thumbs(["https://a/1.jpg", "https://a/2.jpg"], self.tmp, "ua")
        self.assertEqual([bool(x) for x in got], [False, True])
        self.assertEqual(big.asked, [4001])


class OneDoor(unittest.TestCase):
    def test_no_other_file_opens_a_picture(self):
        """A new place that opens a picture past the check fails here."""
        found = []
        for f in sorted((ROOT / "src").glob("*.py")):
            for x in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute):
                    name = ast.unparse(x.func)
                    if name in ("Image.open", "PIL.Image.open") or x.func.attr in ("imread", "imdecode", "imreadmulti"):
                        found.append((f.name, name))
        self.assertEqual(sorted(found), [("pictures.py", "Image.open"), ("pictures.py", "cv2.imdecode")])

    def test_the_pictures_of_the_kept_runs_fit(self):
        """2026-12-31, the sites' own facts for 326 of the 329 recorded pictures: the largest file 58.5 MB, the largest
        picture 88.9 million pixels, the longest side 11 233."""
        self.assertGreaterEqual(P.MOST_BYTES, 58_493_311)
        self.assertGreaterEqual(P.MOST_PIXELS, 88_886_729)
        self.assertGreaterEqual(P.MOST_SIDE, 11_233)
        self.assertLessEqual(P.MOST_PIXELS, Image.MAX_IMAGE_PIXELS)      # Pillow never has to warn


if __name__ == "__main__":
    unittest.main()
