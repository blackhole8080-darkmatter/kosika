"""Proposals in Studio: what is wrong or unchecked now, ranked by
kosika-agents' proposer (agents/proposer/main.kos), which only proposes.

The proposer reads lines that start with FAIL:, untested:, gap: or todo:.
Studio writes those lines from what it can see for real:

  FAIL:      an agent's test that failed in the last test sweep, or an
             agent program that does not check
  untested:  a Studio part Kosi lists as not connected, and each item on
             the "Untested:" line of an agent's skill page
             (kosika-agents skills/NAME/SKILL.md)
  gap:       an agent program with no tests

The test sweep runs every agent's tests (several minutes on a laptop), in
the background, one at a time; its result is kept in
~/.kosika/proposals-tests.json, so the page reads the last sweep and says
when it ran. Nothing here changes code, runs an agent's main or sends
anything: Aryan decides what to do with a proposal.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from .agents_home import agents_home


def store() -> Path:
    """Where the last sweep is kept; KOSIKA_PROPOSALS_STORE moves it."""
    return Path(os.environ.get("KOSIKA_PROPOSALS_STORE") or Path.home() / ".kosika" / "proposals-tests.json")

_sweep_lock = threading.Lock()
_sweep: dict[str, Any] = {"running": False, "done": 0, "of": 0, "now": ""}


def proposer_program() -> Path:
    return agents_home() / "agents" / "proposer" / "main.kos"


def last_sweep() -> dict[str, Any] | None:
    try:
        said = json.loads(store().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return said if isinstance(said, dict) and isinstance(said.get("agents"), list) else None


def sweep_state() -> dict[str, Any]:
    with _sweep_lock:
        return dict(_sweep)


def run_sweep(agents: list[tuple[str, Path]]) -> dict[str, Any]:
    """Every agent's tests, one program at a time; kept in store()."""

    from .app import _loaded
    from .testing import run_tests

    began = time.time()
    found: list[dict[str, Any]] = []
    with _sweep_lock:
        _sweep.update(running=True, done=0, of=len(agents), now="")
    try:
        for index, (title, path) in enumerate(agents):
            with _sweep_lock:
                _sweep.update(done=index, now=title)
            try:
                results = [r.to_dict() for r in run_tests(_loaded(path))]
                found.append({"agent": title, "tests": len(results),
                              "failed": [{"name": r["name"], "message": r["message"]} for r in results if not r["passed"]]})
            except Exception as exc:  # noqa: BLE001 - a program that does not load is itself a finding
                found.append({"agent": title, "tests": 0, "error": str(exc).splitlines()[0][:200], "failed": []})
        kept = {"when": time.strftime("%Y-%m-%d %H:%M", time.localtime(began)),
                "seconds": round(time.time() - began), "agents": found}
        store().parent.mkdir(parents=True, exist_ok=True)
        store().write_text(json.dumps(kept, indent=1), encoding="utf-8")
        return kept
    finally:
        with _sweep_lock:
            _sweep.update(running=False, done=len(agents), now="")


def start_sweep(agents: list[tuple[str, Path]]) -> bool:
    """Starts the sweep in the background; False when one is running."""

    with _sweep_lock:
        if _sweep["running"]:
            return False
        _sweep.update(running=True, done=0, of=len(agents), now="")
    threading.Thread(target=run_sweep, args=(agents,), daemon=True, name="kosika-test-sweep").start()
    return True


def skill_untested() -> list[str]:
    """The "Untested:" items each agent's skill page owns up to."""

    found: list[str] = []
    for page in sorted((agents_home() / "skills").glob("*/SKILL.md")):
        try:
            text = page.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("Untested:"):
                # Split on commas outside brackets: "a (none, here), b" is two.
                depth, part, items = 0, "", []
                for ch in line[len("Untested:"):].strip().rstrip("."):
                    depth += (ch == "(") - (ch == ")")
                    if ch == "," and depth == 0:
                        items.append(part)
                        part = ""
                    else:
                        part += ch
                items.append(part)
                found += [f"{page.parent.name}: {item.strip()}" for item in items if item.strip()]
    return found


def evidence(described: list[dict[str, Any]], caps: list[dict[str, Any]], sweep: dict[str, Any] | None,
             untested: list[str] | None = None) -> list[str]:
    """The proposer's input, one finding per line, each from something real."""

    lines: list[str] = []
    for item in sweep["agents"] if sweep else []:
        for failed in item.get("failed", []):
            lines.append(f"FAIL: {item['agent']}: test '{failed['name']}' fails")
        if item.get("error"):
            lines.append(f"FAIL: {item['agent']} does not load: {item['error']}")
    swept = {item["agent"] for item in sweep["agents"]} if sweep else set()
    for agent in described:
        if agent.get("error") and agent["title"] not in swept:
            lines.append(f"FAIL: {agent['title']} does not check: {str(agent['error']).splitlines()[0][:160]}")
        elif not agent.get("error") and not agent.get("tests"):
            lines.append(f"gap: {agent['title']} has no tests")
    for cap in caps:
        if not cap.get("on"):
            lines.append(f"untested: {cap['name']} is not connected in Studio")
    lines += [f"untested: {item}" for item in untested or []]
    return lines


def propose(lines: list[str]) -> dict[str, Any]:
    """Runs the proposer on the lines. It has no model, tool or memory."""

    program = proposer_program()
    if not program.is_file():
        return {"said": "", "error": f"The proposer is not here: {program}. It comes with kosika-agents."}
    from .checker import check
    from .modules import load_program
    from .runtime import run

    loaded = load_program(program)
    check(loaded)
    said = run(loaded, "main", None, inputs={"msg": {"text": "\n".join(lines)}})
    return {"said": str(said.get("text", "")), "error": ""}
