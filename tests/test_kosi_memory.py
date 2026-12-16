"""Kosi's memory: every answered ask is kept on the Brain's timeline, the
next one is planned with it in view, and the memory panel reads it back."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kosika import kosi_memory, kosi_parts

NOON = 1_765_000_000.0  # a fixed moment, so the session and times are known


@pytest.fixture(autouse=True)
def homes(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_BRAIN_MEMORY", str(tmp_path / "brain"))
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    return tmp_path


def fake_ask(tool="Designs", made=None, steps=2):
    def ask(text, **kwargs):
        emit = kwargs.get("emit")
        listed = []
        for i in range(steps):
            step = {"label": f"step {i}", "ms": 1}
            listed.append(step)
            if emit:
                emit({"step": step})
        key = {"Designs": "design", "Code helper": "code"}.get(tool, "research")
        return {"plan": {"tools": [tool], "by": "word rules", "why": "3 design words"}, "tool": tool,
                key: made if made is not None else {"name": "spiral"}, "steps": listed}
    return ask


def timeline(home: Path) -> dict:
    return json.loads((home / "brain" / "timeline.json").read_text(encoding="utf-8"))


def test_an_answered_ask_is_kept_on_the_timeline(homes):
    answer = kosi_memory.remembered_ask("draw a spiral of circles", fake_ask(), now=NOON)
    kept = timeline(homes)
    assert len(kept) == 1
    episode = next(iter(kept.values()))
    assert episode["part"] == "kosi"
    assert episode["ask"] == "draw a spiral of circles"
    assert episode["session"] == kosi_memory.session(NOON)
    assert "planned Designs by word rules" in episode["did"]
    assert answer["kept"]["seq"] == 1
    labels = [s["label"] for s in answer["steps"]]
    assert labels[0].startswith("brain_core.kos: the Brain recalled 0 past asks")
    assert labels[-1].startswith("brain_core.kos: Kosika kept episode 1")


def test_nothing_is_kept_as_passed_without_a_check(homes):
    kosi_memory.remembered_ask("write a program that sorts", fake_ask("Code helper", {"name": "sort"}), now=NOON)
    assert next(iter(timeline(homes).values()))["outcome"] == "unchecked"
    assert kosi_memory.outcome({"tool": "Code helper", "code": {"passed": True}}) == ("unchecked", "none")


def test_a_failed_tool_is_kept_as_failed(homes):
    kosi_memory.remembered_ask("research quantum dots", fake_ask("Research", {"error": "not connected"}), now=NOON)
    episode = next(iter(timeline(homes).values()))
    assert (episode["outcome"], episode["checked_by"]) == ("failed", "run")


def test_the_next_day_recalls_a_past_ask_like_it(homes):
    kosi_memory.remembered_ask("draw a spiral of circles", fake_ask(), now=NOON)
    answer = kosi_memory.remembered_ask("draw circles in a spiral", fake_ask(), now=NOON + 86_400)
    found = answer["recalled"]["episodes"]
    assert [e["ask"] for e in found] == ["draw a spiral of circles"]
    assert "nearest: 'draw a spiral of circles' (unchecked)" in answer["steps"][0]["label"]


def test_the_same_day_is_one_talk_in_working_memory(homes):
    kosi_memory.remembered_ask("draw a spiral of circles", fake_ask(), now=NOON)
    answer = kosi_memory.remembered_ask("now make it bigger", fake_ask(), now=NOON + 60)
    assert len(answer["recalled"]["working"]) == 1
    assert "1 earlier turn(s) today" in answer["steps"][0]["label"]


def test_the_live_window_hears_the_recall_first(homes):
    heard = []
    kosi_memory.remembered_ask("draw a spiral", fake_ask(), now=NOON, emit=heard.append)
    assert heard[0]["step"]["label"].startswith("brain_core.kos: the Brain recalled")
    assert [h["step"]["label"] for h in heard[1:3]] == ["step 0", "step 1"]


def test_a_brain_that_cannot_be_read_never_stops_the_answer(homes):
    (homes / "brain").mkdir(parents=True)
    (homes / "brain" / "timeline.json").write_text("not json", encoding="utf-8")
    answer = kosi_memory.remembered_ask("draw a spiral", fake_ask(), now=NOON)
    assert answer["tool"] == "Designs"
    assert answer["steps"][0]["label"].startswith("brain_core.kos: the Brain could not be read")
    assert "could not keep" in answer["steps"][-1]["label"]


def test_the_memory_panel_reads_the_timeline_talk_and_lessons(homes):
    kosi_memory.remembered_ask("draw a spiral of circles", fake_ask(), now=NOON)
    kosi_memory.remembered_ask("research quantum dots", fake_ask("Research", {"error": "x"}), now=NOON + 60)
    lessons = homes / "kosi" / "memory"
    lessons.mkdir(parents=True)
    (lessons / "brain.json").write_text(json.dumps({"lesson:1": {"kind": "lesson", "topic": "draw a cat", "text": "Designs"}}), encoding="utf-8")
    got = kosi_memory.panel(now=NOON + 120)
    assert got["told"].startswith("2 episodes kept (0 passed, 1 failed, 1 unchecked), 2 turn(s) in today's talk, 1 lesson(s)")
    titles = [i["title"] for i in got["items"]]
    assert titles == ["research quantum dots", "draw a spiral of circles", "Lesson: draw a cat"]
    assert got["items"][0]["state"] == "failed"


def test_an_empty_memory_says_how_it_fills(homes):
    got = kosi_parts.part(None, "memory")
    assert got["name"] == "Memory" and got["items"] == []
    assert got["told"].startswith("Nothing kept yet.")
    assert got["empty"] == kosi_parts.EMPTY["memory"]
    assert {"view": "memory", "name": "Memory"} in kosi_parts.parts()


# -- the Brain changes the plan ---------------------------------------------

from kosika import kosi_door  # noqa: E402


def test_an_ask_with_no_sign_is_planned_like_a_past_ask(homes):
    first = kosi_memory.remembered_ask("draw volcano eruption layers", kosi_door.ask, now=NOON)
    assert first["plan"]["tools"] == ["Designs"] and first["plan"]["by"] == "word rules"
    # the next day, the same topic with no design word: word rules give no sign
    later = kosi_memory.remembered_ask("volcano eruption layers", kosi_door.ask, now=NOON + 86_400)
    assert later["plan"]["tools"] == ["Designs"]
    assert later["plan"]["by"] == "Brain memory"
    assert any("plans like the past ask 'draw volcano eruption layers'" in s["label"] for s in later["steps"])


def test_word_rules_and_lessons_still_come_first(homes):
    past = [{"ask": "tell me about volcanoes", "did": "planned Designs by word rules; 3 steps ran", "outcome": "unchecked"}]
    answer = kosi_door.ask("tell me about volcanoes", past=past)
    assert answer["plan"]["tools"] == ["Research"] and answer["plan"]["by"] != "Brain memory"


def test_a_past_failure_is_never_copied_and_is_said(homes):
    failed = [{"ask": "volcano eruption layers", "did": "planned Designs by word rules; 2 steps ran", "outcome": "failed"}]
    answer = kosi_door.ask("volcano eruption layers", past=failed)
    assert answer["plan"]["by"] != "Brain memory"
    research_failed = [{"ask": "volcano eruption layers", "did": "planned Research by default; 1 step ran", "outcome": "failed"}]
    answer = kosi_door.ask("volcano eruption layers", past=research_failed)
    assert any(s["label"].startswith("brain_core.kos: careful, Research failed") for s in answer["steps"])


def test_tool_of_reads_what_was_kept():
    assert kosi_door.tool_of({"did": "planned Code helper, Designs by word rules (x); 3 steps ran"}) == "Code helper"
    assert kosi_door.tool_of({"did": "wrote it"}) == ""
