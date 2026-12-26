"""Nexus's own mind: which asks reach it, and what happens when it cannot answer.
A stand-in worker plays Pydantic AI, so no model, key or network is used."""

import sys

import pytest

from kosika import kosi_voice, nexus_mind, nexus_worker
from kosika.mcp_server import test_program as run_program_tests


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
    assert first["mind"] == {"answer": "0 before: hello there friend", "model": "stand-in", "by": ""}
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


TESTS = 'test "twice" {\n  expect twice(4) == 8\n}\n'
TWICE = "fn twice(n: Number) -> Number { return n * 2 }\n"


@pytest.mark.parametrize("text, wanted", [
    ("Write a Kosika program that doubles a number.\n\n" + TESTS, {"job": "write", "tests": TESTS}),
    ("can you make me a kosika function that counts words", {"job": "write", "tests": ""}),
    ("Explain this program\n" + TWICE, {"job": "code"}),
    ("how do loops work in kosika code", {"job": "code"}),
    ("tell me something nice about kosika", {"job": ""}),
    ("write a python function to reverse a string", {"job": "code"}),
])
def test_what_an_ask_wants_with_a_program(text, wanted):
    assert nexus_mind.job_of(text) == wanted


def test_a_program_to_mend_is_checked_first_and_goes_to_its_mind(mind):
    ask = "Why does this fail?\n\n" + TWICE + 'test "t" {\n  let got = twice(4)\n  expect got == 8\n}'
    job = nexus_mind.job_of(ask)
    assert job["job"] == "mend" and job["keep"] == {"twice": "fn twice(n: Number) -> Number"} and "Expected 'expect'" in job["found"][0]
    assert not nexus_mind.has_sign(ask) and not nexus_mind.has_sign("Write a kosika program that draws a card")
    mind('tell({"step": "kosika_test"})\ntell({"answer": str(len(given["text"]))})\n')
    got = nexus_mind.ask(ask.replace("n * 2", "n * 3") + "\n" + "// more\n" * 100)
    assert int(got["mind"]["answer"]) > 500 and "Kosika tested it" in got["mind"]["by"]


def test_the_language_card_is_true():
    got = run_program_tests({"source": nexus_worker.program_in(nexus_worker.CARD)})
    assert got["ok"] and got["passed"] == 1
    assert len(nexus_worker.CARD) < 2500


def test_a_program_is_found_in_a_reply():
    assert nexus_worker.program_in("Here:\n```kosika\n" + TWICE + "```\nAll tests pass!") == TWICE
    assert nexus_worker.program_in(TWICE) == TWICE
    assert nexus_worker.program_in("I'll fix that.") == ""
    tricky = 'test "a } b" {\n  // }\n  expect f("}") == "{"\n}\n'
    assert nexus_worker.without_tests(TWICE + tricky + "fn g() -> Number { return 1 }") == TWICE + "\nfn g() -> Number { return 1 }"


def test_only_code_says_how_the_tests_went():
    given = {"job": "write", "tests": TESTS}
    good = nexus_worker.told_of(TWICE + TESTS, run_program_tests({"source": TWICE + TESTS}), given)
    assert good.startswith("Kosika ran your test on this program, and it passed.") and TWICE in good
    wrong = TWICE.replace("* 2", "* 3") + TESTS
    bad = nexus_worker.told_of(wrong, run_program_tests({"source": wrong}), given)
    assert "did not get this right" in bad and "left is 12, right is 8" in bad and "passed" not in bad
    assert "nobody checked" in nexus_worker.told_of(TWICE, run_program_tests({"source": TWICE}), {"job": "write"})


def test_a_changed_first_line_is_pointed_out():
    given = {"job": "mend", "found": ["x"], "keep": {"twice": "fn twice(n: Number) -> Text"}}
    said = nexus_worker.told_of(TWICE, run_program_tests({"source": TWICE}), given)
    assert "I changed the first line of twice. It was: fn twice(n: Number) -> Text" in said
    given["keep"] = nexus_worker.heads_of(TWICE)
    assert "first line" not in nexus_worker.told_of(TWICE, run_program_tests({"source": TWICE}), given)


