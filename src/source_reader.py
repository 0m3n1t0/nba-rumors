"""D124, the research AI, stage 2 (his decisions 2026-12-22): the research's own reader of articles and of
Wikipedia. Specification: docs/P1_RESEARCH_AI.md, part III. It calls no model, no stage of the production
run imports it, and v1's reader (script.read_article, cut at 6000 signs) is unchanged.

What it promises: a text in full or none; every text with a record of how it was read (dossier.READ), made here
and never by the AI; nothing printed, logged or put into an error but a fixed code. The text lives only in
what is returned to the caller: nothing here writes a file.

Two things are checked apart, and one never stands for the other: that the HTTP transfer ended as it was
announced, and that the compressed stream inside it unpacks to its own end. So the raw bytes are taken as they come
(no library unpacks them on the way) and unpacked here.

robots.txt is asked in one place, _send, the only one that speaks to a server: before every request, on every hop of a
redirect, by the rules of the host asked (his decisions 2026-12-23). A path that a file we could read closes is never asked for.
A file that cannot be read is no ban (D127, his final wording 2026-12-26, as in feeds.py): the page itself is asked for, and the
record says ROBOTS_NOT_READ. RFC 9309 differs there on purpose: it closes a host that answers 5xx or not at all. A robots.txt that has moved is
followed, up to five times and also to another host, never past the rules of the host it lies on (his yes 2026-12-28).
"""
from __future__ import annotations

import collections
import concurrent.futures
import contextlib
import contextvars
import ctypes
import datetime
import errno
import html as htmllib
import http.client
import io
import ipaddress
import itertools
import json
import logging
import re
import socket
import sys
import threading
import time
import types
import typing
import urllib.parse
import warnings
import zlib

import urllib3

import dossier
import investigate
import page_worker
import robots
from investigate import Failed
from script import _toks

MAX_BYTES = 20_000_000       # the pinned library's own limit; over it a page is refused, never cut
SILENCE, TRIES = 300, 2      # as v1 reads: seconds without a byte, and a second chance for a transfer that broke
REDIRECTS = 2
HOPS = (301, 302, 303, 307, 308)
READINGS, WAITING = 4, 200   # articles and searches under way at one time, and how many more may stand in line: what one holds is bounded, so
                             # this bounds the whole (docs, part 4)
PAGE_ROOM, PAGE_TIME = 1024 * 2 ** 20, 60    # memory and seconds in which one page must be read (page_worker); one page at a time
PAGE_TEXT = 1_000_000        # letters of one article, some 170 000 words; a story keeps up to 18 of them and compares them (dossier.copies)
ANSWER_BYTES, DOOR_BYTES = 1_000_000, 5_000_000      # a search's answer; a page of news.google.com
PAGES_OPEN, ROBOTS_OPEN = 16, 16       # requests under way at one time, all hosts together; apart, so that slow pages leave room for the rules
LOOKUPS = 16                 # questions to the name server open at one time
CONNECT, TOTAL, ADDRESSES = 30, 900, 6       # seconds for a name server and for one address to answer; for one whole reading, every hop
                                             # and second try in it (_Watch); addresses tried
HEADER_BYTES = 256 * 1024    # the head of one answer, all lines together, as Chrome has it; the library alone takes a hundred lines of 64 KB, and
                             # four such answers at once cost the reader some 150 MiB
MEMBERS = 10_000             # parts of one gzip body: an honest page has a few, a hostile one a million empty ones
ROBOTS_HOPS, ROBOTS_ASKS, ROBOTS_BYTES, ROBOTS_KEPT = 5, 24, 512 * 1024, 86400       # RFC 9309: five redirects, 500 KiB or more, a day at most
ROBOTS_SILENCE, ROBOTS_TOTAL, ROBOTS_AGAIN = 30, 60, 900            # a robots.txt is small; one not read in full is asked for again soon
ROBOTS_ROOM = 16 * 2 ** 20   # what the kept bans of one host may take in memory, in bytes (_heap); the largest single file takes less
ROBOTS_ALL, ROBOTS_HOSTS = 64 * 2 ** 20, 10_000      # the same for all hosts together, and how many hosts are known at one time (_keep, _admit)
ENCODINGS = "gzip,deflate"   # all that Python's zlib unpacks; nothing else is asked for or taken
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_PAGE = re.compile(r"https://en\.wikipedia\.org/w/index\.php\?title=[^&#]+&oldid=(\d+)")
OPEN_IPV6 = ipaddress.ip_network("2000::/3")           # the only part of IPv6 given out to the internet
CLOSED = [ipaddress.ip_network(x) for x in (           # reserved or translated, though is_global lets them pass, all or in part
    "192.0.0.0/24", "192.88.99.0/24", "2001::/23", "3ffe::/16",
    "168.63.129.16/32")]                               # Azure's own platform behind a public number; GitHub's machines stand there
AGENT = "NBARumorsPipeline/1.0 (https://github.com/0m3n1t0/nba-rumors)"       # our own name everywhere (his decision 2026-12-23)
CANDIDATES = 10              # his decision 2026-12-22: at most ten, and the AI picks
VIDEO = re.compile(r"(^|//|\.)(youtube\.com|youtu\.be)(/|$)", re.I)
AGAIN = ("NO_ANSWER", "TRANSFER_CUT", "BODY_UNFINISHED", "BODY_DAMAGED")       # what a second try may mend


with contextlib.suppress(Exception):                    # M_MMAP_THRESHOLD of glibc, 1 MiB for good: a large block that is given back goes to the
    ctypes.CDLL(None).mallopt(-3, 2 ** 20)              # system at once. Left to itself the library raises it and keeps such blocks for each thread: 1 GB of them

_lock = threading.Lock()     # for what all readings share: the silence below and the kept rules
_hush: tuple = (0, None)     # (how many readings need the silence, what ends it)


