"""Score how well Kosi chooses a helper, on the asks in exam.json.

    python benchmarks/helpers/run.py --agents PATH/TO/kosika-agents [--picker kosi|words] [--model off|unsure|all]

`words` is Studio's older picker with no model (kosika.app.App.route), kept
as the thing to beat. `kosi` is what Kosi's window does. Nothing is run:
only the choice is scored, and code marks it, not a model.

--model unsure puts the asks Kosi is unsure of to the model Studio would use
(the one it was started with, else the free router), as Kosi's window does. --model all puts every
ask to it, to show what the model alone is worth.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))


def words_picker(agents: Path) -> Callable[[str], str]:
    from kosika.app import App

    app = App(agents)
    return lambda ask: Path(app.route(ask)["agent"]).parent.name


def kosi_picker(agents: Path, model: str = "off") -> Callable[[str], str]:
    from kosika import kosi_door, kosi_helpers
    from kosika.app import App

    here = set(kosi_helpers.found(agents))
    app = App(agents)
    if model != "off" and kosi_door.thinker(app) is None:
        raise SystemExit("No model is running: start Kosika's model router first.")

    def pick(ask: str) -> str:
        chosen = {"unsure": True} if model == "all" else kosi_helpers.choose(ask, here)
        if chosen.get("unsure") and model != "off":
            began = time.perf_counter()
            chosen = kosi_helpers.sort_unsure(ask, here, [], kosi_door.thinker(app))  # a fresh time budget for each ask
            print(f"  model, {time.perf_counter() - began:.1f} s: {chosen.get('why', '')}")
        if chosen.get("unsure"):
            return "unsure"  # Studio puts these to a model; here they miss
        return "+".join(job["helper"] for job in chosen["jobs"]) or "kosi"

    return pick


def score(pick: Callable[[str], str], asks: list[dict]) -> list[dict]:
    rows = []
    for item in asks:
        got = pick(item["ask"])
        rows.append({"ask": item["ask"], "to": item["to"], "got": got, "ok": got in item["to"]})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agents", default=os.environ.get("KOSIKA_AGENTS_HOME", ""), help="the kosika-agents folder")
    parser.add_argument("--picker", choices=("kosi", "words"), default="kosi")
    parser.add_argument("--model", choices=("off", "unsure", "all"), default="off")
    parser.add_argument("--exam", default=str(HERE / "exam.json"))
    given = parser.parse_args()
    agents = Path(given.agents) / "agents"
    if not agents.is_dir():
        parser.error("name the kosika-agents folder with --agents")
    exam = json.loads(Path(given.exam).read_text(encoding="utf-8"))
    rows = score(kosi_picker(agents, given.model) if given.picker == "kosi" else words_picker(agents), exam["asks"])
    for row in rows:
        print(("ok    " if row["ok"] else "WRONG ") + row["ask"] + " -> " + row["got"]
              + ("" if row["ok"] else "   (wanted " + " or ".join(row["to"]) + ")"))
    right = sum(row["ok"] for row in rows)
    unsure = sum(row["got"] == "unsure" for row in rows)
    if unsure:
        print(f"unsure: {unsure}, so handed to the wrong helper or kept wrongly: {len(rows) - right - unsure}")
    print(f"{given.picker}: {right} of {len(rows)} (pass mark {exam['pass_mark']})")
    return 0 if right >= exam["pass_mark"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