def test_a_brief_for_a_study_site_reaches_kosika_whole(mind, monkeypatch):
    brief = "Build me a study website about cells.\n" + "Notes: cells divide. " * 300
    seen = []
    monkeypatch.setattr(nexus_mind.kosi_memory, "remembered_ask", lambda text, ask, **_: seen.append(text) or {"tool": "Study site", "steps": []})
    assert nexus_mind.ask(brief)["tool"] == "Study site" and seen == [brief.strip()]


def test_each_try_is_told_live_and_kept_with_the_answer(mind):
    mind('for state in ("writing", "failed"):\n    tell({"try": {"n": 1, "of": 3, "state": state, "text": "fn", "faults": []}})\ntell({"answer": "done"})\n')
    told = []
    answer = nexus_mind.ask("hello there friend", emit=told.append)
    assert [e["try"]["state"] for e in told if "try" in e] == ["writing", "failed"]
    assert [t["state"] for t in answer["mind"]["tries"]] == ["failed"]


def test_a_fault_is_marked_on_its_line():
    program = 'fn one() -> Number { return 2 }\n\ntest "one is one" {\n  expect one() == 1\n}\n'
    marks = nexus_worker.marks_of(program, run_program_tests({"source": program}))
    assert marks[0]["line"] == 4 and marks[0]["message"]
    assert nexus_worker.marks_of("fn one( {", run_program_tests({"source": "fn one( {"}))[0]["line"] == 1
    assert nexus_worker.marks_of(program, {"ok": True}) == []


def test_a_half_written_reply_shows_only_its_program():
    assert nexus_worker.so_far("Sure! Here") == ""
    assert nexus_worker.so_far("Sure!\n```kosika\nfn a() -> Nu") == "fn a() -> Nu"
    assert nexus_worker.so_far("```kosika\nfn a()\n```\nIt works.") == "fn a()"


def test_habits_from_other_languages_are_put_right_by_rule():
    wrong = """fn hours(minutes: Number) -> Text {
  let all = 0;
  for i in 0..(2 - 1) { all += i; }
  let whole = minutes / 60.floor()
  return whole.to_text() + ' h; it\\'s "ok"'
}
""".replace("it\\'s \"ok\"", "ok") + 'test "h; let x = 1" {\n  let got = hours(125)\n  expect got == "2 h; ok"\n}\n'
    right, notes = nexus_worker.tidied(wrong)
    assert run_program_tests({"source": right})["ok"], right
    assert "var all = 0\n" in right and "0.until(2 - 1)" in right and "(minutes / 60).floor()" in right and 'test "h; let x = 1"' in right and "  got = hours" in right
    assert len(notes) == 6 and nexus_worker.tidied(right) == (right, [])


def test_a_new_test_is_its_own_job_and_the_program_is_kept():
    program = "record Tank { litres: Number }\n\nfn main(tank: Tank) -> Tank { return tank }\n"
    assert nexus_mind.job_of("Add a test to this Kosika program, with three checks. What it does: nothing.\n\n" + program) == {"job": "test", "source": program}
    assert nexus_mind.job_of("Write a Kosika program that must pass this test:\ntest \"t\" { expect one() == 1 }")["job"] == "write"


def test_a_rule_mends_a_let_with_no_model(mind):
    mind('tell({"answer": "outside"})\n')
    ask = "Why does this fail?\nfn twice(n: Number) -> Number {\n  return n * %d\n}\ntest \"t\" {\n  let got = twice(4)\n  expect got == 8\n}"
    told = nexus_mind.ask(ask % 2)["mind"]
    assert told["model"] == "" and "  got = twice(4)" in told["answer"] and "got 'let'" in told["answer"] and nexus_worker.LET in told["answer"]
    assert told["tries"][0]["state"] == "passed"
    # Another fault is left: that is for the mind.
    assert nexus_mind.ask(ask % 3)["mind"]["answer"] == "outside"


def test_code_typed_on_one_line_is_still_code():
    ask = 'Write a Kosika program with one function, one() -> Number. It must pass:test "one" { expect one() == 1 expect one() < 2 }'
    lines = nexus_mind.on_lines(ask)
    assert lines.endswith('test "one" {\n  expect one() == 1\n  expect one() < 2\n}')
    assert nexus_mind.job_of(lines) == {"job": "write", "tests": 'test "one" {\n  expect one() == 1\n  expect one() < 2\n}\n'}
    broken = 'Fix this: fn twice(n: Number) -> Number { return n * 3 } test "t" { expect twice(4) == 8 }'
    job = nexus_mind.job_of(nexus_mind.on_lines(broken))
    assert job["job"] == "mend" and "twice(4) == 8" in job["found"][0]
    for text in ("hello there", 'fn a() -> Number {\n  return 1\n}\n\ntest "a" {\n  expect a() == 1\n}\n'):
        assert nexus_mind.on_lines(text) == text


