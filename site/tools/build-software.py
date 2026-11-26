"""Write the Kosika Software page.

``site/tools/software.kos`` asks ``std/software.kos`` for nine benches -- a
bolt, a bearing, a pulley, a gear pair and a resistor, then a pendulum, an
incline, a spring and a throw -- each a white-line 3D model with its own
motion, its numbers and its checks.
This script runs that program once and writes ``site/software.html``.

    python site/tools/build-software.py

Nothing here asks a model, and every model on the page is the same on every
build. A bench whose checks fail still says so on the page; a run that does
not return the page fails loudly and writes nothing.
"""

from __future__ import annotations

import sys

from kosika_page import ROOT, run_program

PROGRAM = ROOT / "site" / "tools" / "software.kos"
OUT = ROOT / "site" / "software.html"


def main() -> int:
    made = run_program(PROGRAM, "main")
    html = made.get("html") if isinstance(made, dict) else None
    if not isinstance(html, str) or "<canvas" not in html:
        print("the software program did not return its page", file=sys.stderr)
        return 1
    OUT.write_text(html, encoding="utf-8", newline="")
    print(f"wrote {OUT} ({len(html) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
