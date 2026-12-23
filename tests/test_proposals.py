"""Studio's Proposals page: the proposer is fed only real findings, and
the test sweep keeps its result on disk."""

from __future__ import annotations

import json

from kosika import proposals

PROPOSER = """record Msg { text: Text }
record Said { text: Text }
workflow main(msg: Msg) -> Said {
  said = {text: "read " + msg.text.lines().length().to_text() + " lines"}
}
"""


def test_findings_come_from_the_sweep_the_programs_and_the_parts():
    described = [
        {"title": "desk", "tests": 4},
        {"title": "notes", "tests": 0},
        {"title": "broken", "error": "line 3: no such name\nmore"},
    ]
    caps = [{"name": "Voice", "on": False}, {"name": "Designs", "on": True}]
    sweep = {"agents": [
        {"agent": "desk", "tests": 4, "failed": [{"name": "files are listed", "message": "x"}]},
        {"agent": "lab", "tests": 0, "error": "cannot read", "failed": []},
    ]}
    lines = proposals.evidence(described, caps, sweep)
    assert lines == [
        "FAIL: desk: test 'files are listed' fails",
        "FAIL: lab does not load: cannot read",
        "gap: notes has no tests",
        "FAIL: broken does not check: line 3: no such name",
        "untested: Voice is not connected in Studio",
    ]
    assert proposals.evidence(described[:1], [], None) == []


def test_each_untested_item_on_a_skill_page_is_a_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(tmp_path))
    page = tmp_path / "skills" / "desk"
    page.mkdir(parents=True)
    (page / "SKILL.md").write_text("# Desk\n## Rating\n6/10.\nUntested: the live path (none, here), answer quality.\n", encoding="utf-8")
    assert proposals.skill_untested() == ["desk: the live path (none, here)", "desk: answer quality"]
    assert proposals.evidence([], [], None, ["desk: x"]) == ["untested: desk: x"]


def test_the_proposer_from_kosika_agents_is_run_on_the_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(tmp_path))
    assert "is not here" in proposals.propose(["gap: x"])["error"]
    folder = tmp_path / "agents" / "proposer"
    folder.mkdir(parents=True)
    (folder / "main.kos").write_text(PROPOSER, encoding="utf-8")
    assert proposals.propose(["gap: x", "FAIL: y"]) == {"said": "read 2 lines", "error": ""}


def test_the_sweep_tests_every_agent_and_keeps_the_result(tmp_path, monkeypatch):
    store = tmp_path / "store.json"
    monkeypatch.setenv("KOSIKA_PROPOSALS_STORE", str(store))
    good = tmp_path / "good.kos"
    good.write_text(
        'record M { text: Text }\nworkflow main(m: M) -> M { r = m }\n'
        'test "adds" { expect 1 + 1 == 2 }\ntest "wrong" { expect 1 + 1 == 3 }\n',
        encoding="utf-8",
    )
    bad = tmp_path / "bad.kos"
    bad.write_text("this is not kosika\n", encoding="utf-8")
    kept = proposals.run_sweep([("good", good), ("bad", bad)])
    assert json.loads(store.read_text(encoding="utf-8")) == kept
    assert proposals.last_sweep() == kept
    first, second = kept["agents"]
    assert (first["agent"], first["tests"], [f["name"] for f in first["failed"]]) == ("good", 2, ["wrong"])
    assert second["agent"] == "bad" and second["error"]
    assert proposals.sweep_state()["running"] is False


def test_a_broken_store_is_no_sweep(tmp_path, monkeypatch):
    store = tmp_path / "store.json"
    store.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("KOSIKA_PROPOSALS_STORE", str(store))
    assert proposals.last_sweep() is None


def test_kosi_asks_first_before_the_tests_or_the_network():
    from kosika import kosi_gate

    class Fake:
        swept = 0

        def start_test_sweep(self):
            Fake.swept += 1
            return {"started": True, "of": 2}

    actions = {a.name: a for a in kosi_gate.studio_actions(Fake())}
    sweep, read = actions["tests.sweep"], actions["network.read"]
    assert sweep.params == {} and read.params == {}
    assert "changes nothing" in sweep.describe({})
    assert "read only" in read.describe({}) and "never passwords" in read.describe({}).lower()
    assert read.touches == ("your own network (this computer's subnet only)",)
    assert Fake.swept == 0  # describing runs nothing
    gate = kosi_gate.Gate(list(actions.values()))
    card = gate.propose("tests.sweep", {})
    assert Fake.swept == 0
    assert gate.answer(card["id"], True, "tests.sweep", {})["result"] == {"started": True, "of": 2}
    assert Fake.swept == 1
