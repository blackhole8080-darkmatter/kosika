"""The compiler builds itself. python compiler/itself.py OUT

The compiler is given its own source. The first time an engine runs it, which
makes a compiler that needs no engine. That one builds the same source again,
and the one it makes builds it a third time. The last two have to be the same
to the last byte, or this stops and says so.

The result reads {"ask": {"source": ...}} and writes the bytes of a program.
Set KOSIKA_COMPILER to it and make.py builds with it, asking no engine. This
script then starts from it too.

Only that first time is heavy. It passes what the Python engine may do in one
run, so it needs the Go one (set KOSIKA_NATIVE), and since an engine keeps a
record of every call it takes about 13 GB of memory for half a minute.
"""

import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make import HERE, Refused, build  # noqa: E402

PARTS = ("lexer", "parser", "library", "machine", "program", "main")


def one_text() -> str:
    """The whole compiler as one program, since it cannot read imports yet."""
    texts = [Path(HERE, f"{part}.kos").read_text(encoding="utf-8") for part in PARTS]
    return re.sub(r'^(import ".*"|export \[.*\])$', "", "\n".join(texts), flags=re.M)


def generations(count: int = 3) -> list[bytes]:
    """The compiler built by an engine or an older one, then by itself."""
    source = one_text()
    made = [build(source)]
    with tempfile.TemporaryDirectory() as folder:
        while len(made) < count:
            file = Path(folder, f"compiler{len(made)}")
            file.write_bytes(made[-1])
            file.chmod(0o755)
            made.append(build(source, compiler=str(file)))
    return made


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python compiler/itself.py OUT")
    if not (os.environ.get("KOSIKA_NATIVE") or os.environ.get("KOSIKA_COMPILER")):
        sys.exit("The first step needs the Go engine: set KOSIKA_NATIVE to it.")
    try:
        built = generations()
    except Refused as why:
        sys.exit(str(why))
    for turn, one in enumerate(built, 1):
        print(f"{turn}: {len(one):,} bytes, {hashlib.sha256(one).hexdigest()}")
    if built[-1] != built[-2]:
        sys.exit("They are not the same, so the compiler does not build itself rightly.")
    out = Path(sys.argv[1])
    out.write_bytes(built[-1])
    out.chmod(0o755)
    print(f"{out}: a compiler that needs no engine")
