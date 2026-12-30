"""The reader's tests again and again, several at a time, to find what one run does not show: a hang, a crash, a rare failure.
python scripts/stress_reader.py [seconds] [at a time] [name of the tests, e.g. test_r6]
Each run is a process of its own. It is reported by what is known of it, never by a guess: how long it took by the clock that
does not jump, and how it ended: passed, failed, killed by which signal, or stopped here because no test ended for
minutes; then with the place where each thread stood. No network: the tests speak to this machine only."""
import collections
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TESTS, LIMIT = Path(__file__).resolve().parent.parent / "tests", 240       # seconds in which not one test ended: stuck, and not only slow
seconds, beside, only = [*map(int, sys.argv[1:3]), *(600, 3)[len(sys.argv[1:3]):], "".join(sys.argv[3:4])]
end, under_way, told, quietest = time.monotonic() + seconds, [], collections.Counter(), (0, "")
while under_way or time.monotonic() < end:
    while len(under_way) < beside and time.monotonic() < end:
        out = tempfile.TemporaryFile("w+")
        run = subprocess.Popen([sys.executable, "-X", "faulthandler", "-m", "unittest", "-v", *(["-k", only] if only else []), "test_source_reader"],
                               cwd=TESTS, stdout=out, stderr=out, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "READER_HOSTS": "1500"})
        under_way.append([run, out, time.monotonic(), 0, time.monotonic()])
    time.sleep(0.2)
    for one in list(under_way):
        run, out, began, size, moved = one
        took, late = time.monotonic() - began, False
        if run.poll() is None:
            if (now := os.fstat(out.fileno()).st_size) != size:
                out.seek(size)
                done = out.read().split("\n")
                quietest = max(quietest, (round(time.monotonic() - moved, 1), next((x.split(" ")[0] for x in done if x.startswith("test_")), "")))
                one[3:] = now, time.monotonic()
                continue
            if time.monotonic() - moved < LIMIT:
                continue
            late = True
            run.send_signal(signal.SIGABRT)            # faulthandler writes every thread's place
            run.wait(30)
        under_way.remove(one)
        how = "stuck" if late else "passed" if run.returncode == 0 else f"signal {-run.returncode}" if run.returncode < 0 else "failed"
        told[how] += 1
        print(f"{how} after {took:.0f} s", flush=True)
        if how != "passed":
            out.seek(0)
            print(f"--- {how} after {took:.0f} s\n{out.read()[-6000:]}", flush=True)
        out.close()
print(dict(told), f"the longest silence: {quietest[0]} s, then came {quietest[1]}")
sys.exit(set(told) != {"passed"})