def test_a_program_goes_to_the_model_that_writes_best(monkeypatch):
    from kosika import kosi_voice

    monkeypatch.delenv("NEXUS_MODEL", raising=False)
    monkeypatch.setattr(kosi_voice, "place", lambda: "laptop")
    monkeypatch.setattr(kosi_voice, "_installed", lambda: ["qwen2.5-coder:3b", "qwen3:1.7b"])
    assert [nexus_mind.model(job)["model"] for job in ("", "code", "write", "mend")] == ["qwen3:1.7b"] * 2 + ["qwen2.5-coder:3b"] * 2
    monkeypatch.setattr(kosi_voice, "_installed", lambda: ["qwen3:1.7b"])
    assert nexus_mind.model("write")["model"] == "qwen3:1.7b"


@pytest.mark.parametrize("free, awake, slept", [
    (2 * 2**30, ["qwen3:1.7b", "someone-elses:7b"], ["qwen3:1.7b"]),
    (8 * 2**30, ["qwen3:1.7b"], []),
    (None, ["qwen3:1.7b"], []),
    (2 * 2**30, ["qwen3:1.7b", "qwen2.5-coder:3b"], []),
])
def test_a_model_makes_room_only_when_memory_is_short(monkeypatch, free, awake, slept):
    sent = []

    def ollama(path, body=None):
        if body:
            sent.append(body)
            return {}
        return {"models": [{"name": name, "size": 2 * 2**30} for name in (awake if path == "/api/ps" else ["qwen2.5-coder:3b"])]}

    monkeypatch.setattr(nexus_mind, "_ollama", ollama)
    monkeypatch.setattr(nexus_mind, "_free", lambda: free)
    monkeypatch.setattr(nexus_mind, "_woken", set())
    here = kosi_voice.OLLAMA + "/v1"
    assert nexus_mind.make_room({"model": "qwen3:1.7b", "base_url": here}) == []
    assert nexus_mind.make_room({"model": "groq:any"}) == []
    assert nexus_mind.make_room({"model": "qwen2.5-coder:3b", "base_url": here}) == slept
    assert sent == [{"model": name, "keep_alive": 0} for name in slept]


def test_a_first_line_you_asked_for_is_the_one_you_get():
    ask = "Write a Kosika program with one function, stars(score: Number) -> Number. It must pass: expect stars(0) == 0"
    asked = nexus_worker.heads_asked(ask)
    assert asked == {"stars": "fn stars(score: Number) -> Number"}
    assert nexus_worker.with_heads("fn stars(score: Number?) -> Number {\n  return 1\n}\nfn b(x: Text) -> Text { return x }", asked) == (
        "fn stars(score: Number) -> Number {\n  return 1\n}\nfn b(x: Text) -> Text { return x }")
    assert nexus_worker.heads_asked("every_other(items: Text[]) -> Text[]. The first") == {"every_other": "fn every_other(items: Text[]) -> Text[]"}
    assert nexus_worker.heads_asked("Write a program that adds two numbers (a and b)") == {}


CLAMP = """fn clamp(n: Number, low: Number, high: Number) -> Number {
  if n >= low and n <= high { return n }
  if n < low { return low }
  return high
}

test "clamp" {
  expect clamp(5, 1, 10) == 5
  expect clamp(0, 1, 10) == 1
  expect clamp(15, 1, 10) == 10
}
"""


def test_only_an_edge_that_matters_is_pointed_out():
    noticed = {}
    for was, _, moved in nexus_worker.edges_of(CLAMP):
        probe, asked = nexus_worker.probe_of(CLAMP, moved)
        got = run_program_tests({"source": probe})
        assert not got.get("problems"), got
        noticed[was] = [asked[int(t["name"])] for t in got["tests"] if not t["passed"]][:1]
    # At n == high or n == low the last two give the same number either way.
    assert noticed == {"n >= low": ["clamp(1, 1, 10)"], "n <= high": [], "n < low": []}


