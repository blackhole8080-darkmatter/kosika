"""Kosi's briefing (kosika/kosi_watch.py): a read-only watcher.

It reads stand-ins here, so nothing on this computer is touched. The source
scan checks that the module never calls the gate, never runs an action and
never opens a network connection of its own."""

import ast
import datetime as dt
from pathlib import Path

from kosika import kosi_gate, kosi_parts, kosi_watch

NOW = dt.datetime(2026, 12, 12, 9, 30)


def brief(**over):
    readers = dict(waiting=lambda: [], morning_approved=lambda day: True,
                   failed_today=lambda day: [], scores=lambda: (True, []), jobs=lambda: [])
    readers.update(over)
    return kosi_watch.briefing(NOW, **readers)


def test_quiet_day_needs_nothing_and_says_what_is_not_read():
    got = brief()
    assert got["need"] == 0 and got["items"] == []
    assert got["told"].startswith("Nothing needs you right now.")
    assert kosi_watch.NOT_READ in got["told"]  # pull requests are said to be unread


def test_one_waiting_run_offers_keep_with_its_exact_run():
    got = brief(waiting=lambda: ["2026-12-12-1"])
    item = got["items"][0]
    assert item["action"] == {"label": "Keep it", "action": "coders.keep", "params": {"run": "2026-12-12-1"}}
    assert got["need"] == 1


def test_many_waiting_runs_offer_keep_all_with_exactly_those_runs():
    runs = ["b", "a", "c"]
    item = brief(waiting=lambda: runs)["items"][0]
    assert item["action"]["action"] == "coders.keep_all"
    assert item["action"]["params"] == {"runs": runs}


def test_every_suggestion_is_an_allowlisted_gate_action_with_valid_params():
    got = brief(waiting=lambda: ["r1", "r2"], scores=lambda: (False, ["qwen2.5-coder:3b"]),
                morning_approved=lambda day: False,
                failed_today=lambda day: [{"title": "draw a cat", "state": "failed"}])
    acts = [i["action"] for i in got["items"] if "action" in i]
    assert {a["action"] for a in acts} == {"coders.keep_all", "scores.run"}
    allowed = {a.name for a in kosi_gate.studio_actions(None, waiting=lambda: {"r1", "r2"}, models=lambda: {"qwen2.5-coder:3b"})}
    for a in acts:
        assert set(a) == {"label", "action", "params"}
        assert a["action"] in allowed
    # the briefing never offers to start coders: that is yours to ask for
    assert all(a["action"] != "coders.start" for a in acts)
    # scores are a suggestion, not a need: runs, morning plan and failed asks are
    assert got["need"] == 3


def test_failed_asks_and_unread_morning_plan_are_said():
    got = brief(morning_approved=lambda day: None, failed_today=lambda day: [{"title": "x"}, {"title": "y"}])
    titles = [i["title"] for i in got["items"]]
    assert "Today's morning plan could not be read" in titles
    assert "2 ask(s) failed today" in titles


def test_historical_scores_without_ollama_offer_no_run():
    item = brief(scores=lambda: (False, []))["items"][0]
    assert item["title"] == "Scores are historical" and "action" not in item
    assert "untested" in item["detail"]


def test_briefing_is_a_part_kosi_can_open(monkeypatch):
    monkeypatch.setattr(kosi_watch, "briefing", lambda: {"told": "t", "items": [{"title": "a"}], "need": 1, "at": ""})
    got = kosi_parts.part(None, "briefing")
    assert got["name"] == "Briefing" and got["need"] == 1 and got["count"] == 1
    assert "briefing" in dict(kosi_parts.PARTS) and "briefing" in kosi_parts.EMPTY
    kos = (Path(kosi_parts.__file__).parent / "app_assets" / "kosi_studio.kos").read_text(encoding="utf-8")
    assert 'view: "briefing"' in kos
    go = (Path(kosi_parts.__file__).parents[1] / "desktop" / "kosi" / "studio.go").read_text(encoding="utf-8")
    assert '{"briefing", "Briefing"}' in go


def test_source_only_reads():
    tree = ast.parse(Path(kosi_watch.__file__).read_text(encoding="utf-8"))
    imported, called = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported |= {a.name for a in node.names} | {node.module or ""}
        elif isinstance(node, ast.Call):
            f = node.func
            called.add(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
    # what it reads with: only these modules, never the gate, never a socket
    assert imported <= {"", "__future__", "annotations", "datetime", "typing", "Any", "Callable",
                        "coders", "morning", "kosi_jobs", "kosi_memory", "kosi_scores", "nexus_activity", "recap"}, imported
    # from the Nexus journal, only its reader: never what writes or clears it
    assert not imported & {"remember", "clear"}, imported
    # it never acts: no keep, no start, no write, no process, no open
    assert not called & {"keep", "keep_all", "start", "propose", "answer", "run", "open",
                         "write_text", "write_bytes", "system", "Popen", "urlopen", "post"}, called


# ------------------------------------------------ Kosi's thinking, drawn by Designs

def test_kosi_thinking_is_drawn_by_kosika_designs():
    from kosika import kosi_door

    answer = {"plan": {"tools": ["Studio", "Research"], "on": [True, False], "by": "word rules"},
              "steps": [{"label": "read the ask", "ms": 3.4}], "actions": [{"action": "coders.keep_all"}]}
    art = kosi_door.think_art("keep all that passed", answer)
    svg = art["svg"]
    assert svg.startswith("<svg") and "Research" in svg and "1 not connected" in svg
    assert "asking you first" in svg and "#f5b544" in svg  # where Kosi is now: the one amber
    assert "3 ms" in svg  # real step times, never made up
    src = (Path(kosi_door.__file__).parent / "app_assets" / "kosi_think_art.kos").read_text(encoding="utf-8")
    assert 'import "std/designs_line.kos"' in src  # drawn by Kosika Designs, not the window


def test_a_failed_step_is_drawn_failed_and_nothing_is_amber_when_done():
    from kosika import kosi_door

    art = kosi_door.think_art("draw x", {"plan": {"tools": ["Designs"], "on": [True]}, "error": "no",
                                         "steps": [{"label": "drew", "ms": 9}]})
    assert "#f5b544" not in art["svg"] and "#ff6b6b" in art["svg"]


def test_inside_the_orb_the_thinking_is_a_ring_round_an_empty_middle():
    from kosika import kosi_door

    art = kosi_door.think_art("x", {"plan": {"tools": ["Studio"], "on": [True]}, "steps": [{"label": "a", "ms": 1}]}, thinking=True)
    box = [float(v) for v in art["svg"].split('viewBox="')[1].split('"')[0].split()]
    assert box[0] < 0 < box[0] + box[2] and box[1] < 0 < box[1] + box[3]  # centred on the nucleus
    row = kosi_door.think_art("x", {"plan": {"tools": ["Studio"], "on": [True]}, "steps": []}, form="row")
    assert row["svg"] != art["svg"]
