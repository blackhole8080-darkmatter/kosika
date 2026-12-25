"""Write a hologram page from a plain ask.

    python tools/hologram.py "a gearbox" gearbox.html
    python tools/hologram.py --maya

The page is one file: it opens offline and carries its own lettering. --maya
works out the machine on MayaOS's desktop again and puts it in its page.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = ROOT / "examples" / "hologram"
MAYA = ROOT / "kosika" / "app_assets" / "mayaos.html"
START, END = "<!-- hologram: made by tools/hologram.py -->\n", "\n<!-- /hologram -->"
FONT = ROOT / "kosika" / "app_assets" / "fonts" / "ShareTechMono.ttf"


def run(program: str, ask: dict[str, str]) -> dict[str, Any]:
    """What one of the Kosika programs beside this answers."""

    with tempfile.TemporaryDirectory() as folder:
        asked = Path(folder) / "ask.json"
        asked.write_text(json.dumps({"ask": ask}), encoding="utf-8")
        ran = subprocess.run(
            [sys.executable, "-m", "kosika.cli", "run", str(PROGRAMS / program)]
            + ["--input", str(asked), "--json"],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
        )
    if ran.returncode:
        raise SystemExit(ran.stderr.strip() or "Kosika could not draw it")
    answer: dict[str, Any] = json.loads(ran.stdout)
    return answer


def hologram(ask: str) -> str:
    """The page for an ask."""

    letters = base64.b64encode(FONT.read_bytes()).decode("ascii")
    font = f"data:font/ttf;base64,{letters}"
    page = run("hologram.kos", {"text": ask, "font": font})
    if page["problems"]:
        raise SystemExit("; ".join(page["problems"]))
    return str(page["html"])


def maya(page: str) -> str:
    """MayaOS's page with its machine worked out again."""

    before, rest = page.split(START, 1)
    after = rest.split(END, 1)[1]
    part = run("maya_machine.kos", {"name": "station"})["html"]
    return f"{before}{START}{part}{END}{after}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ask", nargs="?", help='such as "a fusion reactor"')
    parser.add_argument("out", nargs="?", type=Path, help="the page to write")
    parser.add_argument("--maya", action="store_true", help="renew MayaOS's machine")
    args = parser.parse_args()
    if args.maya:
        out, text = MAYA, maya(MAYA.read_text(encoding="utf-8"))
    elif args.ask and args.out:
        out, text = args.out, hologram(args.ask)
    else:
        parser.error("say what to draw and where, or --maya")
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
