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
from pydantic_ai.models.function import FunctionModel  # noqa: E402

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


HEAD = "fn size(names: Text[]) -> Number"
TESTS = 'test "size" {\n  expect size(["a", "b"]) == 2\n}\n'


def in_block(body, head=HEAD):
    return "```kosika\n" + head + " { return " + body + " }\n```\nAll tests pass!"


@pytest.mark.parametrize("job, replies, steps, wanted, never", [
    ({}, ["Good evening."], 0, "Good evening.", "Kosika ran"),
    ({"job": "write", "tests": TESTS}, [in_block("names.length() + 1"), in_block("names.length()")], 2, "it passed", "All tests pass"),
    ({"job": "write", "tests": TESTS}, [in_block("1"), "I'll fix that.", in_block("1")], 2, "did not get this right", "pass"),
    ({"job": "write", "tests": TESTS}, ["No.", "No.", "No."], 0, "gave no whole program", "pass"),
    # A fix that changes the first line is sent back once, then pointed out.
    ({"job": "mend", "keep": {"size": HEAD}}, [in_block('"2"', HEAD.replace("Number", "Text")), in_block("names.length()")], 2, HEAD, "I changed"),
    ({"job": "mend", "keep": {"size": HEAD}}, [in_block('"2"', HEAD.replace("Number", "Text")), in_block("oops"), in_block("oops")], 3, "I changed the first line of size", "did not get"),
])
def test_the_windows_mind_only_writes_and_kosika_tests(monkeypatch, job, replies, steps, wanted, never):
    told, left = [], list(replies)
    monkeypatch.setattr(nexus_worker, "tell", told.append)

    def scripted(messages, info):
        assert not info.function_tools
        return ModelResponse(parts=[TextPart(left.pop(0))])

    async def streamed(messages, info):
        said = scripted(messages, info).parts[0].content
        yield said[:20]
        yield said[20:]

    given = {"text": "hello", "history": [["a", "b"]], "kosika_python": sys.executable, "root": str(core.ROOT), **job}
    said = asyncio.run(nexus_worker.turn(given, FunctionModel(scripted, stream_function=streamed)))
    assert wanted in said and never not in said and not left
    assert [e for e in told if "step" in e] == [{"step": "kosika_test"}] * steps
    tries = [e["try"] for e in told if "try" in e]
    if not job:
        assert not tries
        return
    # Each try is told from its first words to what Kosika found.
    ended = [t for t in tries if t["state"] not in ("writing", "testing")]
    assert [t["n"] for t in ended] == list(range(1, len(replies) + 1)) and tries[0] == {"n": 1, "of": 3, "state": "writing", "text": "", "faults": []}
    assert all(t["faults"] for t in ended if t["state"] in ("failed", "unfinished", "changed"))
    assert (ended[-1]["state"] == "passed") == (wanted == "it passed")


def test_a_model_stuck_on_one_program_starts_afresh(monkeypatch):
    monkeypatch.setattr(nexus_worker, "tell", lambda event: None)
    left, asked = [in_block("1"), in_block("1"), in_block("names.length()")], []

    async def streamed(messages, info):
        asked.append((len(messages), info.model_settings))
        yield left.pop(0)

    given = {"text": "hello", "job": "write", "tests": TESTS, "kosika_python": sys.executable, "root": str(core.ROOT)}
    assert "it passed" in asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=streamed)))
    assert [n for n, _ in asked] == [1, 3, 1] and asked[2][1]["temperature"] == 1.0


NEW = "```kosika\nfn size(names: Text[]) -> Number { return 9 }\ntest \"new\" { expect size([\"a\"]) == %d }\n```"


@pytest.mark.parametrize("values, wanted, never", [
    ([1], "it passed", "first version"),
    ([2, 1], "My first version of the test failed: expected size", "does not pass"),
    ([2, 2], "Either what I expected is wrong, or your program is", "it passed"),
])
def test_a_new_test_never_changes_the_program(monkeypatch, values, wanted, never):
    monkeypatch.setattr(nexus_worker, "tell", lambda event: None)
    left = [NEW % value for value in values]

    async def streamed(messages, info):
        yield left.pop(0)

    program = HEAD + " { return names.length() }"
    given = {"text": "Add a test", "job": "test", "source": program, "kosika_python": sys.executable, "root": str(core.ROOT)}
    said = asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=streamed)))
    assert wanted in said and never not in said and not left and program in said and "return 9" not in said


