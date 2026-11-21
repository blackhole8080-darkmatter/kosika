"""A job outlives its client, and its authority is written down before it runs."""

from __future__ import annotations

from pathlib import Path

import pytest

from kosika.jobs import (
    JobRecord,
    JobStore,
    policy_allows,
    run_record,
    start,
    wait,
)

AGENT = """\
record Msg { text: Text }
record Said { text: Text }

workflow main(msg: Msg) -> Said {
  wrote = write file "note.txt" with msg.text
  said = {text: "wrote " + wrote.bytes.to_text() + " bytes"}
  require approval
}
"""


def project(tmp_path: Path) -> tuple[Path, Path]:
    """An agents folder holding one model-free agent, and a folder to work in."""

    agents = tmp_path / "agents"
    (agents / "worker").mkdir(parents=True)
    (agents / "worker" / "main.kos").write_text(AGENT, encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    return agents, work


def test_a_policy_names_what_it_allows_and_nothing_else() -> None:
    assert policy_allows(["*"], {"tool": "write_file"})
    assert policy_allows(["write_file"], {"tool": "write_file"})
    assert not policy_allows([], {"tool": "write_file"})
    assert not policy_allows(["save_all"], {"tool": "write_file"})
    write = {"tool": "write_file", "kind": "system:files", "operation": "write"}
    assert policy_allows(["files:write"], write)
    assert not policy_allows(["files:read"], write)
    assert policy_allows(["files"], write)
    assert policy_allows(
        ["shell:python"], {"kind": "system:shell", "operation": "python"}
    )


def test_a_plan_is_allowed_only_when_every_step_is() -> None:
    allowed = {"tool": "write_file"}
    plan = {"tool": "plan", "plan": [allowed, allowed]}
    assert policy_allows(["write_file"], plan)
    mixed = {"tool": "plan", "plan": [allowed, {"tool": "run_python"}]}
    assert not policy_allows(["write_file"], mixed)
    assert not policy_allows(["*"], {"tool": "plan", "plan": []})


def test_a_store_holds_a_job_and_reads_it_back(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs.sqlite")
    record = JobRecord(
        id="one",
        agent="worker/main.kos",
        root=str(tmp_path),
        body={"text": "hello"},
        policy=("files:write",),
    )
    store.add(record)
    back = store.get("one")
    assert back is not None
    assert back.agent == "worker/main.kos"
    assert back.body == {"text": "hello"}
    assert back.policy == ("files:write",)
    assert back.state == "queued"
    store.update("one", state="running")
    running = store.get("one")
    assert running is not None
    assert running.state == "running"
    assert [item.id for item in store.recent()] == ["one"]


def test_an_answer_given_elsewhere_is_taken_once(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs.sqlite")
    store.add(
        JobRecord(
            id="one", agent="a", root=str(tmp_path), body={"text": "x"}, state="waiting"
        )
    )
    assert store.answer("one", True)
    assert store.take_answer("one") is True
    assert store.take_answer("one") is None
    store.update("one", state="done")
    assert not store.answer("one", False)


def test_a_job_runs_headless_and_writes_what_it_was_allowed(
    tmp_path: Path,
) -> None:
    agents, work = project(tmp_path)
    store = JobStore(tmp_path / "jobs.sqlite")
    record = JobRecord(
        id="one",
        agent="worker/main.kos",
        root=str(agents),
        body={"text": "hello"},
        allow_folder=str(work),
        policy=("files:write",),
    )
    store.add(record)
    finished = run_record(store, record, poll=0.01)
    assert finished.state == "done", finished.error
    assert (work / "note.txt").read_text(encoding="utf-8") == "hello"
    assert "wrote" in finished.text
    done = store.get("one")
    assert done is not None
    assert done.state == "done"


def test_a_job_with_no_policy_refuses_and_writes_nothing(tmp_path: Path) -> None:
    agents, work = project(tmp_path)
    store = JobStore(tmp_path / "jobs.sqlite")
    record = JobRecord(
        id="one",
        agent="worker/main.kos",
        root=str(agents),
        body={"text": "hello"},
        allow_folder=str(work),
        policy=(),
    )
    store.add(record)
    finished = run_record(store, record, poll=0.01)
    assert finished.state == "refused"
    assert not (work / "note.txt").exists()


@pytest.mark.slow
def test_a_detached_job_finishes_with_nobody_watching(tmp_path: Path) -> None:
    agents, work = project(tmp_path)
    store = JobStore(tmp_path / "jobs.sqlite")
    record = start(
        store,
        root=agents,
        agent="worker/main.kos",
        text="from a detached worker",
        allow_folder=work,
        policy=["files:write"],
    )
    finished = wait(store, record.id, timeout=90.0)
    assert finished.state == "done", finished.error or "still " + finished.state
    assert (work / "note.txt").read_text(encoding="utf-8") == "from a detached worker"