@contextlib.contextmanager
def quiet():
    """The libraries write addresses into logs, warnings and the screen; this repository's logs are public. All three belong to
    the whole process: of several readings at one time the first one shuts them and the last one opens them again."""
    global _hush
    with _lock:
        if not _hush[0]:
            with contextlib.ExitStack() as all_:
                all_.callback(logging.disable, logging.root.manager.disable)
                logging.disable(logging.CRITICAL)
                for x in (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), warnings.catch_warnings()):
                    all_.enter_context(x)
                warnings.simplefilter("ignore")
                _hush = (0, all_.pop_all())
        _hush = (_hush[0] + 1, _hush[1])
    try:
        yield
    finally:
        with _lock:
            _hush = (_hush[0] - 1, _hush[1])
            if not _hush[0]:
                _hush[1].close()


# ---------- the bytes ----------

def _public(ip: str) -> bool:
    """An address of the open internet (D131). is_global alone also lets pass a multicast one, the ranges below, and the IPv6
    forms that carry or stand for another address (::127.0.0.1, 64:ff9b::7f00:1, ::ffff:8.8.8.8, fec0::1, ff0e::1)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if a.version == 6 and (a not in OPEN_IPV6 or a.scope_id):
        return False
    return a.is_global and not a.is_multicast and not any(a in x for x in CLOSED)


class _Watch:
    """The end of one request, whatever it is doing. A library's time limit starts anew with every byte, so a server that sends
    one now and then holds it for ever: in the handshake, in the headers, in the body. At the end the line itself is cut here."""

    def __init__(self, end: float):
        self.end, self.over = end, False
        self._lock, self._lines, self._timer = threading.Lock(), [], None

    def left(self) -> float:
        return max(0.0, self.end - time.monotonic())

    def guard(self, sock) -> None:
        """A second handle of the same line: TLS takes the first one away while it still shakes hands."""
        with self._lock:
            self._lines.append(sock.dup())
            if self._timer is None:
                timer = threading.Timer(self.left(), self._cut)
                timer.daemon = True
                timer.start()                          # fails where no more threads are to be had: then nothing is asked without an end
                self._timer = timer

    def _cut(self) -> None:
        with self._lock:
            self.over = True                           # said first: what the reader gets next looks like an ordinary end
            for line in self._lines:
                with contextlib.suppress(OSError):
                    line.shutdown(socket.SHUT_RDWR)

    def close(self) -> None:
        if self._timer:
            self._timer.cancel()
        with self._lock:
            for line in self._lines:
                line.close()
            self._lines.clear()


_watch: contextvars.ContextVar = contextvars.ContextVar("watch", default=None)       # of the request being made


_asked: dict[tuple, concurrent.futures.Future] = {}       # the questions the name server has not answered yet
_room = threading.Condition()


def _names(host: str, port: int, wait: float) -> list:
    """The name server's answer, waited for no longer than this: getaddrinfo itself has no limit and cannot be stopped, so an
    unanswered question lives on in a thread of its own. Whoever asks the same meanwhile waits for that one, and no more
    than LOOKUPS are open at a time: names that never answer cannot pile threads up. The answer is looked at by each asker."""
    end, key = time.monotonic() + wait, (host, port)

    def ask(answer):
        try:
            got, exc = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), None
        except BaseException as e:                     # handed on to the one who asked
            got, exc = None, e
        with _room:
            del _asked[key]
            _room.notify_all()
        answer.set_result(got) if exc is None else answer.set_exception(exc)
    with _room:
        if not _room.wait_for(lambda: key in _asked or len(_asked) < LOOKUPS, wait):
            raise OSError("no answer in time")
        answer = _asked.get(key)
        if answer is None:
            answer = concurrent.futures.Future()
            threading.Thread(target=ask, args=(answer,), daemon=True).start()
            _asked[key] = answer                       # the thread cannot take it out before this lock is free
    try:
        return answer.result(max(0.0, end - time.monotonic()))
    except concurrent.futures.TimeoutError:
        raise OSError("no answer in time") from None


def _where(host: str, port: int, wait: float = CONNECT) -> list[str]:
    """The addresses of a host, asked for once. No answer, or one in it that is not public: none of them is used."""
    rows = _names(host, port, wait)
    ips = list(dict.fromkeys(str(x[4][0]) for x in rows))
    if not ips or not all(_public(ip) for ip in ips) or any(x[4][3:] not in ((), (0,)) for x in rows):
        raise OSError("not a public address")
    return ips


class _Looked:
    """A connection to the very address that was looked at, before a byte is sent and before anyone is called. The name
    stays for the certificate and the Host line."""
    looked = None

    def _new_conn(self):
        self.looked, watch = None, _watch.get()
        for ip in _where(self._dns_host, self.port, min(CONNECT, watch.left()) if watch else CONNECT)[:ADDRESSES]:
            wait = min(self.timeout, watch.left()) if watch else self.timeout
            if not wait:
                break
            with contextlib.suppress(OSError):         # nobody took the call: the next address of the same look
                sock = urllib3.util.connection.create_connection((ip, self.port), wait, source_address=self.source_address, socket_options=self.socket_options)
                self.looked = ipaddress.ip_address(ip)
                if watch:
                    sock.settimeout(self.timeout)
                    watch.guard(sock)
                return sock
        raise urllib3.exceptions.NewConnectionError(self, "no connection")

    def connect(self):
        super().connect()
        if ipaddress.ip_address(self.sock.getpeername()[0]) != self.looked:
            self.close()                               # the library went a way of its own: nothing is sent
            raise urllib3.exceptions.NewConnectionError(self, "not the address that was looked at")


class _Head(http.client.HTTPResponse):
    """An answer whose head has an end: status line, headers, and whatever is sent before them, together."""

    def begin(self):
        lines, left = self.fp, HEADER_BYTES

        def readline(most=-1):
            nonlocal left
            line = lines.readline(left + 1 if most < 0 else min(most, left + 1))
            left -= len(line)
            if left < 0:
                raise http.client.LineTooLong("headers")
            return line
        self.fp = types.SimpleNamespace(readline=readline, close=lines.close, flush=lines.flush)
        try:
            super().begin()
        finally:
            if self.fp is not None:
                self.fp = lines


_Looked.response_class = _Head


class _Http(_Looked, urllib3.connection.HTTPConnection):
    pass


class _Https(_Looked, urllib3.connection.HTTPSConnection):
    pass


class _HttpPool(urllib3.HTTPConnectionPool):
    ConnectionCls = _Http


class _HttpsPool(urllib3.HTTPSConnectionPool):
    ConnectionCls = _Https


def _pool():
    """Only public addresses, on every hop, only a valid certificate, and no proxy."""
    import certifi
    pool = urllib3.PoolManager(ca_certs=certifi.where(), cert_reqs="CERT_REQUIRED")
    pool.pool_classes_by_scheme = {"http": _HttpPool, "https": _HttpsPool}
    return pool


def _inflate(raw: bytes, wbits: int, members: bool, most: int, step: int = 65536) -> tuple[str | None, bytes]:
    """(None, the whole text's bytes) or (code, what came out before that). zlib checks the check sum (CRC32 and length of a
    gzip member, Adler-32 of zlib) only when it reaches the stream's end, so `eof` is what proves it was checked. gzip may hold
    several members, one after another, and all of them are the text (RFC 1952, 2.2). `step`: the bytes given at a time; what
    zlib made of the last ones is lost when they are damaged."""
    view, out, at = memoryview(raw), bytearray(), 0
    for _ in range(MEMBERS if members else 1):
        z = zlib.decompressobj(wbits)
        while not z.eof:
            part = view[at:at + step]                  # not all at once: zlib copies what is left over behind each member
            if not part:
                return "BODY_UNFINISHED", bytes(out)
            try:
                out += z.decompress(part, most + 1 - len(out))
            except zlib.error:
                return "BODY_DAMAGED", bytes(out)
            if len(out) > most:
                return "TOO_LARGE", bytes(out)
            at += len(part) - len(z.unused_data)
        if at == len(view):
            return None, bytes(out)
    return "TOO_LARGE" if members else "BODY_DAMAGED", bytes(out)      # bytes after the end of a stream that has only one part


def unpack(raw: bytes, encoding: str, most: int = 0) -> tuple[str | None, bytes]:
    """The body as it was before the server packed it, whole, or (code, nothing)."""
    name = encoding.strip().lower()
    if name in ("", "identity"):
        # packed, but nobody said so: a library further on would unpack it and never say how it ended
        return ("ENCODING_NOT_SUPPORTED", b"") if raw[:3] == b"\x1f\x8b\x08" or raw[:4] == b"\x28\xb5\x2f\xfd" else (None, raw)
    if name in ("gzip", "x-gzip"):
        code, body = _inflate(raw, 31, True, most or MAX_BYTES)
    elif name == "deflate":
        code, body = _inflate(raw, 15 if _wrapped(raw) else -15, False, most or MAX_BYTES)
    else:
        return "ENCODING_NOT_SUPPORTED", b""
    return unpack(body, "") if code is None else (code, b"")             # in part it is no article


def _wrapped(raw: bytes) -> bool:
    """Two forms go by the name deflate; the two bytes zlib begins with tell them apart (RFC 1950)."""
    return len(raw) > 1 and raw[0] & 15 == 8 and (raw[0] << 8 | raw[1]) % 31 == 0


def _readable(raw: bytes, encoding: str) -> bytes:
    """What can be read of a robots.txt that is damaged or cut: its text up to the damage, at most ROBOTS_BYTES."""
    name = encoding.strip().lower()
    if name in ("", "identity") and raw[:3] == b"\x1f\x8b\x08":       # packed, and nobody said so: a ban in it is a ban all the same
        name = "gzip"
    if name in ("gzip", "x-gzip", "deflate"):
        raw = _inflate(raw, 31 if name != "deflate" else 15 if _wrapped(raw) else -15, name != "deflate", ROBOTS_BYTES, 1)[1]
    elif name not in ("", "identity"):
        return b""
    return raw[:ROBOTS_BYTES]


def _answer(code: str | None = None, status: int = 0, headers=None, body: bytes = b"", ended: bool = False, piece: bytes = b"", turn: int = 0):
    """`piece`: of a robots.txt only, what came of it although the code says that it is not whole.
    `turn`: which of all requests it was (_turns)."""
    return types.SimpleNamespace(code=code, status=status, headers=headers or {}, body=body, ended=ended, piece=piece, turn=turn)


def _next(url: str, a) -> str:
    """Where a redirect sends, or "", which the door refuses: a broken address would name itself in an error."""
    try:
        return urllib.parse.urljoin(url, a.headers["Location"])
    except ValueError:
        return ""


NEVER = float("-inf")


class _Host(typing.NamedTuple):
    """What is known of a host's rules; memory only."""
    at: float = NEVER              # when its file was last asked for
    sets: list = []                # what forbids there: the whole file, or each piece that was read
    full: bool = False             # the file was read in full, and nothing newer came in pieces
    size: int = 0                  # what this takes in memory
    turns: tuple = ()              # which request each of the sets came by
    since: int = 0                 # which request brought the last whole file


