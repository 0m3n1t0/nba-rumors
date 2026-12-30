"""How much memory the reader took at most in each of these cases, with its limits reached at once. A measurement of these
cases, not a proof for every other one.
python scripts/measure_memory.py [case ...]            every case or the named ones, each in a new process
This process is the hostile server; the reader runs in another one and its page worker in a third. Two scales:
  the kernel's own mark    the highest real memory (RSS) a process ever had, noted by Linux itself (VmHWM of the reader, ru_maxrss
                           of its workers, one after another): no peak is too short for it. The two marks need not be of the same
                           moment, so their sum is never below the true common peak, and usually above it.
  the look from outside    the sum of both every two milliseconds: of one moment, but a peak between two looks is not seen.
Not in RSS and not weighed: what the kernel holds for sockets and pipes (looked at beside, for the whole machine, the server's side
too) and pages of files that no process has mapped."""
import gzip
import http.server
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve()
LETTERS = os.environ.get("LETTERS", 960_000)         # of the longest texts: under source_reader.PAGE_TEXT, and their page under twenty million bytes
CASES = ("pages", "pages that fit", "the longest texts", "the line", "rules one behind the other", "feeds", "everything", "a story")


def mark(pid: str = "self", what: str = "VmHWM") -> int:
    return next(int(x.split()[1]) * 1024 for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith(what))


def reader(case: str, port: int) -> None:
    sys.path.insert(0, str(HERE.parent.parent / "src"))
    import socket
    from unittest import mock

    import dossier
    import investigate
    import resource
    import source_reader as R
    look = socket.getaddrinfo
    socket.getaddrinfo = lambda host, *a, **kw: look("127.0.0.1", *a, **kw)
    R._public = lambda ip: ip == "127.0.0.1"
    R._worker.read("page", b"<html><body><article><p>One page is read before the scale is set to nothing.</p></article></body></html>")
    print("ready", flush=True)
    sys.stdin.readline()
    if case == "everything":                           # the kept rules at their limit first
        for n in range(14):
            sets = [R.robots.read(b"user-agent:*\n" + b"".join(b"disallow:/%d-%d\n" % (n, k) for k in range(26_000)))]
            with mock.patch.object(R, "_ask_rules", lambda origin, trip: ([(next(R._turns), x) for x in sets], True, next(R._turns))):
                R._rules(f"https://kept{n}.example")
    kinds = {"pages": ["/tags"], "pages that fit": ["/fits"], "the longest texts": ["/long"], "the line": ["/slow"], "a story": ["/words"], "rules one behind the other": ["/deep"], "feeds": ["/feed"], "everything": ["/tags", "/fits", "/deep", "/feed", "/long", "/deep", "/fits", "/deep"]}[case]
    told, texts, lock = {}, {}, threading.Lock()

    def one(n):
        kind = kinds[n % len(kinds)]
        host = f"http://h{n}-0.example:{port}"
        if kind == "/feed":
            def search(params):
                body, _ = R.fetch(host + kind, most=R.ANSWER_BYTES)
                return R._worker.read("feed", body)["entries"]
            try:
                how = f"{len(R._noted(search)({}))} found"
            except R.Failed as exc:
                how = exc.args[0]
        else:
            got = R.article({"link": host + kind})[0]
            r = got["reading"]
            if case == "a story" and got.get("text"):
                texts[f"S{n}"] = got["text"] + str(n)
            how = " ".join([r["status"], *r["reasons"]])
        with lock:
            told[kind, how] = told.get((kind, how), 0) + 1
    count = {"pages that fit": 200, "the line": R.READINGS + R.WAITING + 20, "everything": R.READINGS + R.WAITING + 20,
             "a story": investigate.ARTICLES + investigate.EXTRA_ARTICLES}.get(case, R.READINGS * 2)
    all_ = [threading.Thread(target=one, args=(n,)) for n in range(count)]
    for x in all_:
        x.start()
    for x in all_:
        x.join()
    R._worker.end()
    own, work = mark(), resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024
    print(own, work, mark(what="VmPeak"), mark(what="VmRSS"), flush=True)
    if texts:                                          # what the later stages do with the texts of one story
        kept = sum(sys.getsizeof(x) for x in texts.values())
        began = time.monotonic()
        dossier.copies(texts)
        print(f"{len(texts)} texts of {max(map(len, texts.values()))} letters kept: {kept >> 20} MiB; comparing them: the process at most {mark() >> 20} MiB, {time.monotonic() - began:.0f} s;", end=" ")
    print(count, "readings:", "; ".join(f"{k} {h} x{v}" for (k, h), v in sorted(told.items())), "| kept", R.state()["bytes"] >> 20, "MiB", flush=True)
    os._exit(0)


