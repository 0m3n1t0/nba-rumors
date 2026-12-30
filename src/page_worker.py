"""The part of source_reader that reads a page, in a process of its own: what a page costs is not known before it is read (90 KB on the
wire took 2 GB and minutes), and only a process can be stopped from outside. source_reader starts it, watches its memory and its
time and ends it. It gets no environment, no key and no link: only bytes in and an answer out.
In: HEAD (length, number of the question, kind, revision) and the body. Out: BACK (length, the same number) and JSON."""
import collections
import json
import os
import select
import struct
import subprocess
import sys
import threading
import time

from investigate import Failed

HEAD, BACK = struct.Struct(">QQBQ"), struct.Struct(">QQ")
ARTICLE = {"text": str, "signs": list, "end": bool}
KINDS = {"page": ARTICLE, "wiki": ARTICLE, "feed": {"bozo": bool, "entries": list}, "door": {"signature": object}}      # what each answer holds
FAULTS = ("gone", "form", "number", "time", "memory", "size")      # why a process was ended: it fell or could not start; no answer of the right
             # form; another question's, or more than one; the three limits
ANSWER = 6_000_000           # bytes: the longest text source_reader lets through (PAGE_TEXT), four bytes a letter, and its signs


class Worker:
    """The process that reads pages, one at a time; the next page finds it ready. Its memory is looked at from here every few
    milliseconds: too much of it, or too long, and it is ended. A page that was cut short by a limit is never an article."""

    def __init__(self, room: int, seconds: float, line: float):
        self.room, self.seconds, self.line = room, seconds, line       # bytes and seconds for one answer; seconds to stand in line
        self.turn, self.run, self.asked = threading.Lock(), None, 0
        self.faults = collections.Counter()

    def _fault(self, kind: str) -> Failed:
        self.faults[kind] += 1
        return Failed("PAGE_TOO_HEAVY" if kind in ("time", "memory", "size") else "WORKER_FAILED")

    def read(self, kind: str, body: bytes, revision: int = 0) -> dict:
        if not self.turn.acquire(timeout=self.line):
            raise Failed("NO_ROOM")
        try:
            self.asked += 1
            got = self._ask(HEAD.pack(len(body), self.asked, list(KINDS).index(kind), revision), body)
            if not isinstance(got, dict) or not (isinstance(got.get("failed"), str) or all(k in got and isinstance(got[k], x) for k, x in KINDS[kind].items())):
                raise self._fault("form")
            if len(body) > 1_000_000:                  # what a large page left behind goes with it
                self.end()
        except BaseException as exc:                   # an answer that was not waited for must not be taken for the next one's
            self.end()
            if isinstance(exc, (ValueError, RecursionError)):          # what it said is no JSON
                raise self._fault("form") from None
            if isinstance(exc, OSError):               # it fell by itself, or never came
                raise self._fault("gone") from None
            raise
        finally:
            self.turn.release()
        if "failed" in got:
            raise Failed(got["failed"])
        return got

    def end(self) -> None:
        run, self.run = self.run, None
        if run:
            run.kill()
            run.wait()
            run.stdin.close()
            run.stdout.close()

    def _ask(self, head: bytes, body: bytes) -> dict:
        if self.run is None or self.run.poll() is not None:
            self.end()
            self.run = subprocess.Popen([sys.executable, "-X", "utf8", os.path.abspath(__file__), str(self.room + 2 * 2 ** 30)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, env={"PYTHONDONTWRITEBYTECODE": "1", **{k: v for k, v in os.environ.items() if k == "LD_LIBRARY_PATH"}}, bufsize=0)
            os.set_blocking(self.run.stdin.fileno(), False)
            os.set_blocking(self.run.stdout.fileno(), False)
        end, to, back = time.monotonic() + self.seconds, self.run.stdin.fileno(), self.run.stdout.fileno()
        left, got, line = [memoryview(head), memoryview(body)], bytearray(), select.poll()
        line.register(back, select.POLLIN)
        line.register(to, select.POLLOUT)
        while True:
            ready = dict(line.poll(5))                 # milliseconds
            if time.monotonic() > end:
                raise self._fault("time")
            if self._room() > self.room:
                raise self._fault("memory")
            if left and to in ready:
                left[0] = left[0][os.write(to, left[0][:65536]):]
                if not left[0]:
                    del left[0]
                    if not left:
                        line.unregister(to)
            if back in ready:
                part = os.read(back, 2 ** 20)
                if not part:
                    raise self._fault("gone")
                got += part
                if len(got) >= BACK.size:
                    size, asked = BACK.unpack_from(got)
                    if asked != self.asked or len(got) > BACK.size + size:       # not the answer to this question, or more than an answer
                        raise self._fault("number")
                    if size > ANSWER:
                        raise self._fault("size")
                    if len(got) == BACK.size + size:
                        return json.loads(bytes(memoryview(got)[BACK.size:]))

    def _room(self) -> int:
        try:
            with open(f"/proc/{self.run.pid}/statm") as f:
                return int(f.read().split()[1]) * 4096
        except (OSError, IndexError):
            return 0


def main() -> None:
    import resource
    out, room = os.fdopen(os.dup(1), "wb"), int(sys.argv[1])
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)       # a library that prints does not speak in our place
    resource.setrlimit(resource.RLIMIT_AS, (room, room))         # behind the watch from outside, should that ever be too slow
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    import source_reader
    import trafilatura  # noqa: F401
    while len(head := sys.stdin.buffer.read(HEAD.size)) == HEAD.size:
        size, asked, kind, revision = HEAD.unpack(head)
        answer = json.dumps(source_reader.parsed(list(KINDS)[kind], sys.stdin.buffer.read(size), revision), ensure_ascii=False).encode()
        out.write(BACK.pack(len(answer), asked) + answer)
        out.flush()


if __name__ == "__main__":
    main()
