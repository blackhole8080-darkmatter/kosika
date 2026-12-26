"""Kosi builds a whole app from a brief: reading it (kosika/app_reader.py),
Nexus's rules (app_nexus.py), the app Kosika writes (app_builder.kos), the
judge that uses it in a real browser (app_check.py), and the record and its
replay (app_build.py). No model: its answers are written out here."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from kosika import app_build, app_nexus, app_reader, engines, kosi_door, nexus_mind, page_browser
from kosika.app_check import TODAY, Things, fits, judge, must_have
from kosika.kosi_gate import GateError

BRIEF = """I need a small app for my garden.

It should:
- keep my plants, and which bed each one is in
- log every time I water one, with how many litres
- remind me which plants need planting out soon
- show how much water I used each week
- show my streak of days in a row
- suggest what to plant next
- let me set a goal of 40 litres a week
- turn the height into a size for each plant
"""
THINGS = {"title": "Garden log", "look": "shadow", "things": [
    {"name": "Plant", "many": "Plants", "fields": [
        {"name": "name", "kind": "text"}, {"name": "bed", "kind": "choice", "options": ["front", "back"]}, {"name": "planting day", "kind": "due"},
        {"name": "height", "kind": "number"}, {"name": "done", "kind": "yesno"}, {"name": "streak", "kind": "number"}]},
    {"name": "Watering", "many": "Waterings", "fields": [
        {"name": "plant", "kind": "link", "link": "plants"}, {"name": "day", "kind": "happened"}, {"name": "litres", "kind": "number"}]}]}
SIZE = "fn rule_5(height: Number) -> Text {\n  if height >= 100 { return \"tall\" }\n  return \"short\"\n}"

browser = pytest.mark.skipif(page_browser.find_browser() is None or engines.get("go").command() is None, reason="needs Edge or Chrome, and the Go engine")


class Scripted:
    """A model whose answers are known beforehand."""

    model = "scripted"

    def __init__(self, programs: list[str] | None = None) -> None:
        self.asked: list[dict[str, str]] = []
        self.programs = programs or [SIZE]

    def __call__(self, name, system, user, schema, most):
        self.asked.append({"question": name, "answer": user})
        if name == "the things":
            return json.loads(json.dumps(THINGS))
        if name.startswith("examples"):
            return {"examples": [{"height": 100, "answer": "tall"}, {"height": 99, "answer": "short"}, {"height": 5, "answer": "short"}]}
        ways = {w["properties"]["part"]["const"] for w in schema["properties"].get("answer", {"items": {"anyOf": []}})["items"]["anyOf"]}
        wish = user.split("The wish: ")[1].split("\n")[0]
        if ways:
            part = next(p for p in ("chart of amounts", "sum", "rule", "list", "kept") if p in ways)
            of = "watering" if re.search("water|litres|streak", wish) else "plant"
            return {"answer": [{"part": part, "of": of}] * 2}
        filled = {"title": "Soon to plant", "tests": [], "field": "litres", "how": "total", "by": "each week", "fields": ["height"], "says": "tall from 100, else short"}
        if "how" in schema["properties"] and "says" in schema["properties"]:
            filled |= {"how": "text", "title": "Size"}
        if "limit" in wish or "goal" in wish:  # a blank the wish says nothing about
            filled["tests"] = [{"field": "litres", "is": "more than", "value": 3}]
        return {k: filled[k] for k in schema["properties"]}

    def words(self, name, system, user, most, schema=None):
        self.asked.append({"question": name, "answer": user})
        return "```kosika\n" + self.programs.pop(0) + "\n```"


# ------------------------------------------------------------------ reading

def test_both_tables_of_conditions_are_the_same():
    source = app_build.PROGRAM.read_text(encoding="utf-8")
    table = source[source.index("fn ap_tests_for"):source.index("// ----", source.index("fn ap_tests_for"))]
    for kind, tests in app_reader.TESTS.items():
        row = re.search(r'case "%s" \{ \[(.*?)\] \}' % kind, table) or re.search(r"case _ \{ \[(.*?)\] \}", table)
        assert tuple(json.loads("[" + row[1] + "]")) == tests, kind


def test_a_brief_is_cut_into_wishes_and_nothing_is_lost():
    wishes = app_reader.wishes_of("I run a lot. It should log my runs, show how far I ran each week, and remind me to rest. No ads please.")
    assert [w for w, asks in wishes if asks] == ["It should log my runs", "show how far I ran each week", "remind me to rest."]
    assert [w for w, asks in wishes if not asks] == ["I run a lot.", "No ads please."]


def test_a_line_of_a_list_is_a_wish_whatever_its_verb():
    wishes = app_reader.wishes_of("It should:\n- turn my marks into a grade\n- big buttons for my thumbs\n- I'm often in a hurry")
    assert [asks for _w, asks in wishes] == [True, True, False]


def test_a_wish_with_no_part_is_owned_up_to():
    class Unsure(Scripted):
        def __call__(self, name, *rest):
            return {"answer": [{"part": "no wish"}]} if name.startswith("wish") else super().__call__(name, *rest)

    row = app_reader.read("It should:\n- big buttons for my thumbs", Unsure())["account"][0]
    assert row["state"] == "cannot" and row["why"]


def test_minutes_for_which_exam_follow_two_links():
    text = {"name": "name", "kind": "text"}
    things = app_reader.mended([
        {"name": "Exam", "many": "Exams", "fields": [text]},
        {"name": "Topic", "many": "Topics", "fields": [text, {"name": "exam", "kind": "link", "link": "exam"}]},
        {"name": "Session", "many": "Sessions", "fields": [{"name": "topic", "kind": "link", "link": "topic"}, {"name": "day", "kind": "happened"}, {"name": "minutes", "kind": "number"}]}])
    assert app_reader.split_by("show my minutes each week, and for which exam", things[2], things) == [("exam", "topic.exam")]
    assert app_reader.split_by("how long per topic", things[2], things) == [("topic", "topic")]
    assert app_reader.split_by("exams per session", things[0], things) == [("session", "")], "known, and not possible"

    class Weekly(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return {"title": "Study", "look": "shadow", "things": [{**t, "fields": [{**f} for f in t["fields"]]} for t in things]}
            return {"answer": [{"part": "chart of amounts", "of": "session"}]} if name == "wish 1" else {"title": "x", "how": "total", "field": "minutes", "by": "each week", "tests": []}

    got = app_reader.read("Show how many minutes I studied each week, and for which exam.", Weekly())
    assert [p["by"] for p in got["plan"]["parts"]] == ["each week", "topic.exam"]
    assert got["account"][0]["parts"] == [1, 2]


def test_what_comes_up_often_is_counted_by_that_and_not_by_month():
    class Monthly(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return {"title": "Talks", "look": "shadow", "things": [{"name": "Talk", "many": "Talks", "fields": [
                    {"name": "day", "kind": "happened"}, {"name": "place", "kind": "text"}, {"name": "topic", "kind": "text"}]}]}
            return {"answer": [{"part": "chart of counts", "of": "talk"}]} if name.startswith("wish 1") and "," not in name else {"title": "x", "by": "each month", "tests": []}

    got = app_reader.read("Help me see which topics come up often.", Monthly())
    assert [(p["by"], p["title"]) for p in got["plan"]["parts"]] == [("topic", "Talks by topic")]
    assert got["account"][0]["parts"] == [1]


def test_to_be_shown_which_ones_is_more_than_a_page_of_all():
    assert app_reader.POINTS.search("It should also show me which days I’ve been running behind")
    assert not app_reader.POINTS.search("keep a simple log of which patients I’ve seen")


def test_half_a_wish_is_not_called_built():
    missed = {"does": "missed", "limit": ""}
    assert app_reader.unmet("flag any days I skipped meals or gone over budget", [missed]) == ["a goal or limit"]
    assert app_reader.unmet("show my streak, and the days I skipped", [missed]) == ["days in a row"]
    assert app_reader.unmet("show the days I skipped", [missed]) == []
    assert app_reader.wishes_of("He’s old, slow, and forgetful, so I have to be sure I’m not missing anything.")[0][1] is False


def test_a_goal_of_books_counts_books_by_the_day_they_were_finished():
    books = {"title": "Reading", "look": "shadow", "things": [
        {"name": "Book", "many": "Books", "fields": [{"name": "title", "kind": "text"}, {"name": "start date", "kind": "happened"}, {"name": "end date", "kind": "happened"}]},
        {"name": "Chapter", "many": "Chapters", "fields": [{"name": "chapter number", "kind": "number"}, {"name": "day", "kind": "happened"}]}]}
    ways = app_reader.choices(app_reader.mended(json.loads(json.dumps(books["things"]))))
    assert "sum" not in ways, "chapter numbers are not added up"

    class Reads(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return books
            if "," not in name:
                return {"answer": [{"part": "count", "of": "chapter"}]}
            return {"title": "x", "by": "each month", "tests": []}

    got = app_reader.read("Let me set a goal of finishing one book per week.", Reads())["plan"]["parts"][0]
    assert (got["thing"], got["how"], got["limit"], got["on"]) == ("book", "count", "1", "end date")
    assert got["tests"] == [{"field": "end date", "is": "this week", "value": ""}]


def test_a_goal_of_minutes_goes_by_the_day_that_is_always_filled_in():
    thing = {"name": "session", "fields": [{"name": "started", "kind": "happened"}, {"name": "ended", "kind": "happened"}, {"name": "minutes", "kind": "number"}]}
    part = app_reader.settled({"does": "number", "how": "total", "by": "", "on": "", "tests": []}, "let me set a goal for study minutes per week", thing)
    assert part["tests"] == [{"field": "started", "is": "this week", "value": ""}] and part["on"] == ""


def test_what_a_rule_works_out_is_not_typed_in_as_well():
    class Marks(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return {"title": "Marks", "look": "shadow", "things": [{"name": "Test", "many": "Tests", "fields": [
                    {"name": "name", "kind": "text"}, {"name": "score", "kind": "number"}, {"name": "grade", "kind": "text"}]}]}
            return {"title": "Grade Rule", "how": "text", "fields": ["score"], "says": "A from 90, else F"} if "," in name else {"answer": [{"part": "rule", "of": "test"}]}

    plan = app_reader.read("Work out the grade for each test: A from 90, otherwise F.", Marks())["plan"]
    assert plan["parts"][0]["title"] == "Grade" and [f["name"] for f in plan["things"][0]["fields"]] == ["name", "score"]
    ways = app_reader.choices(app_reader.mended(json.loads(json.dumps(THINGS["things"]))))
    assert app_reader.meant("list the plants that are over 60", ways) == ["list"]


def test_a_form_does_not_ask_for_what_is_only_known_later():
    class Study(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return {"title": "Study", "look": "shadow", "things": [
                    {"name": "Topic", "many": "Topics", "fields": [{"name": "name", "kind": "text"}, {"name": "minutes needed", "kind": "number"}, {"name": "actual study time", "kind": "number"}]},
                    {"name": "Session", "many": "Sessions", "fields": [{"name": "topic", "kind": "link", "of": "Topic"}, {"name": "minutes", "kind": "number"}]}]}
            return {"answer": []}

    topic, _ = app_reader.read("Keep my topics and my study sessions.", Study())["plan"]["things"]
    assert [f["name"] for f in topic["fields"]] == ["name", "minutes needed"]


def test_small_words_are_read_rightly():
    assert not app_reader.ALERTS.search("like when I feel most alert") and app_reader.ALERTS.search("send me a quick alert")
    thing = {"name": "ride", "fields": [{"name": "day", "kind": "happened"}]}
    part = app_reader.settled({"does": "chart", "by": "each day", "tests": []}, "show a simple weekly summary", thing)
    assert part["by"] == "each week"

    class Rides(Scripted):
        def __call__(self, name, *rest):
            return {"title": "Rides", "look": "shadow", "things": [{"name": "Ride", "many": "Rides", "fields": [{"name": "route", "kind": "text"}]}]}

    assert app_reader.read("Track my daily routes and how I feel on each ride.", Rides())["plan"]["things"][0]["fields"][-1]["kind"] == "happened"


def test_words_settle_what_a_wish_means():
    ways = app_reader.choices(app_reader.mended(json.loads(json.dumps(THINGS["things"]))))
    assert app_reader.meant("show my streak", ways) == ["streak"]
    assert app_reader.meant("let me write down how many litres", ways) == ["kept"]
    assert app_reader.meant("suggest what to plant", ways) == ["cannot: needs advice or guessing"]
    assert app_reader.meant("set a goal for each week", ways) == ["count", "sum"]
    assert "timer" not in app_reader.meant("make it nice for me", ways)


def test_small_slips_in_the_things_are_mended():
    text, link = {"name": "name", "kind": "text"}, {"kind": "link"}
    made = app_reader.mended([
        {"name": "Trip", "many": "Trips", "fields": [text, {**link, "name": "bag", "link": "Bags"}, {"name": "photos", **link, "link": "album"}, text]},
        {"name": "Bag", "many": "Bags", "fields": [{"name": "trip", **link, "link": "trip"}, {"name": "size", "kind": "choice", "options": ["big"]}, {"name": "total weight", "kind": "number"}]},
    ])
    kinds = {t["name"]: {f["name"]: f["kind"] for f in t["fields"]} for t in made}
    links = [f["link"] for t in made for f in t["fields"] if f["kind"] == "link"]
    assert len(links) == 1, "two things that wait for each other could never be filled in"
    assert kinds["trip"]["photos"] == "text" and list(kinds["trip"]).count("name") == 1
    assert kinds["bag"]["size"] == "text" and "total weight" not in kinds["bag"]


def test_the_plan_holds_only_what_the_brief_says():
    got = app_reader.read(BRIEF, Scripted())
    parts = {p["wish"]: p for p in got["plan"]["parts"]}
    rows = {r["words"]: r for r in got["account"]}
    assert len(got["account"]) == len(app_reader.wishes_of(BRIEF))
    goal = next(p for p in parts.values() if p["limit"])
    assert goal["limit"] == "40" and goal["tests"] == [{"field": "day", "is": "this week", "value": ""}], "the made-up condition is gone"
    soon = next(r for w, r in rows.items() if w.startswith("remind me"))
    assert soon["state"] == "part" and "cannot call you" in soon["why"]
    assert "planting day" in [t["field"] for t in parts[soon["wish"]]["tests"]]
    assert rows["turn the height into a size for each plant"]["state"] == "built"
    assert next(r for w, r in rows.items() if w.startswith("suggest"))["state"] == "cannot"
    assert "streak" not in [f["name"] for f in got["plan"]["things"][0]["fields"]]


def test_an_ask_for_an_app_is_known():
    assert app_build.wanted("Please build me an app that keeps track of my plants and when I last watered them")
    assert not app_build.wanted("make an app")
    assert not app_build.wanted("How do I build an app that keeps track of my plants and waters them for me?")
    assert not app_build.wanted("draw the solar system with all its planets and the sun in the middle of it")


# -------------------------------------------------------------- Nexus's rules

def test_nexus_spells_a_field_as_the_app_does(tmp_path):
    names = ["type", "Minutes needed", "2nd try", "how-long", "day", "clock"]
    told = json.dumps(names)
    file = tmp_path / "names.kos"
    file.write_text(app_build.PROGRAM.read_text(encoding="utf-8").split('\ntest "')[0] + f"\n\ntest \"names\" {{\n  expect (for name in {told} {{ ap_ident(name) }}) == {json.dumps([app_nexus._name(n) for n in names])}\n}}\n", encoding="utf-8")
    assert all("1 passed, 0 failed" in c["saw"] for c in app_build._tested(file))


def test_nexus_knows_an_app_when_it_is_asked_for_one():
    assert nexus_mind.has_sign("Please build me an app that keeps track of my plants and when I last watered them")


def test_nexus_is_told_what_was_wrong_and_tries_again():
    part = {"title": "Size", "how": "text", "by": "height", "says": "tall from 100, else short"}
    thing = {"name": "plant", "fields": [{"name": "height", "kind": "number"}]}
    ask = Scripted(["fn rule_5(height: Number) -> Text {\n  if height > 100 { return \"tall\" }\n  return \"short\"\n}", SIZE])
    made = app_nexus.write(part, 5, thing, ask)
    assert made["tries"] == 2 and ">= 100" in made["code"]
    assert "Kosika says" in ask.asked[-1]["answer"]


def test_a_rule_that_never_agrees_is_not_used():
    part = {"title": "Size", "how": "text", "by": "height", "says": "tall from 100, else short"}
    thing = {"name": "plant", "fields": [{"name": "height", "kind": "number"}]}
    made = app_nexus.write(part, 5, thing, Scripted(["fn rule_5(height: Number) -> Text { return \"tall\" }"] * 3))
    assert made["code"] == "" and made["tries"] == 3 and made["why"]


# -------------------------------------------------------- the judge's own sums

def test_the_judge_types_things_on_both_sides_of_every_condition():
    plan = {"things": [{"name": "job", "many": "jobs", "fields": [{"name": "name", "kind": "text", "options": [], "link": ""}, {"name": "day", "kind": "due", "options": [], "link": ""},
                                                                    {"name": "hours", "kind": "number", "options": [], "link": ""}]}],
            "parts": [{"thing": "job", "tests": [{"field": "day", "is": "in the next days", "value": "7"}]}, {"thing": "job", "tests": [{"field": "hours", "is": "at most", "value": "3"}]}]}
    made = Things(plan)
    assert made.told_apart == [True, True]
    days = [(r["day"] - TODAY).days for r in made.rows["job"] if r["day"]]
    assert 7 in days and 8 in days, "the edge itself is tried"
    assert not fits({"day": None}, plan["parts"][0]["tests"], plan["things"][0], TODAY)


# ------------------------------------------------------------- the whole thing

@pytest.fixture(scope="module")
def done(tmp_path_factory):
    if page_browser.find_browser() is None or engines.get("go").command() is None:
        pytest.skip("needs Edge or Chrome, and the Go engine")
    root = tmp_path_factory.mktemp("apps")
    ask = Scripted()
    run = app_build.propose(BRIEF, root, ask)["run"]
    assert app_build.waiting(root) == {run}
    return root / run, app_build.build(run, root, ask=ask)


@browser
def test_the_app_is_built_and_every_check_passes(done):
    folder, record = done
    assert record["state"] == "passed", record["told"]
    checks = {c["id"]: c for c in record["attempts"][-1]["checks"]}
    assert {"tests go", "tests python", "keeps plant", "keeps watering", "kept", "phone", "offline"} <= set(checks)
    assert "fn rule_" in (folder / "app.kos").read_text(encoding="utf-8")
    states = {r["words"].split(" ")[0]: (r["state"], r["checked"]) for r in record["account"]}
    assert states["suggest"] == ("cannot", "none") and states["show"] == ("built", "passed")
    assert "Not possible: “suggest what to plant next”" in app_build.result(record, folder.parent)["told"]


@browser
def test_a_run_is_built_once(done):
    folder, _record = done
    with pytest.raises(app_build.AppError, match="already started"):
        app_build.build(folder.name, folder.parent)
    assert app_build.waiting(folder.parent) == set()


@browser
def test_the_replay_asks_no_model_and_comes_out_the_same(done, tmp_path, monkeypatch):
    monkeypatch.setattr(app_reader.Asker, "words", lambda *_a, **_k: pytest.fail("a replay asked a model"))
    told = app_build.replay(app_build.load(done[0]), tmp_path / "again")
    assert told["same"], told["told"]


#: A fault put into the finished app, and the check that must see it.
FAULTS = {
    "a sum that counts": (r"\{ one\.litres \}, \"total\"\)", '{ 1 }, "total")', r"part \d"),
    "a condition turned round": (r"ap_when\(one\.planting_day, \"in the next days\"", 'not ap_when(one.planting_day, "in the next days"', r"part \d"),
    "a remove button that removes nothing": (r"where one\.id != id \{ one \}", "{ one }", "changes plant"),
    "an app that forgets": (r"dressed\(kept\(going, \"\w+\"\), ", "dressed(going, ", "kept"),
    "a form that takes anything": (r"if form\.name\.trim\(\) == \"\"", 'if form.name == "never"', "refuses plant"),
}


@browser
@pytest.mark.parametrize("fault", FAULTS)
def test_the_judge_sees_a_fault_in_the_app(done, tmp_path, fault):
    folder, record = done
    look, put, seen_by = FAULTS[fault]
    source = (folder / "app.kos").read_text(encoding="utf-8")
    broken = re.sub(look, lambda _m: put, source)
    assert broken != source, "the fault was not put in"
    (tmp_path / "app.kos").write_text(broken, encoding="utf-8")
    app_build._page(tmp_path / "app.kos", tmp_path / "app.html")
    plan = app_build._write_app({**record["plan"]["app"], "parts": [{**p, "code": SIZE} for p in record["plan"]["app"]["parts"]]})["plan"]
    failed = [c["id"] for c in judge(tmp_path / "app.html", plan, tmp_path / "browser") if not c["passed"]]
    assert any(re.match(seen_by, f) for f in failed), failed


def test_the_checker_asks_only_for_what_must_be_filled_in():
    def thing(*fields):
        return {"fields": [{"name": n, "kind": k} for n, k in fields]}

    assert must_have(thing(("player", "link"), ("day", "happened"), ("notes", "text"))) is None, "a remark may stay empty"
    assert must_have(thing(("notes", "text"), ("name", "text")))["name"] == "name"
    assert must_have(thing(("notes", "text"), ("litres", "number")))["name"] == "notes", "with nothing else, it is the name"
    assert must_have(thing(("plant", "link"), ("litres", "number")))["name"] == "litres"


def test_a_limit_is_for_the_spending_and_not_for_the_goals():
    money = {"title": "Money", "look": "shadow", "things": [
        {"name": "Spending goal", "many": "Spending goals", "fields": [{"name": "name", "kind": "text"}, {"name": "amount", "kind": "number"}]},
        {"name": "Expense", "many": "Expenses", "fields": [{"name": "name", "kind": "text"}, {"name": "amount", "kind": "number"}, {"name": "day", "kind": "happened"}]}]}

    class Spends(Scripted):
        def __call__(self, name, system, user, schema, most):
            if name == "the things":
                return json.loads(json.dumps(money))
            if "," not in name:
                assert "spending goal" not in json.dumps(schema)
                return {"answer": [{"part": "sum", "of": "expense"}]}
            return {"title": "x", "how": "total", "field": "amount", "tests": []}

    parts = app_reader.read("Flag when I go over my spending limits.", Spends())["plan"]["parts"]
    assert [(p["thing"], p["limit"]) for p in parts] == [("expense", "ask")]
    assert not app_reader.meant("give me a clear picture of what I saved", app_reader.choices(app_reader.mended(money["things"])))[0].startswith("cannot")


def test_the_plan_says_how_each_wish_is_met():
    got = app_reader.read(BRIEF, Scripted())
    told = app_build.told_plan(got["plan"], got["account"]).splitlines()
    assert len(told) == 1 + sum(r["state"] != "said" for r in got["account"])
    assert "- “show how much water I used each week”: bars, “Litres by week”." in told
    assert "- “keep my plants, and which bed each one is in”: you keep your plants there yourself." in told
    assert any("against 40" in line for line in told) and any("not possible" in line for line in told)


def test_no_browser_means_unchecked_never_passed(tmp_path, monkeypatch):
    monkeypatch.setattr(app_build, "_page", lambda file, page: page.write_text("<p>app</p>", encoding="utf-8"))
    monkeypatch.setattr(app_build, "_tested", lambda file: [])
    monkeypatch.setattr(page_browser, "find_browsers", lambda: [])
    ask = Scripted()
    record = app_build.build(app_build.propose(BRIEF, tmp_path, ask)["run"], tmp_path, ask=ask)
    assert record["state"] == "unchecked"


# ------------------------------------------------------------ in Kosi's window

def test_kosi_answers_with_the_plan_and_one_card(tmp_path, monkeypatch):
    monkeypatch.setattr(app_build, "apps", lambda: tmp_path)
    monkeypatch.setattr(app_build, "model_here", lambda: "scripted")
    monkeypatch.setattr(app_reader, "Asker", lambda _model: Scripted())
    heard = []
    got = kosi_door._answer("Build me this app. " + BRIEF, emit=heard.append)
    assert got["tool"] == "App builder" and "Shall I build it?" in got["chat"]["text"]
    assert [a["action"] for a in got["actions"]] == ["app.build"]
    assert any("step" in h for h in heard), "each wish is told while it is read"
    card = app_build.build_action()
    run = got["actions"][0]["params"]["run"]
    assert card.params["run"](run) == run and "Garden log" in card.describe({"run": run})
    with pytest.raises(GateError):
        card.params["run"]("app-not-there")


def test_without_a_model_kosi_says_what_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(app_build, "model_here", lambda: "")
    with pytest.raises(app_build.AppError, match="ollama pull"):
        app_build.propose(BRIEF, tmp_path)
    assert list(Path(tmp_path).iterdir()) == []
