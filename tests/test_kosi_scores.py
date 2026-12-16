"""Kosi's scoreboard reads the benchmarks' own results, compares each run
with the one before it, and starts a new run only through the gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kosika import kosi_gate, kosi_parts, kosi_scores
from kosika.kosi_gate import Gate, GateError


def card(folder: Path, label: str, when: str, builder: tuple[int, int], quick: bool = False, model: str = "qwen2.5-coder:3b"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{label}.json").write_text(json.dumps({
        "schema": "kosika.scorecard/v1", "label": label, "model": model, "quick": quick, "when": when,
        "suites": {"builder": {"ran": True, "passed": builder[0], "tasks": builder[1], "seconds": 900},
                   "kosi": {"ran": False, "why": ["no kosika-agents"]}}}), encoding="utf-8")


def test_each_suite_is_shown_beside_the_run_before_it(tmp_path):
    folder = tmp_path / "scorecard"
    card(folder, "dec08", "2026-12-08T21:00:00", (6, 40))
    card(folder, "dec09", "2026-12-09T21:00:00", (14, 40))
    card(folder, "dec09-quick", "2026-12-09T22:00:00", (2, 5), quick=True)
    rows = kosi_scores.scorecards(folder)
    assert {(r["suite"], r["passed"]) for r in rows} == {("builder", 6), ("builder", 14), ("builder", 2)}  # kosi did not run: left out, never 0
    got = kosi_scores.panel(rows=rows, models=[])
    titles = [i["title"] for i in got["items"]]
    assert titles[:2] == ["Builder (spec-eval): 2/5 (quick)", "Builder (spec-eval): 14/40"]
    assert titles[2].startswith(kosi_scores.NEW_PROBLEMS_TITLE)  # the new-problem entry is always last
    assert "up from 6/40 on 2026-12-08" in got["items"][1]["detail"]
    assert "first run" in got["items"][0]["detail"]  # a quick run is not compared with a full one
    assert got["actions"] == []  # no local model: nothing to start


def test_a_drop_is_marked(tmp_path):
    folder = tmp_path / "scorecard"
    card(folder, "a", "2026-12-08T21:00:00", (14, 40))
    card(folder, "b", "2026-12-09T21:00:00", (9, 40))
    item = kosi_scores.panel(rows=kosi_scores.scorecards(folder), models=["m"])["items"][0]
    assert item["state"] == "failed" and "down from 14/40" in item["detail"]


def test_kosika_ai_and_coder_results_are_read_from_kosika_agents(tmp_path):
    ai = tmp_path / "benchmarks" / "ai" / "results"
    ai.mkdir(parents=True)
    (ai / "2026-11-24-0549.json").write_text(json.dumps({"model": "router", "score": 15, "of": 20, "median_seconds": 12.5, "overclaims": 0}))
    (ai / "2026-11-25-1305.json").write_text(json.dumps({"model": "router", "score": 17, "of": 20, "median_seconds": 7.1, "overclaims": 1}))
    coder = tmp_path / "benchmarks" / "coder" / "results"
    coder.mkdir(parents=True)
    (coder / "20261031-112414-x.json").write_text(json.dumps({"model": "gpt-oss", "summary": {"1": {"passed": 2, "tasks": 4, "seconds": 300}}}))
    rows = kosi_scores.every_run(agents=tmp_path, scorecard_folder=tmp_path / "none")
    shown = {i["title"]: i["detail"] for i in kosi_scores.panel(rows=rows, models=[])["items"]}
    assert "up from 15/20" in shown["Kosika AI asks: 17/20"] and "1 overclaim(s)" in shown["Kosika AI asks: 17/20"]
    assert "Coder tasks: 2/4" in shown


def test_the_part_offers_a_gated_run_and_says_how_to_fill_it(monkeypatch, tmp_path):
    monkeypatch.setattr(kosi_scores, "every_run", lambda: [])
    monkeypatch.setattr(kosi_scores, "_models", lambda app: ["nomic-embed-text", "qwen2.5-coder:3b"][1:])
    monkeypatch.setattr(kosi_scores, "NEW_PROBLEMS", tmp_path / "none")
    got = kosi_parts.part(None, "scores")
    # with no other score, the part still lists the new-problem entry, as untested
    assert got["name"] == "Scores" and [i["title"] for i in got["items"]] == [kosi_scores.NEW_PROBLEMS_TITLE + ": UNTESTED"]
    assert got["actions"] == [{"label": "Run a quick scorecard", "action": "scores.run",
                               "params": {"model": "qwen2.5-coder:3b", "quick": True}}]


def test_a_scorecard_runs_only_on_a_yes_once_with_an_installed_model():
    ran = []
    gate = Gate(kosi_gate.studio_actions(object(), waiting=set, models=lambda: {"qwen2.5-coder:3b"},
                                         score=lambda m, q: ran.append((m, q)) or {"started": True}))
    for params in ({"model": "gpt-5", "quick": True}, {"model": "qwen2.5-coder:3b", "quick": "yes"}):
        with pytest.raises(GateError):
            gate.propose("scores.run", params)
    c = gate.propose("scores.run", {"model": "qwen2.5-coder:3b", "quick": True})
    assert c["touches"] == ["Ollama on this computer"] and "quick scorecard on qwen2.5-coder:3b" in c["ask"]
    no = gate.propose("scores.run", {"model": "qwen2.5-coder:3b", "quick": False})
    assert gate.answer(no["id"], False, no["action"], no["params"])["ran"] is False
    assert ran == []
    assert gate.answer(c["id"], True, c["action"], c["params"])["ran"] is True
    with pytest.raises(GateError):
        gate.answer(c["id"], True, c["action"], c["params"])
    assert ran == [("qwen2.5-coder:3b", True)]


def test_one_scorecard_at_a_time(monkeypatch):
    class Running:
        def poll(self):
            return None

    monkeypatch.setattr(kosi_scores, "_running", {})
    launched = []
    said = kosi_scores.start("m", True, launch=lambda args: launched.append(args) or Running())
    assert said["started"] and launched[0][-3:] == ["run", "m", "--quick"]
    with pytest.raises(RuntimeError):
        kosi_scores.start("m", False, launch=lambda args: launched.append(args) or Running())
    assert len(launched) == 1


def test_old_runs_are_historical_and_today_is_untested(tmp_path):
    card(tmp_path, "a", "2026-11-24T10:00:00", (6, 40))
    rows = kosi_scores.scorecards(tmp_path)
    old = kosi_scores.panel(rows=rows, models=[], today="2026-12-10")
    assert "HISTORICAL" in old["items"][0]["detail"]
    assert "UNTESTED" in old["told"]
    fresh = kosi_scores.panel(rows=rows, models=[], today="2026-11-24")
    assert "HISTORICAL" not in fresh["items"][0]["detail"]
    assert "UNTESTED" not in fresh["told"]


def test_new_problem_entry_is_untested_until_it_runs(tmp_path):
    item = kosi_scores.new_problem_item(tmp_path / "none", today="2026-12-10")
    assert item["title"] == kosi_scores.NEW_PROBLEMS_TITLE + ": UNTESTED"
    run = tmp_path / "first-run"
    run.mkdir()
    total = {k: {"passed": p, "of": 24, "calls": c} for k, p, c in (("A", 8, 24), ("B", 12, 50), ("C", 11, 50))}
    (run / "result.json").write_text(json.dumps({"total": total, "model": "qwen2.5-coder:3b",
                                                "ran_at": "2026-12-11T10:00:00", "uncertainty": "too small"}))
    fresh = kosi_scores.new_problem_item(tmp_path, today="2026-12-11")
    assert fresh["title"].endswith("A 8/24 · B 12/24 · C 11/24")
    assert "HISTORICAL" not in fresh["detail"] and "B 50" in fresh["detail"]
    later = kosi_scores.new_problem_item(tmp_path, today="2026-12-20")
    assert later["detail"].startswith("HISTORICAL")


def test_the_scores_part_carries_the_new_problem_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(kosi_scores, "NEW_PROBLEMS", tmp_path / "none")
    out = kosi_scores.panel(rows=[], models=[], today="2026-12-10")
    assert out["items"][-1]["title"].startswith(kosi_scores.NEW_PROBLEMS_TITLE)
