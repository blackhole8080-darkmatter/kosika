"""The `kosika coder` command: its program, its commands, and one real turn.

The turn tests do not need a model: a `ScriptedModelProvider` answers with a
tool call and then with the record the agent must return, so the loop,
the approval and the session log are exercised exactly as a live model would
exercise them.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from kosika.agent import AgentLoopError
from kosika.coder_cli import (
    ALL_TOOLS,
    NO_CLOSING_WORDS,
    NOTHING_CHANGED,
    NOTHING_RAN,
    NOTHING_WORKED,
    READ_ONLY_TOOLS,
    REPEATS,
    Coder,
    CoderError,
    Refused,
    brief_for,
    command,
    model_name,
    program,
    repo_root,
    run_prompt,
    show_plan,
    source,
)
from kosika.model import ModelResponse, ModelToolCall, ScriptedModelProvider
from kosika.system_tools import bind_system_tools


def write(text: str) -> None:
    """A `write` the Coder needs and these tests do not read."""


def coder_for(
    folder: Path,
    responses: list[ModelResponse],
    *,
    allow: bool = True,
    names: tuple[str, ...] = ALL_TOOLS,
) -> Coder:
    return Coder(
        folder=folder,
        provider=ScriptedModelProvider(list(responses)),
        tools=bind_system_tools(
            program(names), folder=folder, allow_shell="run_tests" in names
        ),
        declared=names,
        approve=lambda _request: allow,
        write=write,
        log=folder / ".kosika" / "coder" / "session.jsonl",
    )


def test_the_assistants_own_program_checks_and_declares_its_tools() -> None:
    built = program()
    assert [tool.name for tool in built.tools] == [
        "list_folder",
        "read_file",
        "peek_file",
        "find_text",
        "write_file",
        "splice_body",
        "splice_lines",
        "run_tests",
    ]
    assert model_name() == "worker"
    agent = built.agents[0]
    assert agent.name == "coder"
    # Every tool it may use is declared by the program: there is no
    # undeclared reach.
    assert {tool.name for tool in built.tools} == set(agent.can)


def test_a_read_only_session_declares_only_the_tools_that_look() -> None:
    built = program(READ_ONLY_TOOLS)
    assert [tool.name for tool in built.tools] == [
        "list_folder",
        "read_file",
        "peek_file",
        "find_text",
    ]
    assert "Change nothing" in (built.agents[0].instructions or "")
    # The full program still declares every tool, in the same order every time.
    assert source(ALL_TOOLS) == source(ALL_TOOLS)
    assert "write_file" in source(ALL_TOOLS)
    assert "write_file" not in source(READ_ONLY_TOOLS)
    assert "splice_body" in source(ALL_TOOLS)
    assert "splice_body" not in source(READ_ONLY_TOOLS)


def test_the_brief_names_the_file_a_task_names(tmp_path: Path) -> None:
    (tmp_path / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n", encoding="utf-8"
    )
    (tmp_path / "notes.md").write_text("# Notes\n", encoding="utf-8")
    brief = brief_for(tmp_path, "add a function subtract to calc.py, with a test")
    assert "calc.py" in brief
    assert "chosen because named in the task" in brief


def test_a_file_outside_the_folder_is_not_read(tmp_path: Path) -> None:
    inside = tmp_path / "project"
    inside.mkdir()
    (inside / "a.txt").write_text("hello", encoding="utf-8")
    coder = coder_for(inside, [])
    assert command(coder, "/read a.txt") == "hello"
    with pytest.raises(CoderError):
        command(coder, "/read ../secret.txt")


def test_the_listing_leads_with_the_project_not_its_runs(tmp_path: Path) -> None:
    (tmp_path / "calc.py").write_text("x = 1\n", encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "20260101.jsonl").write_text("{}\n", encoding="utf-8")
    coder = coder_for(tmp_path, [])
    listing = command(coder, "/files")
    assert listing is not None
    assert "calc.py" in listing
    assert "20260101.jsonl" not in listing
    assert "not listed" in listing


def test_the_brief_never_hands_the_model_a_path_to_address(tmp_path: Path) -> None:
    """A model shown a path copies it into a tool call, then loops on it.

    qwen2.5-coder:1.5b, given `Folder: .tmp_live`, called
    `list_folder {"path": ".\\\\tmp_live"}` inside the folder it was already
    standing in, and asked for it again fourteen times. The brief names the
    folder and says where paths start, so there is no path to copy.
    """

    (tmp_path / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n", encoding="utf-8"
    )
    lines = brief_for(tmp_path, "add a function subtract to calc.py").splitlines()

    assert lines[0].startswith("Task: add a function subtract")
    assert lines[1].startswith(f"Folder: {tmp_path.name} (")
    assert lines[2] == 'Every path below and in every tool call is relative to ".".'
    # The old header printed the folder itself, which is the path the model
    # copied; the whole point is that no such path appears anywhere.
    assert str(tmp_path) not in "\n".join(lines)


def test_one_turn_writes_the_file_it_was_asked_for(tmp_path: Path) -> None:
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1",
                    "write_file",
                    {
                        "path": "greet.py",
                        "text": 'def greet(name):\n    return "hello " + name\n',
                    },
                ),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Created greet.py."})),
    ]
    coder = coder_for(tmp_path, responses)
    said = coder.ask("add a greet function in greet.py")

    assert said == "Created greet.py."
    assert coder.last_done == ["write_file greet.py"]
    assert (
        (tmp_path / "greet.py")
        .read_text(encoding="utf-8")
        .startswith("def greet(name):")
    )
    log = (tmp_path / ".kosika" / "coder" / "session.jsonl").read_text(encoding="utf-8")
    entry = json.loads(log.splitlines()[0])
    assert entry["tool"] == "write_file"
    assert entry["ok"] is True
    assert "greet.py" in entry["arguments"]
    assert not (tmp_path / ".kosika" / "edit" / "journal.json").exists()


def test_a_turn_splices_a_top_level_body(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(
        b"record Out { text: Text }\n\n"
        b'fn greet() -> Out {\n  return {text: "hi"}\n}\n\n'
        b"workflow main() -> Out {\n  out = greet()\n}\n"
    )
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1",
                    "splice_body",
                    {
                        "path": "main.kos",
                        "declaration": "greet",
                        "text": '  return {text: "bye"}',
                    },
                ),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Changed greet."})),
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "change the greeting")

    assert finished is True
    assert said.startswith("Changed greet.")
    assert "what happened: splice_body main.kos" in said
    assert coder.last_done == ["splice_body main.kos"]
    assert '"bye"' in path.read_text(encoding="utf-8")
    entry = json.loads(
        (tmp_path / ".kosika" / "coder" / "session.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    assert entry["tool"] == "splice_body"
    assert entry["ok"] is True


def test_a_turn_splices_an_exact_line_span(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(
        b"record Out { text: Text }\n\n"
        b'fn greet() -> Out {\n  return {text: "hi"}\n}\n\n'
        b"workflow main() -> Out {\n  out = greet()\n}\n"
    )
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1",
                    "splice_lines",
                    {
                        "path": "main.kos",
                        "start": 4,
                        "end": 4,
                        "text": '  return {text: "bye"}',
                    },
                ),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Changed line 4."})),
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "change line 4")

    assert finished is True
    assert said.startswith("Changed line 4.")
    assert "what happened: splice_lines main.kos" in said
    assert coder.last_done == ["splice_lines main.kos"]
    assert '"bye"' in path.read_text(encoding="utf-8")


def test_a_successful_turn_closes_its_edit_journal(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(
        b"record Out { text: Text }\n\n"
        b'fn greet() -> Out {\n  return {text: "hi"}\n}\n\n'
        b"workflow main() -> Out {\n  out = greet()\n}\n"
    )
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1",
                    "splice_body",
                    {
                        "path": "main.kos",
                        "declaration": "greet",
                        "text": '  return {text: "bye"}',
                    },
                ),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Changed greet."})),
    ]
    coder = coder_for(tmp_path, responses)

    finished, _ = run_prompt(coder, "change the greeting")

    assert finished is True
    assert not (tmp_path / ".kosika" / "edit" / "journal.json").exists()


def test_an_interrupted_turn_leaves_its_edits_recoverable(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(
        b"record Out { text: Text }\n\n"
        b'fn greet() -> Out {\n  return {text: "hi"}\n}\n\n'
        b"workflow main() -> Out {\n  out = greet()\n}\n"
    )
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1",
                    "splice_body",
                    {
                        "path": "main.kos",
                        "declaration": "greet",
                        "text": '  return {text: "bye"}',
                    },
                ),
            )
        ),
        ModelResponse(tool_calls=(ModelToolCall("2", "not_a_tool", {}),)),
    ]
    coder = coder_for(tmp_path, responses)

    with pytest.raises(AgentLoopError):
        coder.ask("change the greeting")

    assert '"bye"' in path.read_text(encoding="utf-8")
    assert coder.journal is not None
    assert coder.journal.path.exists()
    with pytest.raises(CoderError, match="interrupted"):
        coder.ask("try again")

    coder.journal.recover()
    assert '"hi"' in path.read_text(encoding="utf-8")


def test_a_refused_action_leaves_the_folder_as_it_was(tmp_path: Path) -> None:
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1", "write_file", {"path": "greet.py", "text": "x = 1\n"}
                ),
            )
        ),
    ]
    coder = coder_for(tmp_path, responses, allow=False)
    with pytest.raises(Refused):
        coder.ask("write greet.py")

    assert not (tmp_path / "greet.py").exists()
    log = (tmp_path / ".kosika" / "coder" / "session.jsonl").read_text(encoding="utf-8")
    assert json.loads(log.splitlines()[0])["refused"] is True


def test_a_turn_that_called_no_tool_is_not_reported_as_done(tmp_path: Path) -> None:
    """A model that answers without looking has not done the task.

    qwen2.5-coder:3b on a laptop answers "the changes have been applied, and
    the tests were run" having called nothing at all. Read as a finished
    task, that is the CLI reporting work no tool did.
    """

    claim = "The changes have been applied and the tests were run."
    coder = coder_for(tmp_path, [ModelResponse(content=json.dumps({"text": claim}))])
    finished, said = run_prompt(coder, "add is_even to calc.py")
    assert finished is False
    assert claim in said
    assert NOTHING_RAN in said
    assert coder.last_actions == 0

    # In a read-only session nothing is expected to run, so it is not a
    # failure: the answer is the whole of what was asked for.
    looking = coder_for(
        tmp_path,
        [ModelResponse(content=json.dumps({"text": "calc.py adds and multiplies."}))],
        names=READ_ONLY_TOOLS,
    )
    ok, plain = run_prompt(looking, "what does calc.py do")
    assert ok is True
    assert NOTHING_RAN not in plain


def test_a_turn_with_no_readable_answer_still_reports_its_work(
    tmp_path: Path,
) -> None:
    """qwen2.5-coder:1.5b wrote the file and then answered with nothing.

    The record the step must return cannot be read from an empty reply, so the
    run stops after the write. The tool calls are the record of what happened;
    a missing closing sentence is not a task that failed.
    """

    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1", "write_file", {"path": "greet.py", "text": "x = 1\n"}
                ),
            )
        ),
        ModelResponse(content=""),
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "write greet.py")

    assert finished is True
    assert NO_CLOSING_WORDS in said
    assert "what happened: write_file greet.py" in said
    assert (tmp_path / "greet.py").read_text(encoding="utf-8") == "x = 1\n"


def test_a_write_that_changes_nothing_is_not_reported_as_done(
    tmp_path: Path,
) -> None:
    """A model that writes a file back as it was has changed nothing.

    A live qwen2.5-coder plan wrote calc.py exactly as it already was and
    reported the task complete. The write is a tool call, so the turn looked
    like work; the file it left is what says otherwise.
    """

    # The bytes the write tool writes, so that writing them again is the
    # no-op under test rather than a line-ending edit wearing its name.
    (tmp_path / "calc.py").write_bytes(b"x = 1\n")
    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(
                    "1", "write_file", {"path": "calc.py", "text": "x = 1\n"}
                ),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Updated calc.py."})),
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "update calc.py")

    assert finished is False
    assert coder.last_done == []
    assert coder.last_unchanged == ["write_file calc.py"]
    assert NOTHING_CHANGED.format(calls="write_file calc.py") in said
    assert "what happened:" not in said
    assert (tmp_path / "calc.py").read_bytes() == b"x = 1\n"
    lines = (
        (tmp_path / ".kosika" / "coder" / "session.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert [json.loads(line)["unchanged"] for line in lines] == [True]


def test_a_turn_whose_every_call_failed_is_not_reported_as_done(
    tmp_path: Path,
) -> None:
    """A turn in which no call worked did not do anything, whatever it says."""

    responses = [
        ModelResponse(
            tool_calls=(ModelToolCall("1", "read_file", {"path": "missing.py"}),)
        ),
        ModelResponse(content=json.dumps({"text": "Read missing.py."})),
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "read missing.py")

    assert finished is False
    assert coder.last_done == []
    assert NOTHING_WORKED.format(count=1) in said


def test_the_same_failing_call_is_not_asked_for_all_turn(tmp_path: Path) -> None:
    """qwen2.5-coder:1.5b asked 25 times for a file that was not there.

    Each identical failure costs a model step, and on a laptop that is a
    minute of the person's time; the turn is stopped when the count is
    reached, and what it tried is reported.
    """

    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall(str(number), "read_file", {"path": "missing.py"}),
            )
        )
        for number in range(REPEATS + 3)
    ]
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "read missing.py")

    assert finished is False
    assert "stopped" in said
    assert "read_file missing.py" in said
    assert NOTHING_RAN not in said
    assert coder.last_actions == REPEATS
    lines = (
        (tmp_path / ".kosika" / "coder" / "session.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert len(lines) == REPEATS
    assert all(json.loads(line)["ok"] is False for line in lines)


def test_a_retry_with_different_arguments_is_not_the_same_failing_call(
    tmp_path: Path,
) -> None:
    """A corrected retry is the model changing its answer, not a loop.

    The call that repeats is the whole call: writing the same path with new
    text is a different attempt, so only identical failures are stopped.
    """

    attempts = [
        {"path": "../outside.py", "text": f"x = {number}\n"}
        for number in range(REPEATS + 1)
    ]
    responses = [
        ModelResponse(tool_calls=(ModelToolCall(str(number), "write_file", attempt),))
        for number, attempt in enumerate(attempts)
    ]
    responses.append(ModelResponse(content=json.dumps({"text": "Wrote it."})))
    coder = coder_for(tmp_path, responses)
    finished, said = run_prompt(coder, "write outside.py")

    assert coder.last_stuck is None
    assert "stopped" not in said
    assert finished is False


def test_the_approval_shows_exactly_what_would_run() -> None:
    single = show_plan(
        {"tool": "write_file", "arguments": {"path": "a.py", "text": "x"}}
    )
    assert single[0] == "Approval needed before this action runs:"
    assert single[1].strip() == "action : write_file"
    assert any("a.py" in row for row in single)

    # The shape a real `$plan` approval has: its calls under arguments.
    planned = show_plan(
        {
            "tool": "$plan",
            "arguments": {
                "agent": "coder",
                "actions": [
                    {"tool": "write_file", "arguments": {"path": "a.py", "text": "x"}},
                    {"tool": "run_tests", "arguments": {"args": ["-m", "pytest"]}},
                ],
                "warnings": ["calc.py would lose add"],
            },
        }
    )
    assert planned[0] == (
        "coder wants to carry out this plan, in this order, and nothing else:"
    )
    assert planned[1].startswith("  1. write_file")
    assert planned[2].startswith("  2. run_tests")
    assert "calc.py would lose add" in planned[3]


def test_two_writes_are_one_plan_and_one_closed_journal(tmp_path: Path) -> None:
    seen: list[dict[str, object]] = []

    def approve(request: dict[str, object]) -> bool:
        seen.append(request)
        return True

    responses = [
        ModelResponse(
            tool_calls=(
                ModelToolCall("1", "write_file", {"path": "a.py", "text": "a = 1\n"}),
                ModelToolCall("2", "write_file", {"path": "b.py", "text": "b = 2\n"}),
            )
        ),
        ModelResponse(content=json.dumps({"text": "Wrote both."})),
    ]
    coder = Coder(
        folder=tmp_path,
        provider=ScriptedModelProvider(responses),
        tools=bind_system_tools(program(ALL_TOOLS), folder=tmp_path, allow_shell=True),
        declared=ALL_TOOLS,
        approve=approve,
        write=write,
    )

    assert coder.ask("write two files") == "Wrote both."
    assert [request["tool"] for request in seen] == ["$plan"]
    arguments = seen[0]["arguments"]
    assert isinstance(arguments, dict)
    assert [action["tool"] for action in arguments["actions"]] == [
        "write_file",
        "write_file",
    ]
    assert (tmp_path / "a.py").read_bytes() == b"a = 1\n"
    assert (tmp_path / "b.py").read_bytes() == b"b = 2\n"
    assert not (tmp_path / ".kosika" / "edit" / "journal.json").exists()


def test_a_folder_outside_a_repository_has_no_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A temporary folder may itself sit inside a repository: CI's does not,
    # this machine's does. What is checked is what is done with git's answer
    # when it says there is no repository, so that answer is put in place.
    refused = subprocess.CompletedProcess(
        ["git"], 1, stdout="", stderr="fatal: not a git repository"
    )
    monkeypatch.setattr(subprocess, "run", lambda *arguments, **options: refused)
    assert repo_root(tmp_path) is None


def test_changes_are_measured_from_the_repository_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "seed").write_text("x", encoding="utf-8")
    coder = coder_for(root / "sub", [])
    said = command(coder, "/diff")
    assert said is not None
    # A folder inside a repository is told where to start, not told nothing
    # has changed: git answers for the root, in paths that mean nothing here.
    assert "is not in a git repository" in said or "inside the repository" in said
