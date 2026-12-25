"""Kosi's study site builder: the plan, the build, the checks in a real
browser, the one mend, the record and its replay (kosika/study_site.py)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

from kosika import kosi_door, kosi_gate, page_browser, study_site
from kosika.kosi_gate import Gate, GateError
from kosika.study_check import judge
from kosika.study_site import StudyError

BRIEF = """I'm learning about rivers. Please make me a study website with flashcards, a quiz of 6 questions,
search, a glossary, progress I can tick off, dark mode, a timer and a print button. I'd like it in yellow.

Notes:
## Shape
- Source: where a river starts
- Mouth: where a river meets the sea
- Meander: a bend in a river
## Work
- Erosion: the wearing away of the banks
- Deposition: dropping what the water carried
- In 1953 the Meander project began
"""

browser = pytest.mark.skipif(page_browser.find_browser() is None, reason="no Edge or Chrome on this computer")


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    if page_browser.find_browser() is None:
        pytest.skip("no Edge or Chrome on this computer")
    root = tmp_path_factory.mktemp("studies")
    run = study_site.propose(BRIEF, root)["run"]
    return root, study_site.build(run, root, yes="a test")


def test_a_plan_builds_nothing_and_waits(tmp_path):
    record = study_site.propose(BRIEF, tmp_path)
    folder = tmp_path / record["run"]
    assert sorted(p.name for p in folder.iterdir()) == ["brief.txt", "record.json"]
    assert record["state"] == "proposed" and record["yes"] is None
    assert study_site.waiting(tmp_path) == {record["run"]}


def test_a_brief_without_notes_gets_a_plain_answer(tmp_path):
    with pytest.raises(StudyError, match="no notes"):
        study_site.propose("Make me a study website about rivers", tmp_path)
    assert list(tmp_path.iterdir()) == []


@browser
def test_it_passes_after_exactly_one_mend(done):
    root, record = done
    first, second = record["attempts"]
    failed = {c["id"] for c in first["checks"] if not c["passed"]}
    assert failed == {"quiz", "readable"}  # five terms for six questions; yellow words on white
    assert [m["after"] for m in second["mend"]] == ["quiz", "readable"]
    assert all(c["passed"] for c in second["checks"]) and record["state"] == "passed"


@browser
def test_every_wish_in_the_plan_has_a_check(done):
    _root, record = done
    checked = {c["for"] for c in record["attempts"][-1]["checks"]}
    assert {w["kind"] for w in record["plan"]["read"]["wishes"]} <= checked


@browser
def test_a_replay_comes_out_the_same_and_a_changed_record_does_not(done, tmp_path):
    root, record = done
    told = study_site.replay(study_site.load(root / record["run"]), tmp_path / "again")
    assert told["same"], told
    forged = json.loads(json.dumps(record))
    forged["attempts"][-1]["checks"][0]["saw"] = "something nicer"
    assert study_site.replay(forged, tmp_path / "forged")["differs"] == ["the check results"]
    forged["asked"]["text"] += "- one more fact\n"
    with pytest.raises(StudyError, match="fingerprint"):
        study_site.replay(forged, tmp_path / "third")


@browser
def test_a_run_is_built_once(done):
    root, record = done
    with pytest.raises(StudyError, match="already started"):
        study_site.build(record["run"], root)


@browser
@pytest.mark.parametrize(("file", "old", "new", "caught"), [
    ("glossary.html", "where a river starts", "where a river ends", "glossary"),
    ("index.html", 'href="quiz.html"', 'href="quizz.html"', "links"),
    ("index.html", "<main>", '<main><img src="https://example.org/a.png">', "offline"),
    ("topic-1.html", "Meander", "Oxbow", "notes"),
    ("data.js", '"right":0', '"right":1', "quiz"),
    ("site.js", "kept.set('known'", "kept.get('known'", "progress"),
    ("site.js", "score++", "score += 2", "quiz"),
    ("site.js", "window.STUDY,", "window.STUDDY,", "opens"),
    ("site.css", "body{margin:0 auto", "body{min-width:900px;margin:0 auto", "fits"),
    ("site.js", "Date.now()) / 1000", "Date.now()) / 1e9", "timer"),
])
def test_a_broken_site_is_caught(done, tmp_path, file, old, new, caught):
    root, record = done
    site = tmp_path / "site"
    shutil.copytree(root / record["run"] / "site", site)
    text = (site / file).read_text(encoding="utf-8")
    assert old in text
    (site / file).write_text(text.replace(old, new), encoding="utf-8")
    checks = judge(site, BRIEF, record["plan"]["read"], tmp_path / "browser", only=caught)
    assert [caught] == [c["id"] for c in checks]
    assert caught in {c["id"] for c in checks if not c["passed"]}


def test_no_browser_means_unchecked_never_passed(tmp_path, monkeypatch):
    monkeypatch.setattr(page_browser, "find_browsers", lambda: [])
    record = study_site.build(study_site.propose(BRIEF, tmp_path)["run"], tmp_path)
    assert record["state"] == "unchecked" and "nobody has checked it" in record["told"]


@pytest.mark.parametrize("run", ["../outside", "study-none", "", 7])
def test_only_a_run_of_its_own_can_be_built(tmp_path, run):
    with pytest.raises(StudyError):
        study_site.build(run, tmp_path)


# -- in Kosi's chat, behind the gate ------------------------------------------

def test_kosi_plans_first_and_builds_only_on_a_yes(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path))
    monkeypatch.setattr(study_site, "_attempts", lambda folder, record, tell: record.update(state="passed", told="checked"))
    got = kosi_door._answer(BRIEF + "- padding: so the brief is longer than the usual cut " * 12)
    assert got["tool"] == "Study site" and got["chat"]["text"].endswith("Shall I build it?")
    act = got["actions"][0]
    assert study_site.waiting() == {act["params"]["run"]}
    gate = Gate([study_site.build_action()])
    card = gate.propose(act["action"], act["params"])
    assert "Nothing is published" in card["ask"] and study_site.waiting()
    assert gate.answer(card["id"], False, card["action"], card["params"])["ran"] is False
    assert study_site.waiting(), "a no builds nothing"
    card = gate.propose(act["action"], act["params"])
    told = gate.answer(card["id"], True, card["action"], card["params"])
    assert told["state"] == "done" and "index.html" in told["result"]["told"] and not study_site.waiting()
    with pytest.raises(GateError):
        gate.propose(act["action"], act["params"])


@pytest.mark.parametrize("text", ["make the menu on my site bigger", "build me a website", "watch https://site.org/page for news", "make me a study schedule", "quiz me on physics"])
def test_other_asks_go_where_they_went(text):
    assert not study_site.wanted(text)


def test_the_gate_lists_it():
    assert "site.build" in {a.name for a in kosi_gate.studio_actions(object())}


@browser
def test_only_my_notes_is_one_page_with_nothing_added(tmp_path):
    run = study_site.propose("Make me a study website with only my notes in a list, nothing else.\n\nNotes:\n- The femur is the longest bone\n- The skull has 22 bones\n- Ribs protect the lungs\n", tmp_path)["run"]
    record = study_site.build(run, tmp_path, yes="a test")
    assert record["state"] == "passed", record["told"]
    assert [p.name for p in (tmp_path / run / "site").glob("*.html")] == ["index.html"]


@browser
def test_wishes_read_as_notes_do_not_pass(done, tmp_path):
    """The checker looks for the "Notes:" line itself, so a reader that cut the brief too early is caught."""
    root, record = done
    read = record["plan"]["read"]
    early = {**read, "notes": "search, a glossary\n" + read["notes"]}
    [found] = judge(root / record["run"] / "site", BRIEF, early, tmp_path, only="notes")
    assert not found["passed"] and "taken for a fact" in found["saw"]


@browser
def test_the_browser_has_no_internet_even_behind_a_proxy(tmp_path, monkeypatch):
    import http.server
    import threading

    asked: list[str] = []

    class Proxy(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_error(404)

        do_CONNECT = do_GET

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        monkeypatch.setenv(name, f"http://127.0.0.1:{server.server_address[1]}")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    page = tmp_path / "index.html"
    page.write_text('<!doctype html><title>x</title><img src="http://example.com/a.png">', encoding="utf-8")
    try:
        with page_browser.Browser(tmp_path / "profile") as b:
            b.open(page)
            b.run("new Promise(done => setTimeout(done, 1000))")
    finally:
        server.shutdown()
    assert asked == []


@browser
def test_every_part_of_the_brief_is_accounted_for_and_a_dropped_one_is_caught(done, tmp_path):
    root, record = done
    plan = record["plan"]
    assert [r["words"] for r in record["account"]] == [r["words"] for r in plan["account"]]
    assert all(r["checked"] == "passed" for r in record["account"] if r["state"] == "built")
    assert "parts of your ask" in study_site.result(record, root)["told"]
    short = {**plan, "account": [r for r in plan["account"] if "timer" not in r["words"]]}
    [found] = judge(root / record["run"] / "site", BRIEF, plan["read"], tmp_path, only="account", plan=short)
    assert not found["passed"] and "timer" in found["saw"]


def test_a_wish_made_of_plain_words_is_said_not_dropped(tmp_path):
    """Round 2's sealed briefs: these went missing from the plan without a word."""
    record = study_site.propose("Make me a study site with a quiz. Let me add a small note next to each fact.\n\nNotes:\n- Source: where a river starts\n- Mouth: where it meets the sea\n- Delta: land at the mouth\n", tmp_path)
    assert "No: “Let me add a small note next to each fact”" in record["plan"]["told"]


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in browser is a shell script")
def test_a_browser_that_stops_at_once_gives_way_to_the_next(tmp_path, monkeypatch):
    broken = tmp_path / "broken-browser"
    broken.write_text("#!/bin/sh\necho 'FATAL: No usable sandbox!' >&2\nexit 3\n", encoding="utf-8")
    broken.chmod(0o755)
    page = tmp_path / "index.html"
    page.write_text("<!doctype html><title>here</title>", encoding="utf-8")
    good = page_browser.find_browsers()
    monkeypatch.setattr(page_browser, "find_browsers", lambda: [str(broken), *good])
    with page_browser.Browser(tmp_path / "profile") as b:
        b.open(page)
        assert b.run("document.title") == "here"
    monkeypatch.setattr(page_browser, "find_browsers", lambda: [str(broken)])
    with pytest.raises(page_browser.BrowserError, match="No usable sandbox"):
        page_browser.Browser(tmp_path / "profile").__enter__()


def test_the_browser_is_given_its_folder_in_full():
    """`--out sites` started no browser on Windows, so nothing was checked."""

    browser = page_browser.Browser(Path("profile"), "any-browser")
    assert browser.profile == Path.cwd() / "profile"
    assert browser._log.parent == browser.profile
