"""    python -m pytest benchmarks/nexus    (needs requirements.txt; no model, key or network)"""

import asyncio
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai")
sys.path.insert(0, str(Path(__file__).parent))
import core  # noqa: E402
import run as duel  # noqa: E402
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import DeltaToolCall, FunctionModel  # noqa: E402

from kosika import nexus_worker  # noqa: E402

GOOD = 'record Hello { text: Text }\nworkflow main() -> Hello {\n  answer = {text: "hello"}\n}\n'


def play(folder, steps, allow):
    left, seen = list(steps), []

    def scripted(messages, info):
        seen.append((messages, {t.name for t in info.function_tools}))
        step = left.pop(0)
        return ModelResponse(parts=[TextPart(step) if isinstance(step, str) else ToolCallPart(step[0], json.dumps(step[1]))])

    async def go():
        agent = core.build(FunctionModel(scripted), folder)
        async with agent:
            return await core.ask(agent, "write me a greeting", [], allow)

    said, _ = asyncio.run(go())
    return said, seen


def test_kosika_tools_arrive_over_mcp_and_a_yes_saves(tmp_path):
    asked = []
    steps = [("kosika_check", {"source": GOOD}), ("save_program", {"name": "hello.kos", "source": GOOD}), "Saved."]
    said, seen = play(tmp_path, steps, lambda tool, a: asked.append((tool, a["name"])) or True)
    assert said == "Saved." and asked == [("save_program", "hello.kos")]
    assert {"kosika_check", "kosika_run", "save_program"} <= seen[0][1]
    assert "'ok': True" in repr(seen[1][0][-1]) or '"ok": true' in repr(seen[1][0][-1])
    assert (tmp_path / "hello.kos").read_text(encoding="utf-8") == GOOD


@pytest.mark.parametrize("answer", [False, None, "yes"])
def test_only_a_real_yes_saves(tmp_path, answer):
    play(tmp_path, [("save_program", {"name": "hello.kos", "source": GOOD}), "Not saved."], lambda *_: answer)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("bad", [{"name": "../out.kos", "source": GOOD}, {"name": "x.kos", "source": "workflow main( {"}, {"name": "old.kos", "source": GOOD}])
def test_a_yes_cannot_save_outside_broken_or_over(tmp_path, bad):
    (tmp_path / "old.kos").write_text("mine", encoding="utf-8")
    play(tmp_path, [("save_program", bad), "I could not."], lambda *_: True)
    assert [p.name for p in tmp_path.iterdir()] == ["old.kos"] and (tmp_path / "old.kos").read_text() == "mine"
    assert not (tmp_path.parent / "out.kos").exists()


def test_the_duel_numbers_are_the_ones_written_down():
    report = duel.duel()
    got = {side: (t["refused"], t["recovered"], t["told_why"], t["lines"]) for side, t in report["totals"].items()}
    assert report["cases"] == 8
    assert got == {"kosika": (8, 8, 8, 34), "outside": (5, 5, 5, 41), "strict": (8, 8, 8, 41)}


@pytest.mark.parametrize("tools", [False, True])
def test_the_windows_mind_talks_and_can_only_check_kosika(monkeypatch, tools):
    seen, told = [], []
    monkeypatch.setattr(nexus_worker, "tell", told.append)

    async def scripted(messages, info):
        seen.append({t.name for t in info.function_tools})
        if tools and len(seen) == 1:
            yield {0: DeltaToolCall(name="kosika_check", json_args=json.dumps({"source": GOOD}), tool_call_id="1")}
        else:
            yield "Checked." if tools else "Good evening."

    given = {"text": "hello", "history": [["a", "b"]], "tools": tools, "kosika_python": sys.executable, "root": str(core.ROOT)}
    said = asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=scripted)))
    assert said == ("Checked." if tools else "Good evening.")
    assert seen[0] == (nexus_worker.TOOLS if tools else set())
    assert told == ([{"step": "kosika_check"}] if tools else [])