BLANK = _Host()
SHUT = {"*": [(False, "/")]}                            # in the place of bans there was no room for: more is closed than was read, never less
_known: dict[str, _Host] = {}
_held: collections.Counter = collections.Counter()      # origin -> how many readings of its file are under way: its place is taken already
_flying: dict[str, "_Flight"] = {}                      # of those, the ones others may wait for
_turns = itertools.count(1)                             # every request gets the next number at the moment it goes out: which of two answers is the newer one
_open = {True: threading.BoundedSemaphore(ROBOTS_OPEN), False: threading.BoundedSemaphore(PAGES_OPEN)}       # is it a robots.txt
_count = collections.Counter()                          # for state() only
_not_read: contextvars.ContextVar = contextvars.ContextVar("not_read", default=None)      # of the reading or search now made: the hosts whose file was not read in full, for its mark only


@contextlib.contextmanager
def _noting():
    """One reading or search, with a list of its own: another one beside it neither adds to it nor empties it."""
    mine = _not_read.set([])
    try:
        yield
    finally:
        _not_read.reset(mine)


def _note(origin: str) -> None:
    if _not_read.get() is not None:
        _not_read.get().append(origin)


class _Trip:
    """The finding out of one host's rules with everything it leads to. Another host's rules may have to be read on the way,
    and that file may have moved too: all of them share one end and one number of requests, and no host waits for itself."""

    def __init__(self):
        self.end, self.left, self.hosts = time.monotonic() + ROBOTS_TOTAL, ROBOTS_ASKS, []
        self.waits = None                          # the _Flight of another trip it waits for, or last waited for
        self.queued = self.wanting = self.starved = False          # it stood in line for a request; this machine lacked something; it ended for either, not for the host


