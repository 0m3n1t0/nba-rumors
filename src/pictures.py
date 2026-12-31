"""The one door every picture from outside goes through before Pillow or OpenCV sees a byte of it.

Why: the voice engine brings an older Pillow (12.3.0) with known faults in rarely used formats,
and a file named .jpg can be anything. So the header is read here first, in plain Python:
  * only JPEG, PNG and WebP (by the file's own bytes, never by its name or Content-Type);
  * at most MOST_BYTES, MOST_PIXELS and MOST_SIDE, known before anything is decoded;
  * still pictures only: an animated PNG or WebP is refused, not flattened;
  * what we never use is left out: EXIF, XMP, colour profiles, comments, the second picture of a
    multi-picture JPEG. The pixels stay exactly the same; the code that reads those parts never runs.
Every opening does it again from the file, so a picture that came another way is checked too.
What stays open: a fault in the decoding of a well-formed JPEG, PNG or WebP itself. That needs the
newer Pillow, not this check.
"""
from __future__ import annotations

import io
import os
import struct
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

FORMATS = ("JPEG", "PNG", "WEBP")
# The limits, against the pictures of the kept runs (2026-12-31; 326 of 329 are still known to their sites): the
# largest that was fetched had 50.6 MB, 45.4 million pixels and a side of 8256.
MOST_BYTES = 64 * 1024 * 1024
MOST_PIXELS = 89_478_485       # where Pillow itself begins to warn of a decompression bomb
MOST_SIDE = 20_000             # a very long strip grows many times over when it is fitted to 9:16
MOST_SCANS = 100               # a progressive JPEG redraws the whole picture in every scan; a usual one has about 10
SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")


class BadPicture(OSError):
    """Refused before decoding; the message says why. An OSError, as Pillow's own "not a picture" is."""


def is_picture_name(path: Path) -> bool:
    return Path(path).suffix.lower() in SUFFIXES


def read_most(answer, most: int) -> bytes:
    """An open web answer's body, never more than `most` bytes; a longer or a cut one is refused."""
    said = (getattr(answer, "headers", None) or {}).get("Content-Length")
    said = int(said) if str(said or "").isdigit() else None
    if said is not None and said > most:
        raise BadPicture(f"{said} bytes, more than {most}")
    body = answer.read(most + 1)
    if len(body) > most:
        raise BadPicture(f"more than {most} bytes")
    if said is not None and len(body) < said:       # read(n) does not notice a cut answer by itself
        raise BadPicture(f"cut: {len(body)} of {said} bytes")
    return body


def _size(w: int, h: int) -> None:
    if not w or not h:
        raise BadPicture("no size")
    if w > MOST_SIDE or h > MOST_SIDE or w * h > MOST_PIXELS:
        raise BadPicture(f"{w}x{h}, too large")


def _jpeg(b: bytes) -> tuple[bytes, tuple[int, int]]:
    out, at, size = [b[:2]], 2, None
    while True:
        while b[at:at + 2] == b"\xff\xff":          # fill bytes
            at += 1
        if len(b) < at + 4 or b[at] != 0xFF:
            raise BadPicture("JPEG: broken header")
        kind, n = b[at + 1], struct.unpack(">H", b[at + 2:at + 4])[0]
        end = at + 2 + n
        if n < 2 or end > len(b):
            raise BadPicture("JPEG: broken header")
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):       # the frame
            if kind not in (0xC0, 0xC1, 0xC2) or n < 8 or b[at + 4] != 8 or size:
                raise BadPicture("JPEG: not a usual 8-bit one")            # lossless, arithmetic, hierarchical
            h, w = struct.unpack(">HH", b[at + 5:at + 9])
            _size(w, h)
            size = (w, h)
        elif kind == 0xDA:                                                # the picture itself begins
            if not size:
                raise BadPicture("JPEG: no size")
            if b.count(b"\xff\xda", at) > MOST_SCANS:
                raise BadPicture("JPEG: too many scans")
            return b"".join(out) + b[at:], size
        elif not (kind in (0xC4, 0xDB, 0xDD) or 0xE0 <= kind <= 0xEF or kind == 0xFE):
            raise BadPicture(f"JPEG: marker {kind:02x}")
        # kept: the tables, the frame, JFIF (APP0) and Adobe's colour mark (APP14)
        if kind in (0xC0, 0xC1, 0xC2, 0xC4, 0xDB, 0xDD) \
                or kind == 0xE0 and b[at + 4:at + 9] == b"JFIF\0" or kind == 0xEE and b[at + 4:at + 9] == b"Adobe":
            out.append(b[at:end])
        at = end


