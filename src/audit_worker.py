"""D124 P1_MEASUREMENT: the auditor's own process (measure.py starts it, after the freeze and the owner's
assessment). It gets a folder with a COPY of the dossier and the texts, and gives its result on stdout.

  python src/audit_worker.py prompt <folder>     the prompt
  python src/audit_worker.py notes <folder>      the model's answer on stdin -> the notes as JSON
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path


def main(what: str, folder: str) -> str:
    with contextlib.redirect_stdout(io.StringIO()):
        import evidence_audit as A
    d, texts = (json.loads((Path(folder) / f"{n}.json").read_text(encoding="utf-8")) for n in ("dossier", "texts"))
    if what == "prompt":
        return A.prompt(A.items(d, texts))
    return json.dumps(A.audit(d, texts, lambda _: sys.stdin.read()), ensure_ascii=False)


if __name__ == "__main__":
    sys.stdout.write(main(sys.argv[1], sys.argv[2]))