class _Flight:
    """One reading of a host's file, for all who want it meanwhile. `top`: made for a page of that host, not on another host's way."""

    def __init__(self, trip: _Trip, top: bool):
        self.trip, self.top, self.done, self.result, self.starved = trip, top, threading.Event(), None, False
        self.born = time.monotonic()


class _NoRoom(Exception):
    """One host too many (_admit)."""


class _Busy(Exception):
    """So many requests are under way that a host's rules could not be asked for in time. That is no unread file: nothing is asked of the host."""


def _refused(url: str, trip: _Trip) -> str | None:
    """May a robots.txt that has moved be asked for here: None, or why not (RFC 9309, 2.3.1.2; his yes 2026-12-28). A host's own
    /robots.txt always may. Any other address is asked of the rules of its own host first: following a file is no way past them."""
    here = robots.origin(url)
    if not trip.left:
        return "ROBOTS_UNKNOWN"
    if url == here + "/robots.txt":
        trip.left -= 1
        return None
    if here == trip.hosts[-1]:                 # its own rules are the very file that is being looked for: an older copy is all there is
        sets = _known.get(here, BLANK).sets
    elif here in trip.hosts:                   # each host's rules lie behind the other's: nobody can tell, so the trip is over
        trip.left = 0
        return "ROBOTS_UNKNOWN"
    else:
        try:
            sets, full = _rules(here, trip)
        except (_NoRoom, _Busy):
            return "ROBOTS_NO_ROOM"
        if not trip.left:
            return "ROBOTS_UNKNOWN"
        if not full:
            _note(here)
    if not all(robots.allows(rules, url) for rules in sets):
        return "ROBOTS"
    trip.left -= 1
    return None


def _bans(rules: dict | None) -> bool:
    return any(rule and not allow for group in (rules or {}).values() for allow, rule in group)


def _ask_rules(origin: str, trip: _Trip) -> tuple[list[tuple[int, dict]], bool, int]:
    """(what forbids there, each with its turn; was the file read in full; the turn of the last request). In full: the one whole
    file, or nothing at all for 404 and 410, there is no file. Otherwise what each try could read, for each may have broken at
    another place. An answer without a proven end (no Content-Length, no chunks) may have been cut anywhere, and over TLS
    nobody tells (RFC 9112, 8 and 9.8): not in full."""
    pieces, turn = [], 0
    for _ in range(TRIES):
        url, seen = origin + "/robots.txt", set()
        for _ in range(ROBOTS_HOPS + 1):           # wherever the file lies, it speaks for the host that was asked first
            a = _send(url, {"User-Agent": AGENT}, trip=trip)
            seen.add(url)
            if a.status not in HOPS or not a.headers.get("Location"):
                break
            url = robots.address(_next(url, a)) or ""
            if url in seen:                        # a circle, and nothing is sent along that could open it
                break
        turn = a.turn
        if a.status in (404, 410):
            return [], True, turn
        text, cut = a.body or a.piece, a.code is not None or len(a.body) > ROBOTS_BYTES
        try:
            rules = robots.read(text[:ROBOTS_BYTES], whole=not cut)
        except MemoryError:                        # what an earlier try brought still counts
            trip.wanting = True
            break
        # over the limit the standard itself stops reading: that much is all of it
        if rules is not None and (len(text) >= ROBOTS_BYTES if cut else a.code is None and a.ended):
            return [(turn, rules)] if _bans(rules) else [], True, turn
        if _bans(rules):
            pieces.append((turn, rules))
        if a.code not in AGAIN:                    # after the trip's end every further request is refused at once
            break
    trip.starved = trip.wanting or trip.queued and time.monotonic() >= trip.end      # what a try could read still counts
    return pieces, False, turn


