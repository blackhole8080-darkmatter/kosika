"""Write a hologram page from a plain ask.

    python tools/hologram.py "a gearbox" gearbox.html
    python tools/hologram.py --agent kosi kosi.html
    python tools/hologram.py --maya

The page is one file: it opens offline and carries its own lettering. --agent
draws one of Kosika's own: kosi, nexus, maya, acharya, nirmata, anu, or family
for all of them. --exam RIGHT BEFORE OF DATE puts Nirmata's last exam on its
page. --maya works out the machine on MayaOS's desktop again and puts it in its
page.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kosika.kosi_parts import PARTS  # noqa: E402

AGENTS = ["kosi", "nexus", "maya", "acharya", "nirmata", "anu", "family"]
PROGRAMS = ROOT / "examples" / "hologram"
MAYA = ROOT / "kosika" / "app_assets" / "mayaos.html"
START, END = "<!-- hologram: made by tools/hologram.py -->\n", "\n<!-- /hologram -->"
FONT = ROOT / "kosika" / "app_assets" / "fonts" / "ShareTechMono.ttf"


HELPERS = ROOT / "kosika" / "app_assets" / "kosi_helpers.kos"
CALLS = 1_000_000  # the agents' spheres take more than the usual 10,000


def run(program: str, ask: dict[str, Any]) -> dict[str, Any]:
    """What one of the Kosika programs beside this answers."""

    with tempfile.TemporaryDirectory() as folder:
        asked = Path(folder) / "ask.json"
        asked.write_text(json.dumps({"ask": ask}), encoding="utf-8")
        ran = subprocess.run(
            [sys.executable, "-m", "kosika.cli", "run", str(PROGRAMS / program)]
            + ["--input", str(asked), "--json", "--max-function-calls", str(CALLS)],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
        )
    if ran.returncode:
        raise SystemExit(ran.stderr.strip() or "Kosika could not draw it")
    answer: dict[str, Any] = json.loads(ran.stdout)
    return answer


def drawn(program: str, ask: dict[str, Any]) -> str:
    """The page a program makes, with its lettering inside."""

    letters = base64.b64encode(FONT.read_bytes()).decode("ascii")
    page = run(program, {**ask, "font": f"data:font/ttf;base64,{letters}"})
    if page["problems"]:
        raise SystemExit("; ".join(page["problems"]))
    return str(page["html"])


def hologram(ask: str) -> str:
    """The page for an ask."""

    return drawn("hologram.kos", {"text": ask})


def facts(exam: list[str] | None = None) -> dict[str, Any]:
    """What this checkout knows: Kosi's helpers, Studio's parts, an exam."""

    named = re.findall(r'\{helper: "(\w+)", title:', HELPERS.read_text(encoding="utf-8"))
    right, before, of, when = exam or ["0", "0", "0", ""]
    return {
        "helpers": sorted(set(named) - {"kosi"}),
        "parts": len(PARTS),
        "exam": int(of),
        "right": int(right),
        "before": int(before),
        "when": when.replace(" ", "_").upper(),
    }


def agent(name: str, exam: list[str] | None = None) -> str:
    """The page of one of Kosika's own agents or models."""

    if name not in AGENTS:
        raise SystemExit(f"There is no {name}. Pick one of: {', '.join(AGENTS)}")
    return drawn("agents.kos", {"name": name, "facts": facts(exam)})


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
    parser.add_argument("--agent", action="store_true", help="draw an agent by name")
    parser.add_argument("--exam", nargs=4, metavar=("RIGHT", "BEFORE", "OF", "DATE"))
    args = parser.parse_args()
    if args.maya:
        out, text = MAYA, maya(MAYA.read_text(encoding="utf-8"))
    elif args.agent and args.ask and args.out:
        out, text = args.out, agent(args.ask, args.exam)
    elif args.ask and args.out:
        out, text = args.out, hologram(args.ask)
    else:
        parser.error("say what to draw and where, or --maya")
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