def rss(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * 4096
    except (OSError, IndexError):
        return 0


def children(pid: int) -> list[int]:
    try:
        return [int(x) for t in os.listdir(f"/proc/{pid}/task") for x in Path(f"/proc/{pid}/task/{t}/children").read_text().split()]
    except OSError:
        return []


def main() -> None:
    size = 20_000_000 - 100
    fill = lambda unit, n: b"<html><body><article>" + unit * ((n - 44) // len(unit)) + b"</article></body></html>"
    noise = random.Random(1).randbytes(size // 2).hex().encode()             # does not pack: the packed copy is as large as it may be
    words = ("\U0001f600" * 6 + " ") * 24                         # four bytes a letter
    long_ = b"".join(b"<p>%d %s</p>" % (n, words.encode()) for n in range(int(LETTERS) // len(words)))
    short = [a + b for a in "abcdefghijklmnopqrstuvwxyz0123456789" for b in "abcdefghijklmnopqrstuvwxyz0123456789"]
    many = b"".join(b"<p>%s.</p>" % " ".join(noise_.choices(short, k=60)).encode() for noise_ in [random.Random(2)] for _ in range(int(LETTERS) // 185))
    pages = {"/words": gzip.compress(b"<html><body><article>" + many + b"</article></body></html>", 1), "/long": gzip.compress(b"<html><body><article>" + long_ + b"</article></body></html>", 1), "/tags": gzip.compress(fill(b"<p>a</p>", size), 1), "/fits": gzip.compress(b"<html><body><p>one sentence stands here</p><!--" + noise[: size - 9000] + b"--></body></html>", 0),
             "/feed": gzip.compress(b"<rss version='2.0'><channel>" + b"<item><title>a</title><link>b</link></item>" * 22_000 + b"</channel></rss>", 1)}
    seen, lock = {}, threading.Lock()

    class Hostile(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            host = self.headers["Host"].split(":")[0]
            who, deep = host.split(".")[0].rsplit("-", 1) if "-" in host else (host, "0")
            status, head, body = 404, {}, b""
            if self.path == "/slow":                   # four hold their places, the others stand in line
                time.sleep(0.1)
                status, body = 200, b"<html><body><article><p>A short page that keeps its reader waiting.</p></article></body></html>"
            elif self.path in pages:
                status, head, body = 200, {"Content-Encoding": "gzip"}, pages[self.path]
            elif self.path == "/robots.txt" and (CASE.startswith("rules") or CASE == "everything" and int(who[1:]) % 8 in (2, 5, 7)):
                with lock:
                    seen[host] = seen.get(host, 0) + 1
                    again = seen[host] > 1
                if again:                              # the second try: the file lies behind the rules of one more host
                    status, head = 302, {"Location": f"http://{who}-{int(deep) + 1}.example:{port}/f"}
                else:                                  # the first: the largest piece there can be, and cut
                    body = b"user-agent:*\n" + b"disallow:/\n" + b"allow:%s\n" % who.encode()[:1] * 58_000
                    status, head = 200, {"Content-Length": str(len(body) + 99)}
            self.send_response(status)
            for k, v in {"Content-Length": str(len(body)), **head}.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass

    class Server(http.server.ThreadingHTTPServer):
        request_queue_size, daemon_threads = 512, True

        def handle_error(self, *a):
            pass
    server = Server(("127.0.0.1", 0), Hostile)
    port = server.server_port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for CASE in sys.argv[1:] or CASES:
        seen.clear()
        # the machine's own MALLOC_* settings would be measured instead of the reader: a program started with them keeps what it gave back
        run = subprocess.Popen([sys.executable, "-W", "ignore", str(HERE), "reader", CASE, str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                               env={k: v for k, v in os.environ.items() if not k.startswith("MALLOC_")})
        run.stdout.readline()
        rest, top, looks, wires, began = rss(run.pid), 0, 0, 0, time.monotonic()
        run.stdin.write("\n")
        run.stdin.flush()
        out = []
        threading.Thread(target=lambda: out.extend(run.stdout), daemon=True).start()
        while run.poll() is None and not out:
            top, looks = max(top, rss(run.pid) + sum(rss(p) for p in children(run.pid))), looks + 1
            if not looks % 20:
                wires = max(wires, int(Path("/proc/net/sockstat").read_text().split("TCP:")[1].split("\n")[0].split()[-1]) * 4096)
            time.sleep(0.002)
        run.wait()
        time.sleep(0.2)
        own, work, far, left = map(int, out[0].split())
        mib = lambda x: f"{x / 2 ** 20:.0f} MiB"
        print(f"{CASE}: the kernel's marks {mib(own)} (reader, {mib(rest)} before) + {mib(work)} (page worker) = {mib(own + work)}; looked at from outside {mib(top)} "
              f"({looks} looks); sockets {mib(wires)}; the reader afterwards {mib(left)}, its addresses at most {mib(far)}; {time.monotonic() - began:.0f} s\n   {''.join(out[1:]).strip()}", flush=True)


if __name__ == "__main__":
    reader(sys.argv[2], int(sys.argv[3])) if sys.argv[1:2] == ["reader"] else main()