@pytest.mark.parametrize("replies, wanted, never", [
    ([NEW % 2, "BAD", "BAD"], "The new test does not pass: test \"new\": expected size", "could not read"),
    (["BAD", "BAD"], "so nothing was tested", "your program is"),
    (["BAD", NEW % 1], "it passed", "first version"),
])
def test_a_new_test_that_cannot_be_read_is_told_as_that(monkeypatch, replies, wanted, never):
    monkeypatch.setattr(nexus_worker, "tell", lambda event: None)
    bad = "```kosika\ntest \"new\": expected size([\"a\"]) == 1 {\n}\n```"
    left, asked = [bad if one == "BAD" else one for one in replies], []

    async def streamed(messages, info):
        asked.append(str(messages[-1]))
        yield left.pop(0)

    given = {"text": "Add a test", "job": "test", "source": HEAD + " { return names.length() }", "kosika_python": sys.executable, "root": str(core.ROOT)}
    said = asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=streamed)))
    assert wanted in said and never not in said and not left
    assert any("A test has this shape" in ask for ask in asked)


HOUR = "fn part(hour: Number) -> Text {\n  if hour < 12 { return \"am\" }\n  return \"pm\"\n}"
AWAY = "test \"part\" {\n  expect part(3) == \"am\"\n}"
EDGE = "test \"part\" {\n  expect part(3) == \"am\"\n  expect part(12) == \"pm\"\n}"
WRONG = "test \"part\" {\n  expect part(12) == \"am\"\n}"
NONE = "test \"part\" {\n  expect 1 + 1 == 2\n}"
UNSEEN = "does not notice when hour < 12 becomes hour <= 12"


@pytest.mark.parametrize("tests, last, wanted, never", [
    ([EDGE], EDGE, "it passed", UNSEEN),
    ([AWAY, EDGE], EDGE, "it passed", UNSEEN),
    ([AWAY, AWAY], AWAY, UNSEEN, "does not pass"),
    ([AWAY, WRONG], AWAY, UNSEEN, "does not pass"),
    ([NONE, EDGE], EDGE, "it passed", "calls none"),
    ([NONE, NONE], NONE, "so nothing was tested: The new test calls none", "it passed"),
])
def test_a_new_test_is_tried_on_moved_edges(monkeypatch, tests, last, wanted, never):
    told, left = [], [f"```kosika\n{one}\n```" for one in tests]
    monkeypatch.setattr(nexus_worker, "tell", told.append)

    async def streamed(messages, info):
        yield left.pop(0)

    given = {"text": "Add a test", "job": "test", "source": HOUR, "kosika_python": sys.executable, "root": str(core.ROOT)}
    said = asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=streamed)))
    assert wanted in said and never not in said and not left and said.endswith(last)
    ends = [one["try"] for one in told if "try" in one][-1]
    assert ends["text"].strip().endswith(last) and (ends["state"] == "passed") == (last != NONE)


def test_rounded_is_not_cut_off(monkeypatch):
    monkeypatch.setattr(nexus_worker, "tell", lambda event: None)
    program = "fn half(n: Number) -> Number { return (n / 2).%s() }\ntest \"half\" { expect half(4) == 2 }"
    for second, wanted in (("round", ".round()"), ("floor", "which always goes down")):
        left = [f"```kosika\n{program % one}\n```" for one in ("floor", second)]

        async def streamed(messages, info, left=left):
            yield left.pop(0)

        given = {"text": "Write half, rounded to a whole number", "job": "write", "kosika_python": sys.executable, "root": str(core.ROOT)}
        said = asyncio.run(nexus_worker.turn(given, FunctionModel(stream_function=streamed)))
        assert wanted in said and not left and "it passed" in said
    assert not nexus_worker.rounds_down("rounded down to a whole number", program % "floor")
