"""The holograms of Kosika's own agents and models (std/hologram_agents.kos)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("hologram_tool", ROOT / "tools" / "hologram.py")
assert SPEC and SPEC.loader
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


def test_facts_come_from_this_checkout() -> None:
    known = tool.facts()
    assert "coder" in known["helpers"] and "kosi" not in known["helpers"]
    assert known["parts"] == len(tool.PARTS)
    assert known["exam"] == 0


def test_a_page_opens_offline_and_stands_still_when_asked() -> None:
    page = tool.agent("anu")
    assert "http" not in page.split("</style>", 1)[1]
    assert "prefers-reduced-motion" in page
    for doing in ("RESTING", "LISTENING", "THINKING", "BUILDING", "ANSWERING"):
        assert f">{doing}</button>" in page
    assert "NOT A LIVE READING" in page


def test_a_score_shows_only_when_it_is_handed_in() -> None:
    assert "AFTER TRAINING" not in tool.agent("nirmata")
    assert "6 OF 20" in tool.agent("nirmata", ["6", "0", "20", "25 Dec 2026"])


def test_an_unknown_name_is_refused() -> None:
    with pytest.raises(SystemExit, match="There is no buddy"):
        tool.agent("buddy")
