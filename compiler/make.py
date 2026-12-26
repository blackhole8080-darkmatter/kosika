"""Build a program that stands alone. python compiler/make.py FILE.kos OUT

The compiler is Kosika (the .kos files beside this one). This only hands it
the text of a program and puts the bytes it answers with into a file, which
Kosika cannot do by itself yet. Set KOSIKA_NATIVE to the Go engine to use it
in place of the Python one, or KOSIKA_COMPILER to a compiler that itself.py
made, to use no engine at all. That one trusts that the program passes
`kosika check`, which it cannot do itself yet.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Refused(Exception):
    """The compiler said why it cannot build a program."""


def build(source: str, compiler: str | None = None) -> bytes:
    """The bytes of the program, or Refused with the compiler's reason."""
    if compiler is None:
        compiler = os.environ.get("KOSIKA_COMPILER", "")
    asked = json.dumps({"ask": {"source": source}})
    if compiler:
        ran = subprocess.run([compiler], input=asked, capture_output=True, text=True, encoding="utf-8", env={})
        return made_by(ran)
    native = os.environ.get("KOSIKA_NATIVE")
    engine = [native] if native else [sys.executable, "-m", "kosika.cli"]
    with tempfile.TemporaryDirectory() as folder:
        ask, trace = Path(folder, "ask.json"), Path(folder, "trace.jsonl")
        ask.write_text(asked, encoding="utf-8")
        ran = subprocess.run(
            [*engine, "run", str(HERE / "main.kos"), "--input", str(ask)]
            + ["--trace", str(trace), "--max-function-calls", "1000000"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=HERE.parent,
        )
    return made_by(ran)


def made_by(ran: "subprocess.CompletedProcess[str]") -> bytes:
    if ran.returncode:
        raise Refused((ran.stderr or ran.stdout).strip())
    return bytes.fromhex(ran.stdout.split("'")[3])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python compiler/make.py FILE.kos OUT")
    try:
        made = build(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except Refused as why:
        sys.exit(str(why))
    out = Path(sys.argv[2])
    out.write_bytes(made)
    out.chmod(0o755)
    print(f"{out}: {len(made):,} bytes")
