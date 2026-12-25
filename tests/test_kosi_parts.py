"""Kosi reads Studio's parts (kosika/kosi_parts.py) in one shape."""

from __future__ import annotations

import re
from pathlib import Path

from kosika import kosi_parts


class FakeApp:
    def home(self):
        return {"look": {"greeting": "Good evening", "line": "The swarm is resting.", "cards": [{"title": "At work now", "line": "No agent is working."}]}}

    def coders(self):
        return {"told": "2 runs today", "runs": [{"run": "20261209-1", "agent": "Shilpi", "request": "add Text.initials", "result": "passed", "why": "", "seconds": 40}, {"run": "20261209-2", "agent": "Setu", "request": "add mean", "result": "", "seconds": 5}], "todo": {"items": [{"text": "add median", "state": "open"}]}, "can_start": True}

    def overview(self):
        return {"root": "/r", "can_run": False, "agents": [{"id": "a.kos", "title": "a", "about": "does a"}]}

    def kosi_runs(self):
        return [{"agent": "a.kos", "path": Path("/r/runs/1.jsonl")}]

    def brain_page(self):
        raise RuntimeError("brain store locked")

    def services(self):
        return {"file": "", "services": [{"name": "router", "state": "running"}, {"name": "digest", "state": "paused"}]}

    def morning(self):
        return {"summary": "A plan.", "steps": [{"title": "Study", "detail": "20 min"}]}

    def mcp_tools(self):
        return {"servers": []}

    def skills(self):
        return {"places": [{"id": "x", "title": "examples", "agents": ["a", "b"], "skills": []}]}


def test_every_part_has_one_shape():
    app = FakeApp()
    for view in ("home", "coders", "agents", "runs", "services", "study", "tools", "skills"):
        got = kosi_parts.part(app, view)
        assert set(got) >= {"view", "name", "told", "items", "count"}, view
        assert got["count"] == len(got["items"])
        for row in got["items"]:
            assert set(row) - {"action", "trace"} == {"title", "detail", "state"}, (view, row)


def test_rows_carry_state():
    coders = kosi_parts.part(FakeApp(), "coders")
    assert [r["state"] for r in coders["items"]] == ["passed", "working", ""]
    assert coders["items"][0]["title"] == "Shilpi: add Text.initials"
    services = kosi_parts.part(FakeApp(), "services")
    assert [r["state"] for r in services["items"]] == ["on", "off"]


def test_coders_offer_keep_and_start_and_ask_first(monkeypatch):
    monkeypatch.setattr(kosi_parts, "_waiting_runs", lambda: {"20261209-1"})
    coders = kosi_parts.part(FakeApp(), "coders")
    keep = coders["items"][0]["action"]
    assert keep["action"] == "coders.keep" and keep["params"] == {"run": "20261209-1"} and "path" not in keep
    # The question comes from Studio's approval gate, not from the part.
    from kosika.kosi_gate import Gate, studio_actions

    gate = Gate(studio_actions(FakeApp(), waiting=lambda: {"20261209-1"}))
    assert "Nothing is merged" in gate.propose(keep["action"], keep["params"])["ask"]
    assert "action" not in coders["items"][1]  # still working: nothing to keep
    assert [a["action"] for a in coders["actions"]] == ["coders.start"]  # one waits: no Keep all
    assert all("ask" not in a and "path" not in a for a in coders["actions"])
    monkeypatch.setattr(kosi_parts, "_waiting_runs", lambda: {"20261209-1", "older-run"})
    coders = kosi_parts.part(FakeApp(), "coders")
    assert coders["actions"][0]["label"] == "Keep all 2 that passed"
    assert coders["actions"][0]["params"] == {"runs": ["20261209-1", "older-run"]}  # the card names the exact runs
    assert kosi_parts.part(FakeApp(), "agents")["actions"] == []


def test_a_part_that_fails_says_why():
    got = kosi_parts.part(FakeApp(), "brain")
    assert got["items"] == [] and "brain store locked" in got["told"] and got["error"]