def _png(b: bytes) -> tuple[bytes, tuple[int, int]]:
    out, at, size, data = [b[:8]], 8, None, False
    while True:
        if len(b) < at + 12:
            raise BadPicture("PNG: cut")
        n, kind = struct.unpack(">I4s", b[at:at + 8])
        end = at + 12 + n
        if end > len(b):
            raise BadPicture("PNG: cut")
        if (kind == b"IHDR") != (size is None):
            raise BadPicture("PNG: broken header")
        if kind == b"IHDR":
            if n != 13:
                raise BadPicture("PNG: broken header")
            size = struct.unpack(">II", b[at + 8:at + 16])
            _size(*size)
        elif kind in (b"acTL", b"fcTL", b"fdAT"):
            raise BadPicture("PNG: animated")
        data |= kind == b"IDAT"
        if kind in (b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"):
            out.append(b[at:end])
        elif not kind[0] & 0x20:                    # a chunk a reader must know, and we do not
            raise BadPicture("PNG: unknown part")
        if kind == b"IEND":
            if not data:
                raise BadPicture("PNG: no picture")
            return b"".join(out), size
        at = end


def _webp(b: bytes) -> tuple[bytes, tuple[int, int]]:
    out, at, sizes, pictures = [], 12, [], 0
    stop = 8 + struct.unpack("<I", b[4:8])[0]
    if stop > len(b):
        raise BadPicture("WebP: cut")
    while at + 8 <= stop:
        kind, n = struct.unpack("<4sI", b[at:at + 8])
        body, end = b[at + 8:at + 8 + n], at + 8 + n + (n & 1)
        if at + 8 + n > stop:
            raise BadPicture("WebP: cut")
        if kind in (b"ANIM", b"ANMF") or kind == b"VP8X" and n and body[0] & 0x02:
            raise BadPicture("WebP: animated")
        if kind == b"VP8X":
            if n != 10 or at != 12:
                raise BadPicture("WebP: broken header")
            sizes.append((1 + int.from_bytes(body[4:7], "little"), 1 + int.from_bytes(body[7:10], "little")))
            body = bytes([body[0] & 0x10]) + body[1:]        # only "it has transparency" stays true
        elif kind == b"VP8 ":
            if n < 10 or body[3:6] != b"\x9d\x01\x2a":
                raise BadPicture("WebP: broken header")
            w, h = struct.unpack("<HH", body[6:10])
            sizes.append((w & 0x3FFF, h & 0x3FFF))
            pictures += 1
        elif kind == b"VP8L":
            if n < 5 or body[0] != 0x2F:
                raise BadPicture("WebP: broken header")
            bits = int.from_bytes(body[1:5], "little")
            sizes.append((1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)))
            pictures += 1
        if kind in (b"VP8X", b"ALPH", b"VP8 ", b"VP8L"):
            out.append(kind + struct.pack("<I", n) + body + b"\0" * (n & 1))
        at = end
    if pictures != 1 or len(set(sizes)) != 1:
        raise BadPicture("WebP: not one picture")
    _size(*sizes[0])
    inside = b"WEBP" + b"".join(out)
    return b"RIFF" + struct.pack("<I", len(inside)) + inside, sizes[0]


def clean(raw: bytes) -> tuple[bytes, tuple[int, int]]:
    """(the same picture without what we never use, its size), or BadPicture. Nothing is decoded."""
    if len(raw) > MOST_BYTES:
        raise BadPicture(f"{len(raw)} bytes, more than {MOST_BYTES}")
    if raw[:3] == b"\xff\xd8\xff":
        return _jpeg(raw)
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return _png(raw)
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return _webp(raw)
    raise BadPicture("not a JPEG, PNG or WebP")


def load(path: Path) -> tuple[bytes, tuple[int, int]]:
    if os.path.getsize(path) > MOST_BYTES:          # before it is read into memory
        raise BadPicture(f"more than {MOST_BYTES} bytes")
    return clean(Path(path).read_bytes())


@contextmanager
def opened(path: Path):
    """Pillow's picture, for `with`: only after the check, and only by the three readers."""
    raw, size = load(path)
    with Image.open(io.BytesIO(raw), formats=FORMATS) as im:
        if im.size != size:
            raise BadPicture("its size is not what its header says")
        yield im


def for_opencv(path: Path):
    """OpenCV's picture (BGR), after the same check; None when OpenCV cannot read it."""
    import cv2
    import numpy as np
    raw, _ = load(path)
    return cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