def test_the_hint_about_the_ends_of_a_list_is_true():
    program = "fn swap(words: Text[]) -> Text[] {\n  if words.length() < 2 { return words }\n  return [%s].concat(words.slice(1, words.length() - 1)).concat([%s])\n}\ntest \"swap\" { expect swap([\"a\", \"b\", \"c\"]) == [\"c\", \"b\", \"a\"] }"
    stuck = program % ("words.last()", "words.first()")
    faults = nexus_worker.faults_of(run_program_tests({"source": stuck}))
    assert "items[0]" in nexus_worker.hints_for(stuck, faults)
    mended = program % ("words[words.length() - 1]", "words[0]")
    assert run_program_tests({"source": mended})["ok"] and not nexus_worker.hints_for(mended, faults)


def test_the_longer_card_for_a_round_is_true():
    functions = nexus_worker.MORE.split("```")[1].removeprefix("kosika")
    got = run_program_tests({"source": functions + """
test "the functions on the card" {
  expect digits_from_the_end(120) == [0, 2, 1]
  expect shout_vowels("abe") == "AbE"
  expect first_rise([3, 2, 5]) == 2
  expect first_rise([3]) == -1
  expect either_bit(12, 10) == 6
}

test "what it says to write instead" {
  expect 3.power(2) == 9
  expect 3.min(2) == 2
  expect (7 / 2).floor() == 3
  expect "abc".chars()[1] == "b"
  expect "abcdefghijklmnopqrstuvwxyz".index_of("c").or(-1) == 2
  expect "0123456789".contains("7")
  expect "A".is_upper_letter()
  expect [1, 2, 1].count(1) == 2
  expect [1, 2] == [1, 2]
  expect 2.to_fixed(2) == "2.00"
}
"""})
    assert got["ok"], got


def test_more_habits_are_put_right_by_rule():
    wrong = """fn picked(xs: Number[], word: Text) -> Number[] {
  let out = []
  for x in xs {
    if x > 1 && !(x == 3) { out.append(x) }
    out.append(x // 2)
  }
  if xs.at(xs.len() - (1 + 0)) == 1 || word.chars().equals(xs) {
    return []
  } elif xs.length() > 9 {
    return xs
  } else {
    return out
  }
}
"""
    right, notes = nexus_worker.tidied(wrong)
    assert right == """fn picked(xs: Number[], word: Text) -> Number[] {
  var out: Number[] = []
  for x in xs {
    if x > 1 and not (x == 3) { out = out.append(x) }
    out = out.append((x / 2).floor())
  }
  if xs[xs.length() - (1 + 0)] == 1 or word.chars() == xs {
    return []
  } else if xs.length() > 9 {
    return xs
  }
  return out
}
"""
    assert notes and nexus_worker.tidied(right) == (right, [])


@pytest.mark.parametrize("line", [
    'let a = "x && y || !z // 2"', "let a = 5  // half of it // 2 is 2", "out = out.append(1)", "if a != b { return 1 }",
    "let total = xs.concat(ys).length()"])
def test_what_is_right_already_is_left_alone(line):
    source = f"fn f(n: Number) -> Number {{\n  {line}\n  return n\n}}\n"
    assert nexus_worker.tidied(source)[0] == source


@pytest.mark.parametrize("line, hint", [
    ("let a = xs.get(1)", "xs[i]"), ("let a = t[0]", "text.chars()[i]"), ('let a = t.append("b")', "+"), ("let a = n ** 2", "x.power(2)"),
    ("let a = n ^ 2", "n % 2"), ("let a = n.xor(2)", "n % 2"), ("let a = (n > 1 ? 1 : 2)", "if a { b }"), ("let a = f(n - 1, t, xs)", "while loop"), ("let a = n.to_text(2)", "takes nothing"), ('let a = t >= "a"', "no order"), ("n = n + 1", "copy it"),
    ("let a = t.is_digit()", "0123456789")])
def test_a_hint_says_what_to_write_instead(line, hint):
    program = f"fn f(n: Number, t: Text, xs: Number[]) -> Number {{\n  {line}\n  return n\n}}\n"
    faults = nexus_worker.faults_of(run_program_tests({"source": program}))
    assert faults and hint in nexus_worker.hints_for(program, faults), faults