def test_unknown_part():
    got = kosi_parts.part(FakeApp(), "nope")
    assert got["error"] == "unknown part" and got["count"] == 0


def test_parts_match_kosi_studio_kos():
    src = (Path(kosi_parts.__file__).parent / "app_assets" / "kosi_studio.kos").read_text(encoding="utf-8")
    views = set(re.findall(r'view: "([a-z]+)", name:', src))
    assert views == {v for v, _ in kosi_parts.PARTS}


def test_cosmos_is_worked_out_by_kosika_and_kept(tmp_path, monkeypatch):
    from kosika import kosi_door, kosi_parts

    monkeypatch.setattr(kosi_door, "kosi_home", lambda: tmp_path)
    monkeypatch.setattr(kosi_parts, "_cosmos", None)
    sky = kosi_parts.cosmos()
    assert "error" not in sky, sky
    assert len(sky["stars"]) == 2400 and all(len(s) == 8 for s in sky["stars"])
    assert sky["web"] and sky["galaxies"] and sky["ring"] and sky["trail"]
    assert list(tmp_path.glob("cosmos-*.json"))
    # kept: a second call reads the copy, not Kosika
    monkeypatch.setattr(kosi_parts, "_cosmos", None)
    monkeypatch.setattr(kosi_door, "run_kos", lambda *a, **k: {"error": "should not run"})
    assert kosi_parts.cosmos()["stars"] == sky["stars"]


def test_the_sun_has_a_sphere_for_every_helper_and_is_kept(tmp_path, monkeypatch):
    from kosika import kosi_door, kosi_parts

    monkeypatch.setattr(kosi_door, "kosi_home", lambda: tmp_path)
    monkeypatch.setattr(kosi_parts, "_suns", {})
    sun = kosi_parts.sun(["Coach", "Doctor"])
    assert "error" not in sun, sun
    assert sun["problems"] == [] and len(sun["forms"]) == len(sun["states"]) == 5
    assert len(sun["moons"]) == len(sun["ways"]) == 2 and sun["helpers"] == ["Coach", "Doctor"]
    # kept: other names for as many helpers do not run Kosika again
    monkeypatch.setattr(kosi_parts, "_suns", {})
    monkeypatch.setattr(kosi_door, "run_kos", lambda *a, **k: {"error": "should not run"})
    again = kosi_parts.sun(["Desk", "Doctor"])
    assert again["forms"] == sun["forms"] and again["helpers"] == ["Desk", "Doctor"]


def test_only_helpers_kosi_can_hand_a_job_to_are_named(monkeypatch):
    from kosika.kosi_helpers import Helpers

    helpers = Helpers(None)
    monkeypatch.setattr(helpers, "here", lambda: {"doctor": "1", "coach": "2", "kosi": "3", "my_own_agent": "4"})
    assert helpers.names() == ["Coach", "Doctor"]


def test_nexus_engine_has_a_ring_for_every_part_and_is_kept(tmp_path, monkeypatch):
    from kosika import kosi_door, kosi_parts

    monkeypatch.setattr(kosi_door, "kosi_home", lambda: tmp_path)
    monkeypatch.setattr(kosi_parts, "_nexus", None)
    body = kosi_parts.nexus_engine()
    assert "error" not in body, body
    assert len(body["rings"]) == len(kosi_parts.PARTS)
    assert {line[0] for line in body["lines"]} == set(range(len(kosi_parts.PARTS)))
    monkeypatch.setattr(kosi_parts, "_nexus", None)
    monkeypatch.setattr(kosi_door, "run_kos", lambda *a, **k: {"error": "should not run"})
    assert kosi_parts.nexus_engine()["core"] == body["core"]


def test_every_part_says_what_it_holds_when_empty():
    from kosika import kosi_parts

    assert set(kosi_parts.EMPTY) == {view for view, _ in kosi_parts.PARTS}
    assert all(line.strip() for line in kosi_parts.EMPTY.values())
