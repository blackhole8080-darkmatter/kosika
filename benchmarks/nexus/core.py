"""Nexus's first working mind: outside agent software, with Kosika as its tools.

    pip install -r benchmarks/nexus/requirements.txt
    ollama pull granite4.2:3b
    python benchmarks/nexus/core.py --save-in FOLDER

Pydantic AI runs the conversation. Kosika's own MCP server (kosika.mcp_server)
gives it the language: guide, check, test, repair, run. Those never call a
real model or tool. The one thing Nexus can change is a new .kos file in the
folder you name, and it stops for your yes each time.

NEXUS_MODEL picks another model, such as groq:openai/gpt-oss-20b (free plan,
key in GROQ_API_KEY). The default stays on this computer.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

from fastmcp.client.transports import StdioTransport  # noqa: E402
from pydantic_ai import (  # noqa: E402
    Agent,
    DeferredToolRequests,
    DeferredToolResults,
    ModelRetry,
    ToolDenied,
)
from pydantic_ai.mcp import MCPToolset  # noqa: E402

MODEL = "ollama:granite4.2:3b"
NAME = re.compile(r"[a-z][a-z0-9_]{0,40}\.kos\Z")
PERSONA = """You are Nexus, a hologram super agent beside Kosi in Kosika. Composed, quick, dry, kind underneath.
Never claim something was done unless a tool result says so. Say plainly when you do not know.
To write Kosika, read kosika_guide first, then use kosika_check until it passes before you show or save a program.
Answer in one to three short sentences."""


def build(model: Any, folder: Path) -> Agent[None, Any]:
    kosika = MCPToolset(StdioTransport(command=sys.executable, args=["-m", "kosika.mcp_server"], cwd=str(ROOT)))
    agent: Agent[None, Any] = Agent(model, instructions=PERSONA, toolsets=[kosika], output_type=[str, DeferredToolRequests])

    @agent.tool_plain(requires_approval=True)
    def save_program(name: str, source: str) -> str:
        """Save a checked Kosika program as a new file, such as greeting.kos. Needs a yes."""
        from kosika.mcp_server import handle

        if not NAME.fullmatch(name):
            raise ModelRetry("Use a plain lowercase file name ending in .kos, with no folder.")
        checked = handle({"method": "tools/call", "params": {"name": "kosika_check", "arguments": {"source": source}}})
        if not checked["structuredContent"]["ok"]:
            raise ModelRetry(f"The program does not check, so it was not saved: {checked['structuredContent']}")
        try:
            with (folder / name).open("x", encoding="utf-8") as out:
                out.write(source)
        except FileExistsError:
            raise ModelRetry(f"{name} already exists. Nothing was overwritten; choose another name.") from None
        return f"Saved {name}."

    return agent


async def ask(agent: Agent[None, Any], text: str, history: list[Any], allow: Callable[[str, dict[str, Any]], bool]) -> tuple[str, list[Any]]:
    """One turn. `allow` answers each question; anything but True is a no."""

    done = await agent.run(text, message_history=history)
    while isinstance(done.output, DeferredToolRequests):
        answers = DeferredToolResults()
        for call in done.output.approvals:
            yes = allow(call.tool_name, call.args_as_dict()) is True
            answers.approvals[call.tool_call_id] = True if yes else ToolDenied("They said no. Do not try again.")
        done = await agent.run(message_history=done.all_messages(), deferred_tool_results=answers)
    return done.output, done.all_messages()


def by_keyboard(tool: str, arguments: dict[str, Any]) -> bool:
    print(f"\nNexus wants to use {tool}:")
    for name, value in arguments.items():
        print(f"--- {name}\n{value}")
    return input("Allow this once? [y/N] ").strip().lower() in ("y", "yes")


async def talk(folder: Path) -> None:
    model = os.environ.get("NEXUS_MODEL", MODEL)
    if model.startswith("ollama:"):
        os.environ.setdefault("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1")
    agent, history = build(model, folder), []
    print(f"Nexus is awake, on {model}. An empty line ends the talk.")
    while text := input("\nyou > ").strip():
        try:
            said, history = await ask(agent, text, history, by_keyboard)
            print("\nnexus >", said)
        except Exception as exc:  # a missing model or a stopped Ollama must not end the talk
            print(f"\nnexus > That didn't work: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save-in", type=Path, required=True, help="an existing folder Nexus may add .kos files to")
    given = parser.parse_args()
    if not given.save_in.is_dir():
        parser.error("name a folder that exists with --save-in")
    asyncio.run(talk(given.save_in.resolve()))
