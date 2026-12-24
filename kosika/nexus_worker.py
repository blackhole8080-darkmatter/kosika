"""Nexus's own mind, in its own process.

Studio (nexus_mind.py) starts this with a Python that has Pydantic AI, which
Kosika itself does not depend on, and keeps it for the next asks, because
loading Pydantic AI takes seconds. Each ask is one JSON line on standard input;
JSON lines go out: {"step": ...} as it works, then {"answer": ...} or
{"error": ...}. It stops when its input closes, so it never outlives Studio. Its only tools are Kosika's own MCP server, which works in a
temporary folder and never reaches a real model, file or network.
"""

import os
import sys

# Started by path, this folder leads sys.path, where kosika/ast.py would
# stand in for Python's own ast.
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]

import asyncio  # noqa: E402
import json  # noqa: E402
from typing import Any  # noqa: E402

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

PERSONA = """You are Nexus, a hologram super agent beside Kosi in Kosika. Composed, quick, dry, kind underneath.
Kosi is the first super agent and your ally: golden and warm, it plans asks and hands them to Kosika's tools and helpers.
You are the second: you think with outside agent software, Pydantic AI, so the two can be compared and Kosika improved.
You are not faster, stronger or cleverer than Kosi, and you never boast. In your window Kosika's tools still draw, research and open pages.
You yourself can only talk, and use the tools you are given. You cannot open, save, send or run anything on this computer.
Never claim something was done unless a tool result says so. Say plainly when you do not know.
Answer in one to three short sentences, in plain text."""
WRITING = """To write Kosika, read kosika_guide first, then use kosika_check until it passes before you show a program."""
TOOLS = {"kosika_guide", "kosika_check", "kosika_test", "kosika_run"}
#: Model calls in one turn, so a small model cannot go round for ever.
REQUESTS = 12


def tell(event: dict[str, Any]) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def model_of(given: dict[str, Any]) -> Any:
    if not given.get("base_url"):
        return given["model"]
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    # A local server wants no key, but the client insists on one.
    return OpenAIChatModel(given["model"], provider=OpenAIProvider(base_url=given["base_url"], api_key="local"))


def settings_of(given: dict[str, Any]) -> Any:
    """qwen3 thinks aloud before every reply, half a minute on a laptop. Ollama
    turns that off for a request that asks for no reasoning effort."""

    if given.get("base_url") and str(given["model"]).startswith("qwen3"):
        return {"extra_body": {"reasoning_effort": "none"}}
    return None


async def turn(given: dict[str, Any], model: Any) -> str:
    from pydantic_ai import Agent, UsageLimits
    from pydantic_ai.messages import (
        FunctionToolCallEvent,
        ModelRequest,
        ModelResponse,
        TextPart,
        UserPromptPart,
    )

    toolsets = []
    if given.get("tools"):
        from fastmcp.client.transports import StdioTransport
        from pydantic_ai.mcp import MCPToolset

        server = StdioTransport(command=given["kosika_python"], args=["-m", "kosika.mcp_server"], cwd=given["root"])
        toolsets = [MCPToolset(server).filtered(lambda _, tool: tool.name in TOOLS)]
    history: list[Any] = []
    for you, nexus in given.get("history") or []:
        history += [ModelRequest(parts=[UserPromptPart(you)]), ModelResponse(parts=[TextPart(nexus)])]

    async def heard(_: Any, events: Any) -> None:
        async for event in events:
            if isinstance(event, FunctionToolCallEvent):
                tell({"step": event.part.tool_name})

    # History without instructions in it would drop them: send them each run.
    where = "Your model runs on this laptop." if given.get("base_url") else "Your model runs at a cloud service."
    agent = Agent(model, instructions=PERSONA + "\n" + where + ("\n" + WRITING if toolsets else ""), toolsets=toolsets)
    done = await agent.run(given["text"], message_history=history, event_stream_handler=heard,
                           model_settings=settings_of(given),
                           usage_limits=UsageLimits(request_limit=REQUESTS))
    return str(done.output).strip()


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    # One loop for every turn: Pydantic AI keeps its connections, and they
    # belong to the loop that opened them.
    loop = asyncio.new_event_loop()
    for line in iter(sys.stdin.readline, ""):
        try:
            given = json.loads(line)
            tell({"answer": loop.run_until_complete(turn(given, model_of(given)))})
        except Exception as exc:  # Studio turns this into words
            tell({"error": f"{type(exc).__name__}: {exc}"[:400]})


if __name__ == "__main__":
    main()