def _heap(x) -> int:
    """What x takes in memory with all it holds, as Python's allocator gives it out: in steps of sixteen bytes."""
    own = (sys.getsizeof(x) + 15) // 16 * 16
    if isinstance(x, dict):
        return own + sum(_heap(k) + _heap(v) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return own + sum(_heap(v) for v in x)
    return 0 if x is None or isinstance(x, bool) else own


def _sized(origin: str, host: _Host) -> _Host:
    """With its size: the rules, the lists around them, the name, and its place in _known (a third of a dict's places stay empty)."""
    return host._replace(size=_heap(origin) + _heap(tuple(host)) + 176)


def _closed(sets: list[dict], turn: int) -> dict:
    """What stands in the place of rules there was no room for. Without a single ban among them there is none to be kept (D127)."""
    ban = any(rule and not allow for rules in sets for one in rules.values() for allow, rule in one)
    return {"sets": [SHUT] if ban else [], "turns": (turn,) if ban else (), "full": False}


def _learnt(was: _Host, got: list[tuple[int, dict]], full: bool, turn: int) -> _Host:
    """What was known and what one more reading brought, by the order in which the requests went out, not in which their answers
    were through: an answer older than the whole file that is known changes nothing, and a whole file ends only what is older
    than itself. Every other ban stays, each piece forbidding for itself; the same piece twice is one. Pieces that differ each time
    could grow for ever: over ROBOTS_ROOM the host is closed until its file is read whole, so none of the bans is lost."""
    if turn < was.since:
        return was
    since = turn if full else was.since
    kept = [x for x in zip(was.turns, was.sets) if not full or x[0] > turn]
    for one in got:
        if one[0] > was.since:
            kept = [x for x in kept if x[1] != one[1]] + [one]
    if _heap([x for _, x in kept]) > ROBOTS_ROOM:
        return was._replace(since=since, **_closed([x for _, x in kept], max(n for n, _ in kept)))
    return was._replace(sets=[x for _, x in kept], turns=tuple(n for n, _ in kept), since=since, full=full and all(n <= turn for n, _ in kept))


def _admit(origin: str) -> None:
    """A place for one more host, taken before anything is asked, under _lock. A host without a ban may be forgotten: it will be
    asked again. If all have bans or are being read, the new one is not asked for anything: a ban of it that was read could not be
    kept, and what was not read is not lost."""
    if origin not in _known:
        if len(_known) >= ROBOTS_HOSTS:
            free = min((o for o, x in _known.items() if not x.sets and o not in _held), key=lambda o: _known[o].at, default=None)
            if free is None:
                raise _NoRoom
            del _known[free]
        _keep(origin, BLANK)
    _held[origin] += 1


def _leave(origin: str) -> None:
    """The reading is over, under _lock. A place that nothing was put in is free again."""
    _held[origin] -= 1
    if not _held[origin]:
        del _held[origin]
        if origin in _known and _known[origin]._replace(size=0) == BLANK:
            del _known[origin]


def _keep(origin: str, host: _Host) -> None:
    """Under _lock. When all hosts together take more than ROBOTS_ALL, the largest others give theirs up, one after another: such a
    host counts as closed and its file is asked for anew before its next page. Read whole, it brings the very rules back; not
    read, the host stays closed. So no ban that was read is lost, and an ordinary small file is the last to go."""
    _known[origin] = _sized(origin, host)
    over = sum(x.size for x in _known.values()) - ROBOTS_ALL
    if over > 0:
        for o in sorted((o for o, x in _known.items() if o != origin and x.sets and x.sets != [SHUT]), key=lambda o: -_known[o].size):
            if over <= 0:
                break
            was = _known[o]
            _known[o] = _sized(o, was._replace(at=NEVER, **_closed(was.sets, max(was.turns))))
            over -= was.size - _known[o].size


def _in_a_ring(flight: _Flight | None, trip: _Trip | None) -> bool:
    """Would this trip wait for itself: that reading waits for one that waits ... for a reading of this trip. Under _lock."""
    while flight and not flight.done.is_set():
        if flight.trip is trip:
            return True
        flight = flight.trip.waits
    return False


def _rules(origin: str, trip: _Trip | None = None) -> tuple[list[dict], bool]:
    """What forbids at a host, as far as it is known, and whether the file was read in full. Nothing read is no ban (D127,
    2026-12-26). A ban that was read is a ban: also in a file that came cut or damaged, and also when the file cannot be read
    again later (RFC 9309, 2.3.1.4 and 2.4, lets the kept copy stand). Only a whole new file, or its absence, ends the older ones.

    Whoever wants a file that is being read already waits for that reading and takes its result. Two do not: a page's own
    reading does not wait for one made on another host's way, whose time and requests may be used up by others; and
    nobody waits in a ring. Every wait has an end, for every reading has one (_Trip.end); and should one not come back, or fall
    again and again, nobody waits longer than twice that time: then he asks himself (state()["late"] counts it)."""
    on_the_way, last = trip is not None, trip.end if trip else time.monotonic() + 2 * ROBOTS_TOTAL
    while True:
        with _lock:
            was = _known.get(origin, BLANK)
            if time.monotonic() - was.at < (ROBOTS_KEPT if was.full else ROBOTS_AGAIN):
                return was.sets, was.full
            other = _flying.get(origin)
            if not (other and time.monotonic() < last and (other.top or on_the_way) and not _in_a_ring(other, trip)):
                _admit(origin)
                trip = trip or _Trip()
                mine = _Flight(trip, not on_the_way)
                if other is None or mine.top and not other.top:
                    _flying[origin] = mine
                break
            if trip:
                trip.waits = other
            _count["waiting"] += 1
        back = other.done.wait(max(0.0, last - time.monotonic()))
        with _lock:
            _count["waiting"] -= 1
            _count["late"] += not back and not on_the_way
        if other.starved:
            raise _Busy
        if other.result:
            return other.result
    trip.hosts.append(origin)
    try:
        got, full, turn = _ask_rules(origin, trip)
        with _lock:                                # what is known now, not before the asking: another reading may have learnt something
            was = _known.get(origin, BLANK)
            now = _learnt(was, got, full, turn)
            if now is not was:                     # else a newer whole file came meanwhile, and it stands
                if now.full or not on_the_way and not trip.starved:
                    now = now._replace(at=time.monotonic())      # what failed on another host's way, or for want of room, is asked for anew; its bans stay
                if now.full or now.sets or not on_the_way:
                    _keep(origin, now)
        if trip.starved and not now.full:
            mine.starved = mine.top
            raise _Busy
        if now.full or mine.top or trip.left and time.monotonic() < trip.end:
            mine.result = now.sets, now.full       # else it was this trip that ended, not the host that failed: whoever waits asks himself
    finally:
        trip.hosts.pop()
        with _lock:
            if _flying.get(origin) is mine:
                del _flying[origin]
            _leave(origin)
            mine.done.set()
    return now.sets, now.full


def state() -> dict[str, int]:
    """For whoever looks for a fault: numbers only, never a name or an address. worker_*: how often page_worker's process was ended,
    and why (page_worker.FAULTS). Of the others, at rest `hosts` and `bytes` alone may be above
    zero, and `late` ever above zero means that a reading did not come back in its time."""
    with _lock:
        ages = [time.monotonic() - x.born for x in _flying.values()]
        return {"hosts": len(_known), "bytes": sum(x.size for x in _known.values()), "readings": sum(_held.values()), "flights": len(_flying),
                "oldest": int(max(ages, default=0)), "waiting": _count["waiting"], "late": _count["late"],
                "pages": _count[False], "robots": _count[True], "names": len(_asked),
                **{f"worker_{k}": _worker.faults[k] for k in page_worker.FAULTS}}


@contextlib.contextmanager
def _place(watch: _Watch, trip: _Trip | None):
    """One of the few requests that may be under way at a time. Whoever stands in line has his own end still. Gives the turn, or
    None: no place came free in time. No one holds a place while he waits for another: a host's rules are known before."""
    kind = trip is not None
    got = _open[kind].acquire(blocking=False)
    if not got and watch.left():
        if trip:
            trip.queued = True
        got = _open[kind].acquire(timeout=watch.left())
    if not got:
        yield None
        return
    with _lock:
        _count[kind] += 1
    try:
        yield next(_turns)
    finally:
        with _lock:
            _count[kind] -= 1
        _open[kind].release()


def _broken(code: str, raw: bytes, packed: str, asks_rules: bool):
    """An article in pieces is none; the bans in the piece of a robots.txt are obeyed."""
    return _answer(code, 200, piece=_readable(raw, packed) if asks_rules else b"")


def _send(url: str, headers: dict, method: str = "GET", content: bytes | None = None, trip: _Trip | None = None, end: float | None = None, most: int = 0):
    """One request and no redirect, over at `end` (time.monotonic) whatever happens; only a host's rules, asked for on the way,
    have a time of their own (ROBOTS_TOTAL). The answer's `ended` says that the transfer's end is proven: only by a
    Content-Length that was received to the last byte, or by the closing part of a chunked transfer (his rule 2026-12-22)."""
    url = robots.address(url)
    if url is None:
        return _answer("LINK_REFUSED")
    asks_rules = trip is not None
    if not asks_rules:
        try:
            sets, full = _rules(robots.origin(url))
        except (_NoRoom, _Busy):
            return _answer("ROBOTS_NO_ROOM")
        if not full:
            _note(robots.origin(url))
        if not all(robots.allows(rules, url) for rules in sets):
            return _answer("ROBOTS")
    elif why := _refused(url, trip):
        return _answer(why, turn=next(_turns))
    watch = _Watch(trip.end if asks_rules else time.monotonic() + TOTAL if end is None else end)
    with _place(watch, trip) as turn:
        try:
            a = _request(url, headers, method, content, watch, asks_rules, most or MAX_BYTES) if turn else _answer("NO_ANSWER")
        except MemoryError:
            a = _answer("NO_ROOM")
    if a.code == "NO_ROOM" and asks_rules:
        trip.wanting = True
    a.turn = turn or next(_turns)
    return a


def _ours(exc: BaseException | None) -> bool:
    """This machine had no memory, thread or open file left. It says nothing of the host: no answer that did not come, no rules that
    could not be read (a ban behind it would be passed by)."""
    while exc:
        if isinstance(exc, MemoryError) or isinstance(exc, RuntimeError) and "start new thread" in str(exc) \
                or isinstance(exc, OSError) and exc.errno in (errno.ENOMEM, errno.EMFILE, errno.ENFILE, errno.ENOBUFS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def _request(url: str, headers: dict, method: str, content: bytes | None, watch: _Watch, asks_rules: bool, most: int):
    """The request itself, for _send alone: here nobody asks whether it may be made."""
    raw, answer, code = bytearray(), None, None
    silence, most = (min(SILENCE, ROBOTS_SILENCE), ROBOTS_BYTES) if asks_rules else (SILENCE, most)
    mine = _watch.set(watch)
    try:
        if not watch.left():
            raise TimeoutError
        got = _pool().request(method, url, headers={"User-Agent": AGENT, **headers, "Accept-Encoding": ENCODINGS}, body=content, preload_content=False,
                              decode_content=False, timeout=urllib3.Timeout(connect=min(CONNECT, silence), read=silence), redirect=False, retries=False)
        if watch.over:                         # its headers were cut, and the library takes that for their end
            got.close()
            raise TimeoutError
        answer = got
        if answer.status != 200:
            return _answer("BAD_STATUS", answer.status, answer.headers)
        while part := answer.read1(2 ** 16, decode_content=False):       # what came, as it comes: a cut one leaves its piece
            raw += part
            if len(raw) > most:
                code = "TOO_LARGE"
                break
            if watch.over:
                break
        if watch.over:
            raise TimeoutError
    except Exception as exc:                   # whatever it says, it names the address: only the code goes on
        code = "NO_ROOM" if _ours(exc) else "NO_ANSWER" if answer is None else "TRANSFER_CUT"
    finally:
        if answer is not None:
            answer.close()
        watch.close()
        _watch.reset(mine)
    if answer is None or code == "NO_ROOM":
        return _answer(code)
    packed = answer.headers.get("Content-Encoding", "")
    if code:
        return _broken(code, bytes(raw), packed, asks_rules)
    how, length = answer.headers.get("Transfer-Encoding", "").strip().lower(), answer.headers.get("Content-Length", "").strip()
    if how not in ("", "chunked"):             # packed on the way as well: not something this reader unpacks
        return _answer("ENCODING_NOT_SUPPORTED", 200)
    if not how and length.isdecimal() and len(raw) != int(length):
        return _broken("TRANSFER_CUT", bytes(raw), packed, asks_rules)
    # a chunked answer without its closing part has already failed above, inside the library
    ended = how == "chunked" or length.isdecimal()
    raw = bytes(raw)                           # the growing copy is given back before the unpacking
    code, body = unpack(raw, packed, MAX_BYTES if asks_rules else most)
    if code:
        return _broken(code, bytes(raw), packed, asks_rules)
    return _answer(None, 200, answer.headers, body, ended)


def _transfer(url: str, headers: dict, redirects: int, end: float, most: int) -> tuple[str | None, bytes, bool]:
    """(code or None, the body, was the transfer's end proven). Every hop is a request of its own, asked of robots.txt."""
    a = _send(url, headers, end=end, most=most)
    while a.status in HOPS and a.headers.get("Location") and redirects:
        there, redirects = _next(url, a), redirects - 1
        if robots.origin(robots.address(there) or "") != robots.origin(robots.address(url)):
            headers = {}                       # a key is for the host it was given for
        url = there
        a = _send(url, headers, end=end, most=most)
    return a.code, a.body, a.ended


def fetch(url: str, headers: dict | None = None, redirects: int = REDIRECTS, most: int = 0) -> tuple[bytes, bool]:
    """(the whole body, was the transfer's end proven), or Failed with a fixed code and nothing of the body."""
    code, end = None, time.monotonic() + TOTAL
    for _ in range(TRIES):
        with quiet():
            code, body, ended = _transfer(url, headers or {}, redirects, end, most)
        if code is None:
            return body, ended
        if code not in AGAIN or time.monotonic() > end:
            break
    raise Failed(code)


def _decoded(body: bytes) -> str:
    """Bytes to text. The library's own function would first try to unpack what is not text."""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        pass
    from trafilatura.utils import detect_encoding
    for name in detect_encoding(body):
        try:
            return body.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


# ---------- what the publisher says of the page ----------

LD = re.compile(r"<script\b[^>]*application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)
LOCKED = re.compile(r"[\"']isAccessibleForFree[\"']\s*:\s*[\"']?\s*(?:https?://schema\.org/)?false\b", re.I)
ITEMPROP = re.compile(r"<[^>]*\bitemprop\s*=\s*[\"']?isAccessibleForFree\b[^>]*>", re.I)
SENTENCE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+")


def _bodies(x) -> list[str]:
    """Every articleBody of a JSON-LD block, however deep it lies."""
    if isinstance(x, list):
        return [b for v in x for b in _bodies(v)]
    if isinstance(x, dict):
        own = [v for k, v in x.items() if k == "articleBody" and isinstance(v, str)]
        return own + [b for k, v in x.items() if k != "articleBody" for b in _bodies(v)]
    return []


def _words(text: str) -> str:
    return " " + " ".join(_toks(text)) + " "


def signs(page: str, text: str) -> list[str]:
    """What on the page says that the text is not whole. A sign only lowers a status: finding every sentence of
    articleBody proves nothing, the field may be shortened itself (his rule 2026-12-22)."""
    blocks = LD.findall(page)
    out = []
    if any(LOCKED.search(b) for b in blocks) or any(re.search(r"\bfalse\b", t, re.I) for t in ITEMPROP.findall(page)):
        out.append("PUBLISHER_SAYS_LOCKED")
    have = _words(text)
    for b in blocks:
        try:
            told = _bodies(json.loads(b, strict=False))
        except (ValueError, RecursionError):
            continue                            # a broken block says nothing; the mark above is read without it
        for body in told:
            plain = re.sub(r"<[^>]+>", " ", htmllib.unescape(body))
            rows = [w for w in (_words(s) for s in SENTENCE.split(plain)) if w.strip()]
            missing = [w not in have for w in rows]
            if missing and missing[-1]:
                out.append("BODY_END_MISSING")
            elif any(missing):
                out.append("BODY_SENTENCE_MISSING")
    return list(dict.fromkeys(out))


# ---------- one article ----------

def _now() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=4))).isoformat(timespec="seconds")