def test_a_fraction_where_a_whole_number_belongs_gets_a_hint():
    program = 'fn half(n: Number) -> Number {\n  return n / 2\n}\n\ntest "half" {\n  expect half(5) == 2\n}\n'
    assert ".floor()" in nexus_worker.hints_for(program, nexus_worker.faults_of(run_program_tests({"source": program})))
    assert not nexus_worker.hints_for(program, ["expected half(5) == 2.5 (left is 1.25, right is 2.5)"])


def test_arrows_and_letter_questions_are_written_as_kosika_has_them():
    source = """fn words_in(name: Text) -> Text[] {
  let parts = name.split(".").concat(name.split(" (").filter(t => t.length() > 0 and t != ")")).filter((p) => p != "")
  return parts.map(p => p.chars().filter(c => c.is_alpha() or c.is_digit()).join(""))
}
test "words" { expect words_in("a1-.B2 (c") == ["a1", "B2c", "a1B2", "c"] }"""
    mended, notes = nexus_worker.tidied(source)
    assert "=>" not in mended and len(notes) == 2, mended
    assert run_program_tests({"source": mended})["ok"], (mended, run_program_tests({"source": mended}))
    assert nexus_worker.tidied(mended) == (mended, [])
    for left in ('  let a = "xs.filter(x => x)"\n', "  let a = xs.map(x => { x })\n"):
        assert nexus_worker.arrows(left) == left


def test_a_lone_quote_and_a_letter_by_its_place_are_mended():
    source = """fn marks(line: Text, xs: Text[]) -> Number {
  var n = 0
  for i in 0.until(line.length()) {
    if line[i] == '"' or line[i] == "'" { n = n + 1 }
    if ['"'].contains(xs[0]) { n = n + 10 }
  }
  return n
}
test "marks" { expect marks("a'b", ["x"]) == 1 }"""
    mended, _ = nexus_worker.tidied(source)
    assert "xs[0]" in mended and run_program_tests({"source": mended})["ok"], mended
    assert nexus_worker.tidied(mended) == (mended, [])
    fine = 'fn f(a: Text) -> Text {\n  return "say \'x\' or a[0]" + a\n}\n'
    assert nexus_worker.tidied(fine) == (fine, [])


def test_a_slice_with_no_end_and_a_fence_inside_a_text():
    source = 'fn rest(t: Text, n: Number) -> Text { return t.slice(n + 1) }\ntest "rest" { expect rest("abc", 0) == "bc" }\n'
    mended, notes = nexus_worker.tidied(source)
    assert notes and run_program_tests({"source": mended})["ok"], mended
    program = 'fn fence(t: Text) -> Bool {\n  return t.starts_with("```") or t.contains("\\n  ```")\n}\n'
    for reply in (f"Here:\n```kosika\n{program}```\nDone.", f"```kosika\n{program.strip()}```", f"```kosika\n{program}"):
        assert nexus_worker.program_in(reply) == program


def test_a_question_asked_the_wrong_way_round_is_named():
    turned = """fn kind(declared: Text) -> Text {
  let low = declared.lower()
  if "char".contains(low) { return "TEXT" }
  return "NUMERIC"
}
test "kind" { expect kind("varchar(20)") == "TEXT" }"""
    faults = nexus_worker.faults_of(run_program_tests({"source": turned}))
    assert 'write low.contains("char")' in nexus_worker.hints_for(turned, faults)
    letters = 'fn vowels(s: Text) -> Number { return (for c in s.chars() where "aeiou".contains(c) { c }).length() }\ntest "v" { expect vowels("A") == 1 }'
    faults = nexus_worker.faults_of(run_program_tests({"source": letters}))
    assert faults and not nexus_worker.hints_for(letters, faults)


def test_an_ending_is_not_looked_for_with_index_of():
    first = """fn root(word: Text) -> Text {
  let at = word.index_of("s").or(-1)
  if at >= 0 { return word.slice(0, at) }
  return word
}
test "root" { expect root("tests") == "test" }"""
    faults = nexus_worker.faults_of(run_program_tests({"source": first}))
    assert "ends_with" in nexus_worker.hints_for(first, faults)
    assert not nexus_worker.hints_for(first.replace("index_of", "ends_with"), faults)
