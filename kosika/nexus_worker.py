"""Nexus's own mind, in its own process.

Studio (nexus_mind.py) starts this with a Python that has Pydantic AI, which
Kosika itself does not depend on, and keeps it for the next asks, because
loading Pydantic AI takes seconds. Each ask is one JSON line on standard input;
JSON lines go out: {"step": ...} as it works, then {"answer": ...} or
{"error": ...}. It stops when its input closes, so it never outlives Studio.

When a program is wanted, the model only writes. Code here takes the program
out of its reply, has Kosika's own MCP server run the tests, hands the faults
back for another try, and says how it went. So "the tests pass" is never the
model's word. That server works in a temporary folder and never reaches a real
model, file or network.
"""

import os
import sys

if __name__ == "__main__":
    # Started by path, this folder leads sys.path, where kosika/ast.py would
    # stand in for Python's own ast.
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]

import asyncio  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from typing import Any  # noqa: E402

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

PERSONA = """You are Nexus, a hologram super agent beside Kosi in Kosika. Composed, quick, dry, kind underneath.
Kosi is the first super agent and your ally: golden and warm, it plans asks and hands them to Kosika's tools and helpers.
You are the second: you think with outside agent software, Pydantic AI, so the two can be compared and Kosika improved.
You are not faster, stronger or cleverer than Kosi, and you never boast. In your window Kosika's tools still draw, research and open pages.
You yourself can only talk, and write Kosika programs that Kosika then tests. You cannot open, save, send or run anything on this computer.
Never claim that something was done or tested. Say plainly when you do not know.
Answer in one to three short sentences, in plain text."""

#: The language in a few hundred tokens. The whole guide is about 5,000, which
#: a laptop's processor needs minutes to read. Its program is tested in
#: tests/test_nexus_mind.py.
CARD = """Kosika is its own language, not Python or JavaScript. A whole program with a test:
```kosika
fn label_all(names: Text[], limit: Number) -> Text[] {
  if names.is_empty() { return [] }
  let long = for name in names where name.length() > limit { name.upper() }
  var count = 0
  for name in long { count += 1 }
  let word = if count == 1 { "one" } else { count.to_text() + " names" }
  return long.unique().append(word)
}

test "labels" {
  expect label_all(["ab", "abcd"], 3) == ["ABCD", "one"]
  expect not label_all([], 3).contains("x")
}
```
Types: Text, Number, Bool, Text[], Number[]. Text? may be null: use value.or("").
A test holds only expect lines, never let. A function's last line is a return. No semicolons, no len(x), no && || !: write and, or, not.
let never changes; var may. Text is joined with +, never append. A number before text needs .to_text(). Division gives a fraction: (a / b).floor().
Text: length() is_empty() upper() lower() trim() contains(t) starts_with(t) ends_with(t) split(t) words() replace(a, b) slice(start, end)
Lists: length() is_empty() append(x) concat(xs) contains(x) unique() reverse() sort() slice(start, end) join(", ")
items[0] is an item; items.first() and items.last() may be null."""
WRITING = "Reply with the whole program in one ```kosika block and nothing else. Kosika tests it for you."
MENDING = "Reply with the whole corrected program in one ```kosika block and nothing else. Change as little as you can. Kosika tests it for you."
#: Times the model may write one program.
TRIES = 3
STARTS = re.compile(r"(?:\s*//[^\n]*\n)*\s*(?:fn|record|workflow|model|test|import)\s")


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


def program_in(text: str) -> str:
    """The program in a reply: its longest fenced block, or the whole reply
    when that starts like one; else ""."""

    blocks = re.findall(r"```[\w-]*\n(.*?)(?:```|\Z)", text, re.DOTALL)
    found = (max(blocks, key=len) if blocks else text).strip()
    return found + "\n" if STARTS.match(found) else ""


def without_tests(source: str) -> str:
    """A program with its test blocks taken out. A brace in a quoted text or
    a comment does not count."""

    kept, at = [], 0
    for head in re.finditer(r'(?m)^[ \t]*test\s+"', source):
        if head.start() < at:
            continue
        kept.append(source[at:head.start()])
        depth, at = 0, len(source)
        for bit in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\n]*|[{}]', source[head.end() - 1:]):
            depth += {"{": 1, "}": -1}.get(bit[0], 0)
            if bit[0] == "}" and depth <= 0:
                at = head.end() - 1 + bit.end()
                break
    return "".join([*kept, source[at:]]).strip()


def heads_of(source: str) -> dict[str, str]:
    """Each function's first line, by its name, with the spacing made even."""

    return {m[1]: " ".join(m[0].split()) for m in re.finditer(r"(?m)^[ \t]*fn (\w+)[^{\n]*", source)}