def _reading(status: str, reasons=(), marks=(), text: str | None = None, revision: int | None = None) -> dict:
    return {"status": status, "reasons": list(reasons), "marks": list(marks), "chars": len(text or ""),
            "text_sha256": dossier.text_hash(text) if text else None, "read_at": _now(), "revision": revision}


class _Door:
    """What the link decoder gets in place of its own web client: the same questions, asked through _send, in one time."""

    def __init__(self):
        self.end = time.monotonic() + TOTAL

    def get(self, url, follow_redirects=False):
        return self._ask(url, {})

    def post(self, url, headers, content):
        return self._ask(url, headers, "POST", content if isinstance(content, bytes) else content.encode())

    def _ask(self, url, headers, method="GET", content=None):
        a = _send(url, headers, method, content, end=self.end, most=DOOR_BYTES if method == "GET" else ANSWER_BYTES)
        if a.code in ("ROBOTS", "ROBOTS_NO_ROOM"):
            raise Failed(a.code)

        text = a.body.decode("utf-8", "replace") if method != "GET" else ""
        if method == "GET" and a.code is None:         # of a page only the two signs the library looks for in it go on
            found = _worker.read("door", a.body)["signature"]
            if found:
                text = '<c-wiz><div jscontroller="x" data-n-a-sg="{}" data-n-a-ts="{}"></div></c-wiz>'.format(*map(htmllib.escape, found))

        def raise_for_status():
            if a.code:
                raise ValueError
        return types.SimpleNamespace(is_redirect=a.status in HOPS, is_success=a.code is None, headers=a.headers,
                                     text=text, raise_for_status=raise_for_status)

    def close(self):
        pass


