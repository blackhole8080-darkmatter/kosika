"""Nexus's own mind: which asks reach it, and what happens when it cannot answer.
A stand-in worker plays Pydantic AI, so no model, key or network is used."""

import sys

import pytest

from kosika import nexus_mind


@pytest.fixture
def mind(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    monkeypatch.setenv("NEXUS_PYTHON", sys.executable)
    monkeypatch.setenv("NEXUS_MODEL", "ollama:stand-in")
    nexus_mind._talk.clear()

    def worker(body):
        nexus_mind.rest()
        path = tmp_path / "worker.py"
        path.write_text("import json, sys\ngiven = json.loads(sys.stdin.readline())\ntell = lambda e: print(json.dumps(e), flush=True)\n" + body, encoding="utf-8")
        monkeypatch.setattr(nexus_mind, "WORKER", path)

    yield worker
    nexus_mind.rest()
    nexus_mind._talk.clear()


def test_talk_goes_to_the_mind_and_is_remembered_only_in_memory(mind, tmp_path):
    mind('tell({"step": "kosika_check"})\ntell({"answer": str(len(given["history"])) + " before: " + given["text"]})\n')
    told = []
    first = nexus_mind.ask("hello there friend", emit=told.append)
    assert first["mind"] == {"answer": "0 before: hello there friend", "model": "stand-in"}
    assert "plan" in told[0] and "kosika_check" in told[1]["step"]["label"]
    assert nexus_mind.ask("and how are you feeling")["mind"]["answer"].startswith("1 before")
    kept = [p for p in tmp_path.rglob("*") if p.is_file() and p.name != "worker.py"]
    assert not any(b"hello there" in p.read_bytes() for p in kept)


@pytest.mark.parametrize("text", ["draw a flow chart of a coder agent", "open the models page", "what can you do"])
def test_what_kosika_knows_stays_with_kosika(mind, text):
    mind('tell({"answer": "outside"})\n')
    assert nexus_mind.has_sign(text)
    assert "mind" not in nexus_mind.ask(text)


@pytest.mark.parametrize("text", ["who are you", "explain what a kosika program is", "tell me a joke"])
def test_plain_talk_has_no_sign(mind, text):
    assert not nexus_mind.has_sign(text)


@pytest.mark.parametrize("body, why", [
    ('tell({"error": "ConnectionError: refused"})\n', "refused"),
    ("sys.exit(3)\n", "stopped without an answer"),
    ("import time\ntime.sleep(60)\n", "no answer in"),
])
def test_a_failing_mind_says_so_and_kosika_answers(mind, monkeypatch, body, why):
    mind(body)
    monkeypatch.setattr(nexus_mind, "PATIENCE", 3.0)
    monkeypatch.setattr(nexus_mind.kosi_memory, "remembered_ask", lambda text, ask, **_: {"tool": "Research", "steps": []})
    got = nexus_mind.ask("hello there friend")
    assert got["tool"] == "Research" and why in got["steps"][0]["label"]
    assert not nexus_mind._talk


def test_its_words_stay_on_the_laptop_unless_you_said_the_cloud(monkeypatch, tmp_path):
    from kosika import ai_page, kosi_voice

    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    monkeypatch.delenv("NEXUS_MODEL", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(ai_page, "router_up", lambda: True)  # running, and still not used
    monkeypatch.setattr(kosi_voice, "_installed", lambda: ["gpt-oss:120b-cloud", "qwen2.5-coder:3b"])
    assert nexus_mind.model() == {"model": "qwen2.5-coder:3b", "base_url": "http://127.0.0.1:11434/v1"}
    monkeypatch.setattr(kosi_voice, "_installed", lambda: ["gpt-oss:120b-cloud"])
    assert nexus_mind.model() is None
    kosi_voice.put("cloud")
    assert nexus_mind.model() == {"model": "groq:" + kosi_voice.CLOUD_MODEL}


def test_ready_says_what_is_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXUS_PYTHON", str(tmp_path / "none"))
    assert nexus_mind.ready() == {"ready": False, "why": "Pydantic AI is not set up"}
    monkeypatch.setenv("NEXUS_PYTHON", sys.executable)
    monkeypatch.setenv("NEXUS_MODEL", "groq:some-model")
    assert nexus_mind.ready() == {"ready": True, "model": "groq:some-model"}


@pytest.mark.parametrize("text, said", [
    ("What is 17 times 23?", "17 × 23 = 391."),
    ("what's 0.1 + 0.2", "0.1 + 0.2 = 0.3."),
    ("1,200 divided by 8", "1200 ÷ 8 = 150."),
    ("calculate (2 + 3) * 4 - 1", "(2 + 3) × 4 - 1 = 19."),
    ("what is 1 minus 1.25", "1 - 1.25 = -0.25."),
    ("10 / 3", "10 ÷ 3 is about 3.33333, or exactly 10/3."),
    ("what is 5 over 0", "5 ÷ 0 has no answer: nothing can be divided by zero."),
])
def test_a_plain_sum_is_worked_out_exactly(text, said):
    assert nexus_mind.worked_out(text) == said


@pytest.mark.parametrize("text", ["what is 17", "what is love", "2 ** 99999", "7 // 2", "what is 2 + two", "draw 3 x 3 squares",
                                  "what is 3 + (", "", "is 3 times 4 more than 10", "1.2.3 + 4", "(" * 300 + "1+1" + ")" * 300])
def test_what_is_not_a_plain_sum_is_left_alone(text):
    assert nexus_mind.worked_out(text) is None


def test_a_sum_and_what_is_running_need_no_model(mind):
    mind('tell({"answer": "outside"})\n')

    def health():
        return {"ollama": True, "router": False, "local_models": ["a", "b"]}

    told = []
    got = nexus_mind.ask("What is 17 times 23?", emit=told.append, health=health)
    assert got["mind"]["answer"] == "17 × 23 = 391." and "no model" in got["mind"]["by"] and "plan" in told[0]
    got = nexus_mind.ask("Which parts of Kosika are running right now?", health=health)
    assert got["mind"]["answer"] == ("Studio is running. Ollama is running, with 2 models on this laptop. "
                                     "The model router is off. My own mind is ready, on stand-in.")


@pytest.mark.parametrize("text", ["what is the router on github", "how is kosika connected to go", "what is going on", "is the weather on"])
def test_other_asks_are_not_about_what_is_running(text):
    assert nexus_mind.running(text, lambda: {}) is None


@pytest.mark.parametrize("text", ["What can you do that Kosi can't?", "how are you different from kosi"])
def test_how_it_differs_from_kosi_is_written_not_made_up(mind, text):
    mind('tell({"answer": "outside"})\n')
    assert nexus_mind.ask(text)["mind"] == {"answer": nexus_mind.BESIDE_KOSI, "model": "", "by": "Written by hand, with no model"}
    assert not nexus_mind.has_sign("are you a friend of Kosi")
    assert nexus_mind.has_sign("what can Kosi do")
    assert nexus_mind.has_sign("draw a picture of you and Kosi")


ECHO = """import os
tell({"answer": f"{os.getpid()} {given['text']}"})
for line in iter(sys.stdin.readline, ""):
    given = json.loads(line)
    if given["text"] == "please fail":
        tell({"error": "no luck"})
    else:
        tell({"answer": f"{os.getpid()} {given['text']}"})
"""


def say(text):
    return nexus_mind.think(text, [], {"model": "m"}, sys.executable, lambda _: None).split(" ", 1)


def test_one_process_answers_ask_after_ask(mind):
    mind(ECHO)
    first, second = say("one"), say("two")
    assert first[0] == second[0] and [first[1], second[1]] == ["one", "two"]


def test_a_kept_process_that_died_or_failed_is_replaced(mind):
    mind(ECHO)
    first = say("one")
    nexus_mind._kept[1].kill()  # not waited for: the next ask finds out
    second = say("two")
    assert second[1] == "two" and second[0] != first[0]
    with pytest.raises(RuntimeError, match="no luck"):
        say("please fail")
    assert nexus_mind._kept is None and say("three")[1] == "three"


def test_a_kept_process_rests_when_nobody_asks(mind, monkeypatch):
    monkeypatch.setattr(nexus_mind, "IDLE", 0.2)
    mind(ECHO)
    say("one")
    worker = nexus_mind._kept[1]
    nexus_mind._rest.join(10)
    assert nexus_mind._kept is None and worker.poll() is not None


def test_only_talk_about_code_brings_the_code_tools(mind):
    mind('tell({"answer": str(given["tools"])})\n')
    for text, wanted in [("tell me something nice about kosika", "False"), ("check this workflow for me", "True")]:
        assert nexus_mind.think(text, [], {"model": "m"}, sys.executable, lambda _: None) == wanted