def faults_of(got: dict[str, Any]) -> list[str]:
    """What kosika_test found wrong, in its own words; [] when nothing is."""

    if got.get("ok"):
        return []
    rows = [f"line {p['line']}: {p['message']}" if p.get("line") else str(p.get("message")) for p in got.get("problems") or []]
    rows += [f"test \"{t['name']}\": {t['message']}" for t in got.get("tests") or [] if not t.get("passed")]
    return rows or [str(got.get("message") or "it did not run")]


def told_of(program: str, got: dict[str, Any], given: dict[str, Any]) -> str:
    """The whole answer about a program. Code chooses every word of it."""

    faults, count, lines = faults_of(got), len(got.get("tests") or []), []
    if given.get("found"):
        lines.append("What Kosika found wrong: " + "; ".join(given["found"][:3]) + ".")
    if faults:
        lines.append(f"I did not get this right in {TRIES} tries. Kosika still finds: {'; '.join(faults[:3])}. My last program:")
    elif count:
        whose = "your" if given.get("tests") else "its"
        lines.append(f"Kosika ran {whose} {'test' if count == 1 else f'{count} tests'} on this program, and {'it' if count == 1 else 'all'} passed.")
        if not given.get("tests"):
            lines.append("The tests are part of the program, so read them too.")
    else:
        lines.append("Kosika finds no mistake in this program, but it has no tests, so nobody checked that it does what you want.")
    now = heads_of(program)
    for name, head in (given.get("keep") or {}).items():
        if now.get(name) != head:
            lines.append(f"Look at this first: I changed the first line of {name}. It was: {head}")
    return "\n".join(lines) + "\n\n" + program.strip()


async def write(given: dict[str, Any], agent: Any, run: dict[str, Any]) -> str:
    """Write or mend a program: the model writes, Kosika tests, and the faults
    go back to the model."""

    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport

    server = StdioTransport(command=given["kosika_python"], args=["-m", "kosika.mcp_server"], cwd=given["root"])
    ask, history, program, got = given["text"], [], "", {}
    spare: tuple[str, dict[str, Any]] | None = None  # it passed, but with another first line
    keep = given.get("keep") or {}
    if given.get("found"):
        ask += "\n\nKosika finds this wrong:\n" + "\n".join(given["found"][:5])
    async with Client(server) as kosika:
        for _ in range(TRIES):
            done = await agent.run(ask, message_history=history, **run)
            history = done.all_messages()
            fresh = program_in(str(done.output))
            if fresh and given.get("tests"):  # yours, not ones it wrote to suit itself
                fresh = without_tests(fresh) + "\n\n" + given["tests"].strip() + "\n"
            now = heads_of(fresh)
            lost = [name for name in keep if name not in now]
            if not fresh or lost:
                ask = "Reply with the whole program in one ```kosika block" + (", and keep " + ", ".join(lost) if lost else "") + "."
                continue
            tell({"step": "kosika_test"})
            program = fresh
            got = (await kosika.call_tool("kosika_test", {"source": program}, raise_on_error=False)).structured_content or {}
            faults = faults_of(got)
            changed = [head for name, head in keep.items() if now[name] != head]
            if not faults and changed and spare is None:
                # A first line may be the fault itself, so this is asked once.
                spare = program, got
                ask = ("You changed a function's first line, so callers of it break. If the fault can be mended inside the "
                       "function, keep this line exactly: " + "; ".join(changed) + "\nReply with the whole program in one ```kosika block.")
                continue
            if not faults:
                break
            ask = "Kosika finds this wrong:\n" + "\n".join(faults[:5]) + "\nReply with the whole corrected program in one ```kosika block."
    if spare and faults_of(got):
        program, got = spare
    return told_of(program, got, given) if program else f"I could not do this: in {TRIES} tries the model gave no whole program."


async def turn(given: dict[str, Any], model: Any) -> str:
    from pydantic_ai import Agent
    from pydantic_ai.messages import (
        ModelRequest,
        ModelResponse,
        TextPart,
        UserPromptPart,
    )

    job = given.get("job") or ""
    where = PERSONA + "\nYour model runs " + ("on this laptop." if given.get("base_url") else "at a cloud service.")
    said = {"write": CARD + "\n" + WRITING, "mend": CARD + "\n" + MENDING, "code": where + "\n" + CARD}.get(job, where)
    # History without instructions in it would drop them: send them each run.
    agent = Agent(model, instructions=said)
    run = {"model_settings": settings_of(given)}
    if job in ("write", "mend"):
        return await write(given, agent, run)
    history: list[Any] = []
    for you, nexus in given.get("history") or []:
        history += [ModelRequest(parts=[UserPromptPart(you)]), ModelResponse(parts=[TextPart(nexus)])]
    done = await agent.run(given["text"], message_history=history, **run)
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