def _address(link: str) -> str:
    """The publisher's own address, or Failed. What is no web address at all is refused at the door (_send)."""
    if urllib.parse.urlsplit(robots.address(link) or "").hostname == "news.google.com":
        got, code = None, "LINK_NOT_DECODED"
        with quiet():
            try:
                from googlenewsdecoder import GoogleDecoder
                with GoogleDecoder() as decoder:
                    decoder.close()
                    decoder.client = _Door()
                    r = decoder.decode_google_news_url(link)
                got = r.get("decoded_url") if r.get("success") else None
            except Failed as exc:
                code = exc.args[0]
            except Exception:
                got = None
        if not isinstance(got, str) or urllib.parse.urlsplit(robots.address(got) or "").hostname in (None, "news.google.com"):
            raise Failed(code)
        return _address(got)
    if VIDEO.search(link):
        raise Failed("LINK_REFUSED")
    return link


def _wiki(params: dict, most: int = 0) -> tuple[bytes, bool]:
    """One question to Wikipedia's API: (its answer as it came, was the transfer's end proven). The key goes to Wikipedia only:
    wiki_http gives it for no other address, and a redirect is not followed. A limit is a failure, not a wait."""
    import wiki_http
    url = WIKI_API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    body, ended = fetch(url, wiki_http.headers(url, AGENT), redirects=0, most=most)
    return body, ended


def _wiki_answer(body: bytes) -> dict:
    try:
        got = json.loads(body)
    except (ValueError, RecursionError):
        got = None
    if not isinstance(got, dict) or "error" in got:
        raise Failed("API_ERROR")
    return got


def _wiki_page(body: bytes, revision: int) -> str:
    page = _wiki_answer(body).get("parse")
    if not isinstance(page, dict) or not isinstance(page.get("text"), str):
        raise Failed("API_ERROR")
    if page.get("revid") != revision:
        raise Failed("OTHER_REVISION")
    return f"<html><body><article>{page['text']}</article></body></html>"


def _page_text(page: str) -> dict:
    import trafilatura
    page = re.sub("[\ud800-\udfff]", "\ufffd", page)       # half a letter, as JSON may hold it: the library loses all that comes after one
    try:
        text = trafilatura.extract(page, include_comments=False)           # a reader's comment is no article
    except MemoryError:
        raise
    except Exception:                          # the library fell over this page: that is not a page without a text
        raise Failed("PARSER_FAILED") from None
    if not text or not text.strip():
        raise Failed("NO_TEXT")
    if len(text) > PAGE_TEXT:
        raise Failed("PAGE_TOO_HEAVY")
    return {"text": text, "signs": signs(page, text), "end": page.rstrip().lower().endswith("</html>")}


