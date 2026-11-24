"""The door from a declared MCP server to Kosika tool declarations.

`kosika mcp declaration` turns a declared server into the typed `tool`
declarations a Kosika program needs. The declarations ask and never grant, so
the grant path is one program run twice: once with no server, where the call is
answered by nothing, and once with the example echo server granted, where it
answers.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from kosika.checker import check
from kosika.mcp_generator import MCPDeclarationError, declared_server
from kosika.parser import parse

ROOT = Path(__file__).resolve().parents[1]
ECHO = ROOT / "examples" / "mcp" / "echo_server.py"
DECLARATION = ROOT / "examples" / "mcp" / "echo.json"


def _cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def _declarations() -> str:
    ran = _cli("mcp", "declaration", str(DECLARATION))
    assert ran.returncode == 0, ran.stderr
    return ran.stdout


def test_the_door_writes_declarations_that_check() -> None:
    program = parse(_declarations())
    check(program)
    (tool,) = program.tools
    assert (
        tool.name,
        tool.source,
        tool.operation,
        tool.access,
    ) == ("echo", "echo", "echo", "observe")


def test_a_tool_that_takes_nothing_needs_no_input_record() -> None:
    server = declared_server(
        {"id": "plain", "tools": [{"name": "look", "access": "observe"}]}
    )
    text = server.declarations()
    check(parse(text))
    assert "input:" not in text
    assert "record LookIn" not in text
    assert "record LookOut { text: Text }" in text


@pytest.mark.parametrize(
    ("declaration", "complaint"),
    [
        (
            {"id": "notes", "tools": [{"name": "note", "access": "read"}]},
            "declares access 'read'",
        ),
        (
            {"id": "notes", "tools": [{"name": "note", "acess": "observe"}]},
            "Unknown keys in a declared tool",
        ),
        (
            {
                "id": "notes",
                "tools": [{"name": "note", "parameters": [{"name": "q", "type": "date"}]}],
            },
            "has type 'date'",
        ),
        (
            {"id": "system", "tools": [{"name": "note"}]},
            "cannot be a grant name",
        ),
    ],
)
def test_an_unclear_declaration_is_refused_by_name(
    declaration: dict[str, object], complaint: str
) -> None:
    with pytest.raises(MCPDeclarationError, match=complaint):
        declared_server(declaration).declarations()


def _program(folder: Path) -> tuple[Path, Path]:
    """The generated declarations, an agent granted the tool, and an input."""

    program = folder / "main.kos"
    program.write_text(
        _declarations()
        + "\nagent caller {\n  can: [echo]\n  max_steps: 1\n}\n\n"
        "workflow main(ask: EchoIn) -> EchoOut {\n"
        "  said = execute caller.echo(text: ask.text)\n}\n",
        encoding="utf-8",
    )
    inputs = folder / "in.json"
    inputs.write_text(json.dumps({"ask": {"text": "hello"}}), encoding="utf-8")
    return program, inputs


def test_the_declarations_reach_nothing_until_the_server_is_granted(
    tmp_path: Path,
) -> None:
    program, inputs = _program(tmp_path)
    ran = _cli(
        "run", str(program), "--input", str(inputs), "--trace", str(tmp_path / "t.jsonl")
    )
    assert ran.returncode == 2, ran.stdout
    assert "not allowlisted: echo/echo" in ran.stderr


def test_the_grant_reaches_the_declared_tool(tmp_path: Path) -> None:
    program, inputs = _program(tmp_path)
    pinned = tmp_path / "manifest.json"
    generated = _cli(
        "manifest",
        "generate",
        "--mcp-server",
        str(ECHO),
        "--source",
        "echo",
        "--output",
        str(pinned),
    )
    assert generated.returncode == 0, generated.stderr
    ran = _cli(
        "run",
        str(program),
        "--input",
        str(inputs),
        "--trace",
        str(tmp_path / "t.jsonl"),
        "--mcp-server",
        str(ECHO),
        "--mcp-source",
        "echo",
        "--mcp-manifest",
        str(pinned),
    )
    assert ran.returncode == 0, ran.stderr
    assert "'echo: hello'" in ran.stdout
