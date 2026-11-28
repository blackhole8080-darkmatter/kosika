"""Build site/science.html: Kosika Science, computed and drawn by Kosika.

The page is not typed into this file. ``site/tools/science-page.kos`` builds the
whole document — the law as one expression worked by ``std/math.kos``, the
charts and the notebook from ``std/science_lab.kos``, the 3D apparatus from
``std/software.kos``, and the chalkboard from ``std/designs.kos`` — and this
script runs that program and writes what it returns. Every figure on the page
carries the Kosika call that drew it and the hash of the program that made the
call.

    python site/tools/build-science.py

No model is asked anything, so this needs no key and gives the same page every
time.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kosika_page import ROOT, run_program  # noqa: E402

PROGRAM = ROOT / "site" / "tools" / "science-page.kos"
OUT = ROOT / "site" / "science.html"


def main() -> int:
    made = run_program(PROGRAM)

    OUT.write_text(made["page"], encoding="utf-8", newline="\n")
    print(
        f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes) "
        f"with {made['trials']} trials over {made['sweeps']} sweeps"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