def _feed(body: bytes) -> dict:
    """What investigate.google_news takes from a feed, and nothing else of it."""
    import feedparser
    got = feedparser.parse(io.BytesIO(body))
    return {"bozo": bool(got.get("bozo")), "entries": [{"title": e.get("title"), "link": e.get("link"), "published": e.get("published"),
                                                          "source": {"title": (e.get("source") or {}).get("title")}} for e in got.entries]}


def _signature(body: bytes) -> dict:
    """What the link decoder looks for in a page of news.google.com, by its own function."""
    from googlenewsdecoder import _parse
    return {"signature": _parse.parse_signature(body.decode("utf-8", "replace"))}


def parsed(kind: str, body: bytes, revision: int = 0) -> dict:
    """In page_worker's process only: what one answer says, or {"failed": code}. Reading HTML and feeds may cost thousands of times
    their size."""
    try:
        return (_signature(body) if kind == "door" else _feed(body) if kind == "feed" else
                _page_text(_wiki_page(body, revision) if kind == "wiki" else _decoded(body)))
    except Failed as exc:
        return {"failed": exc.args[0]}
    except MemoryError:
        return {"failed": "PAGE_TOO_HEAVY"}
    except Exception:
        return {"failed": "PARSER_FAILED"}


_worker = page_worker.Worker(PAGE_ROOM, PAGE_TIME, (READINGS + 1) * PAGE_TIME)
_places, _line = threading.BoundedSemaphore(READINGS), threading.BoundedSemaphore(READINGS + WAITING)


@contextlib.contextmanager
def _reading_place():
    """One of the few articles or searches under way at a time. The line for it has an end, in length and in time."""
    if not _line.acquire(blocking=False):
        raise Failed("NO_ROOM")
    try:
        if not _places.acquire(timeout=TOTAL):
            raise Failed("NO_ROOM")
        try:
            yield
        finally:
            _places.release()
    finally:
        _line.release()


def _marks() -> list[str]:
    """What the record of this reading or search says of the hosts it asked."""
    return ["ROBOTS_NOT_READ"] * bool(_not_read.get())


def _read(link: str) -> tuple[dict, str]:
    address, revision = _address(link), None
    wiki = WIKI_PAGE.fullmatch(address)
    if wiki:
        revision = int(wiki.group(1))
        body, ended = _wiki({"action": "parse", "oldid": revision, "prop": "text|revid", "disableeditsection": 1})
    else:
        body, ended = fetch(address)
    got = _worker.read("wiki" if wiki else "page", body, revision or 0)
    text = got["text"]
    reasons = ([] if ended else ["TRANSFER_END_UNPROVEN"]) + got["signs"]
    status = ("PARTIAL" if {"PUBLISHER_SAYS_LOCKED", "BODY_END_MISSING"} & set(reasons)
              else "UNPROVEN" if reasons else "NO_CUT_FOUND")
    seen = ["HTML_END_SEEN"] if not wiki and got["end"] else []
    return _reading(status, reasons, seen + _marks(), text, revision), text


def article(params: dict) -> list[dict]:
    """Handler for article_read: [{"reading", "text"}], or [{"reading"}] alone when it FAILED."""
    with _noting():
        try:
            with _reading_place():
                reading, text = _read(params["link"])
        except (Failed, MemoryError) as exc:
            return [{"reading": _reading("FAILED", exc.args if isinstance(exc, Failed) else ["NO_ROOM"], _marks())}]
    return [{"reading": reading, "text": text}]


# ---------- searches ----------

def wiki_search(params: dict) -> list[dict]:
    """Handler for wiki: the AI's own words, nothing added; at most ten pages, each with the revision it had now. Nobody
    picks here, not even a single hit: reading one is the AI's next request (his decision 2026-12-22)."""
    words = " ".join(w.lower() if w in ("AND", "OR", "NOT") else w for w in investigate.plain(params["query"]).split())
    body, _ = _wiki({"action": "query", "list": "search", "srsearch": words, "srlimit": CANDIDATES, "srprop": "snippet|timestamp",
                    "generator": "search", "gsrsearch": words, "gsrlimit": CANDIDATES, "prop": "info"}, ANSWER_BYTES)
    found = _wiki_answer(body).get("query", {})
    out = []
    try:
        last = {p["pageid"]: p["lastrevid"] for p in found.get("pages", [])}
        for x in found.get("search", [])[:CANDIDATES]:
            link = f"https://en.wikipedia.org/w/index.php?title={urllib.parse.quote(x['title'].replace(' ', '_'), safe='')}&oldid={int(last[x['pageid']])}"
            out.append({"title": x["title"], "link": link, "publisher": "Wikipedia", "date": x.get("timestamp"),
                        "summary": htmllib.unescape(re.sub(r"<[^>]+>", "", x.get("snippet") or ""))})
    except (KeyError, TypeError, ValueError, AttributeError):
        out = None
    if out is None:
        raise Failed("API_ERROR")
    return out


def news(params: dict) -> list[dict]:
    """Handler for news_search and quote_search: investigate.google_news over this module's own transfer."""
    def parse(url, agent):
        body, _ = fetch(url, {"User-Agent": agent}, most=ANSWER_BYTES)
        return types.SimpleNamespace(**_worker.read("feed", body))
    return investigate.google_news(params, parse)


def _noted(search):
    """A search whose answer, or failure, carries the mark an article's record carries: some host was asked without its rules."""
    def run(params: dict) -> list[dict]:
        with _noting():
            try:
                with _reading_place():
                    return investigate.Found(search(params), _marks())
            except Exception as exc:
                exc = Failed("NO_ROOM") if isinstance(exc, MemoryError) else exc
                exc.marks = _marks()
                raise exc
    return run


def handlers() -> dict:
    """What stage 2 can do. stats and archive are stage 2B: such a request is refused and stays visible in the log."""
    return {"article_read": article, "wiki": _noted(wiki_search), "news_search": _noted(news), "quote_search": _noted(news)}
