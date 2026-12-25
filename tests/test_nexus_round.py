"""Nexus's rounds: what it may do, what it reads, what it keeps."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import urllib.request
from pathlib import Path

import pytest

from kosika import (
    kosi_voice,
    nexus_laptop,
    nexus_mind,
    nexus_news,
    nexus_own,
    nexus_round,
    nexus_sources,
)
from kosika.engines import native_binary

ROOT = Path(__file__).resolve().parent.parent
PAGE = '''
import os
os.system("echo this must never run")

def count_vowels(sentence: str) -> int:
    """
    Count the vowels in a sentence.

    >>> count_vowels("hello")
    2
    >>> count_vowels("sky")
    0
    >>> count_vowels("AEIOU")
    5
    """

def shout(s):
    """Make a text upper case, letter by letter.

    >>> shout("ab")
    'AB'
    >>> shout("c")
    'C'
    >>> shout("")
    ''
    """
'''
GOOD = '''fn count_vowels(sentence: Text) -> Number {
  // a comment that is not kept
  return (for c in sentence.lower().chars() where "aeiou".contains(c) { c }).length()
}'''
FEED = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2612.01234v2</id>
<title>Agents that\n write a programming language</title><summary>Tool use and verification.</summary></entry></feed>"""


def pages(url: str) -> str:
    if url.endswith("DIRECTORY.md"):
        return "* [Vowels](strings/vowels.py)"
    if url.endswith("strings/vowels.py"):
        return PAGE
    if url == nexus_sources.PAPERS:
        return FEED
    if "pypi.org" in url:
        return json.dumps({"info": {"version": "1.2"}})
    raise nexus_sources.NotRead("that page did not answer")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("kosika/std", "native/std"):
        (tmp_path / name).mkdir(parents=True)
    return tmp_path


def a_round(folder: Path, program: str, **more: object) -> dict:
    return nexus_round.work(folder, **{"given": True, "think": lambda ask: (program, ""), "fetch": pages,  # type: ignore[arg-type]
                                       "native": str(native_binary() or ""), "told": lambda _: None, "own": list, **more})


def test_nothing_is_read_or_written_without_a_permission(folder):
    def never(url):
        raise AssertionError("it read a page")

    with pytest.raises(nexus_round.Refused):
        a_round(folder, GOOD, given=False, fetch=never)
    assert not (folder / "nexus").exists()


def test_only_the_file_on_studio_gives_the_permission(tmp_path):
    def git(*command):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *command], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "nexus").mkdir()
    slip = tmp_path / nexus_round.PERMISSION
    slip.write_text(json.dumps({"given": True, "may": list(nexus_round.NEEDS)}))
    assert not nexus_round.permitted(tmp_path)  # its own copy counts for nothing
    git("add", "-f", ".")
    git("commit", "-qm", "yes")
    git("update-ref", "refs/remotes/origin/studio", "HEAD")
    assert nexus_round.permitted(tmp_path)
    for other in ({"given": "yes", "may": list(nexus_round.NEEDS)}, {"given": True, "may": [*nexus_round.NEEDS, "merge"]}, {"given": True}, []):
        slip.write_text(json.dumps(other))
        git("commit", "-qam", "other")
        git("update-ref", "refs/remotes/origin/studio", "HEAD")
        assert not nexus_round.permitted(tmp_path)


def test_only_listed_addresses_are_read(monkeypatch):
    for bad in ("http://pypi.org/pypi/x", "https://pypi.org.evil.example/pypi/x", "https://me@pypi.org/pypi/x", "https://pypi.org/simple/",
                "https://raw.githubusercontent.com/someone/else/master/x.py", "https://raw.githubusercontent.com/TheAlgorithms/Python/master/../../x"):
        assert not nexus_sources.allowed(bad)
        with pytest.raises(nexus_sources.NotRead):
            nexus_sources.get(bad)
    asked = urllib.request.Request("https://pypi.org/pypi/mcp/json")
    with pytest.raises(nexus_sources.NotRead):
        nexus_sources._Stay().redirect_request(asked, None, 302, "", {}, "https://evil.example/")


def test_a_page_is_parsed_and_never_run(capfd):
    finds = nexus_sources.finds_in(PAGE, "https://github.com/a", "MIT")
    assert [f["name"] for f in finds] == ["count_vowels", "shout"]
    assert finds[0]["takes"] == [{"name": "sentence", "type": "Text"}]
    assert "never run" not in capfd.readouterr().out


def test_a_right_function_is_kept_with_its_exam(folder):
    if native_binary() is None:
        pytest.skip("the Go engine is not here")
    row = a_round(folder, GOOD)
    assert [b["name"] for b in row["built"]] == ["count_vowels"]
    assert (row["built"][0]["examples"], row["built"][0]["hidden"]) == (3, 1)
    assert row["has"] == ["shout as Text.upper()"]
    kept = (folder / nexus_round.FOUND).read_text(encoding="utf-8")
    assert kept == (folder / nexus_round.COPY).read_text(encoding="utf-8")
    assert "export [count_vowels]" in kept and "a comment that is not kept" not in kept
    assert row["ideas"][0]["link"] == "https://arxiv.org/abs/2612.01234"
    again = a_round(folder, GOOD)
    assert not again["built"] and not again["read"] and not again["ideas"]
    assert nexus_round.summary(row)["title"].startswith("Nexus built 1 function on ")


@pytest.mark.parametrize("program, why", [
    # right on the two examples it was shown, wrong on the hidden one
    ('fn count_vowels(sentence: Text) -> Number {\n  return if sentence == "hello" { 2 } else { 0 }\n}', "had not seen"),
    (GOOD.replace("sentence: Text", "s: Text").replace("sentence.", "s."), "first line"),
    ('import "std/text.kos"\n' + GOOD, "not one plain function"),
    ("tool fetch(url: Text) -> Text { python: x.y }\n" + GOOD, ""),
    ("this is not a program", ""),
])
def test_a_wrong_or_unplain_program_is_thrown_away(folder, program, why):
    if native_binary() is None:
        pytest.skip("the Go engine is not here")
    row = a_round(folder, program)
    assert not row["built"] and why in row["left"][0]["why"]
    assert not (folder / nexus_round.FOUND).exists()


def test_every_order_for_a_part_of_kosika_is_a_fair_exam():
    finds = nexus_own.finds()
    known = nexus_round.taken_names()
    assert len({f["name"] for f in finds}) == len(finds) == len(nexus_own.ORDERS)
    for find in finds:
        assert find["name"] not in known - _found_names(), find["name"]
        assert all(t["type"] for t in find["takes"]) and find["gives"], find["name"]
        assert len({tuple(c["args"]) for c in find["cases"]}) == len(find["cases"]) >= 9, find["name"]
        shown, hidden = nexus_round.split(find["cases"])
        assert len({c["gives"] for c in hidden}) >= 2 and len({c["gives"] for c in shown}) >= 2, find["name"]
        assert not nexus_round.already(find), find["name"]


def _found_names() -> set[str]:
    """What Nexus built already: an order that is done stays on the list."""

    path = ROOT / nexus_round.FOUND
    return set(re.findall(r"(?m)^fn (\w+)", path.read_text(encoding="utf-8"))) if path.is_file() else set()


def test_a_part_of_kosika_is_built_like_any_other_find(folder):
    if native_binary() is None:
        pytest.skip("the Go engine is not here")
    part = next(f for f in nexus_own.finds() if f["name"] == "singular_word")
    right = """fn singular_word(word: Text) -> Text {
  if word.ends_with("ies") and word.length() > 5 { return word.slice(0, word.length() - 3) + "y" }
  if word.ends_with("s") and not word.ends_with("ss") and word.length() > 3 { return word.slice(0, word.length() - 1) }
  return word
}"""
    row = a_round(folder, right, own=lambda: [dict(part)], most=1)
    assert [b["name"] for b in row["built"]] == ["singular_word"], row["left"]
    assert "stand without Python" in row["built"][0]["why"]
    # It is not put on the shelf again, and an answer that changed since is asked anew.
    assert not [f for f in json.loads((folder / nexus_round.SHELF).read_text(encoding="utf-8")) if f.get("own")]
    assert not a_round(folder, right, own=lambda: [dict(part)])["built"]


def test_a_waiting_part_gets_todays_answers(folder):
    part = next(f for f in nexus_own.finds() if f["name"] == "singular_word")
    old = {**part, "cases": part["cases"][:3]}
    a_round(folder, "", own=lambda: [old], most=0)
    a_round(folder, "", own=lambda: [part], most=0)
    waiting = [f for f in json.loads((folder / nexus_round.SHELF).read_text(encoding="utf-8")) if f.get("own")]
    assert [len(f["cases"]) for f in waiting] == [12]
    a_round(folder, "", own=list, most=0)  # the Python part is gone, and so is the order
    assert not [f for f in json.loads((folder / nexus_round.SHELF).read_text(encoding="utf-8")) if f.get("own")]


def test_a_model_that_is_gone_costs_no_idea(folder):
    def gone(ask):
        raise RuntimeError("the model stopped answering")

    row = a_round(folder, "", think=gone)
    assert row["trouble"] == "the model stopped answering" and not row["left"]
    assert [f["name"] for f in json.loads((folder / nexus_round.SHELF).read_text())] == ["count_vowels"]


def test_a_strangers_words_ring_nobody():
    assert nexus_round.plain("see @someone <b>now</b> https://x.y/z #12", 90) == "see someone b now /b 12"


def test_publish_stops_when_the_log_is_closed_or_other_files_changed(monkeypatch):
    ran = []
    monkeypatch.setattr(nexus_round, "_do", lambda *c, **k: ran.append(c) or "")
    monkeypatch.setattr(nexus_round, "permitted", lambda root=None: True)
    monkeypatch.setattr(nexus_round, "log_issue", lambda repo: {"state": "closed", "number": 1})
    with pytest.raises(nexus_round.Refused, match="closed"):
        nexus_round.publish("a/b", "a")
    monkeypatch.setattr(nexus_round, "log_issue", lambda repo: None)
    monkeypatch.setattr(nexus_round, "changed", lambda root: [nexus_round.FOUND, "kosika/cli.py"])
    with pytest.raises(nexus_round.Refused, match="kosika/cli.py"):
        nexus_round.publish("a/b", "a")
    monkeypatch.setattr(nexus_round, "permitted", lambda root=None: False)
    with pytest.raises(nexus_round.Refused):
        nexus_round.publish("a/b", "a")
    assert not ran


def test_nexus_tells_what_it_built(monkeypatch, tmp_path):
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path))  # the copy and the job board both live there
    row = {"at": "2026-12-25T03:20:00+00:00", "built": [{"name": "count_vowels", "examples": 3}], "left": [{}], "trouble": ""}

    def never():
        raise AssertionError("it asked GitHub")

    def offline():
        raise OSError

    assert nexus_news.answer("what have you built in my kitchen", never) is None
    assert "Nothing by myself yet" in (nexus_news.answer("What have you built?", offline) or "")
    said = nexus_news.answer("What have you done today?", lambda: json.dumps(row) + "\nnot a row\n") or ""
    assert "1 function in 1 round" in said and "count_vowels" in said and "Threw 1 away" in said
    assert "count_vowels" in (nexus_news.answer("what have you built", offline) or "")


@pytest.fixture
def shared(tmp_path, monkeypatch):
    """A checkout with a studio to push to, one new function ahead of it."""

    def git(*command, cwd=tmp_path / "work"):
        return subprocess.run(["git", *command], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "hub")], check=True)
    subprocess.run(["git", "init", "-q", "-b", "studio", str(tmp_path / "work")], check=True)
    root = tmp_path / "work"
    git("config", "user.name", "t")
    git("config", "user.email", "t@t")
    git("remote", "add", "origin", str(tmp_path / "hub"))
    for name, text in ((nexus_round.PERMISSION, json.dumps({"given": True, "may": list(nexus_round.NEEDS)})),
                       (nexus_round.MINE[-1], json.dumps({"other.kos": ["1"]})), ("kosika/cli.py", "x")):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git("add", "-A")
    git("commit", "-qm", "start")
    git("push", "-q", "origin", "studio")
    (root / nexus_round.FOUND).parent.mkdir(parents=True)
    (root / nexus_round.FOUND).write_text("new")
    (root / nexus_round.MINE[-1]).write_text(json.dumps({"other.kos": ["1"], nexus_round.FOUND: ["2"]}))
    git("add", "-A")
    git("commit", "-qm", "built")
    monkeypatch.setattr(nexus_round, "stopped", lambda repo: False)
    monkeypatch.setattr(nexus_round, "checked", lambda repo, sha, wait: "")
    return root, git


def test_its_own_work_is_merged_when_the_checks_pass(shared):
    root, git = shared
    assert nexus_round.merge("a/b", root) == ""
    assert git("rev-parse", "studio", cwd=root.parent / "hub") == git("rev-parse", "HEAD")


@pytest.mark.parametrize("case", ["checks", "other file", "other hash", "closed", "moved", "taken back"])
def test_nothing_else_is_merged(shared, monkeypatch, case):
    root, git = shared
    if case == "checks":
        monkeypatch.setattr(nexus_round, "checked", lambda repo, sha, wait: "Kosika checks did not pass")
    if case == "closed":
        monkeypatch.setattr(nexus_round, "stopped", lambda repo: True)
    if case in ("other file", "other hash"):
        name, text = {"other file": ("kosika/cli.py", "y"), "other hash": (nexus_round.MINE[-1], json.dumps({"other.kos": ["9"]}))}[case]
        (root / name).write_text(text)
        git("commit", "-qam", "more")
    if case in ("moved", "taken back"):
        mine = git("rev-parse", "HEAD")
        git("checkout", "-q", "origin/studio")
        (root / nexus_round.PERMISSION).write_text(json.dumps({"given": case == "moved", "may": list(nexus_round.NEEDS), "x": 1}))
        git("commit", "-qam", "studio moves on")
        git("push", "-q", "origin", "HEAD:studio")
        git("update-ref", "refs/remotes/origin/studio", "HEAD~1")
        git("checkout", "-q", mine)
    before = git("rev-parse", "studio", cwd=root.parent / "hub")
    if case == "taken back":
        with pytest.raises(nexus_round.Refused):
            nexus_round.merge("a/b", root)
    else:
        assert nexus_round.merge("a/b", root)
    assert git("rev-parse", "studio", cwd=root.parent / "hub") == before


def test_every_check_must_pass_on_the_same_commit(monkeypatch):
    def runs(second, sha="s"):
        def do(*command, given=None, **_):
            if command[2].endswith("/dispatches"):
                assert json.loads(given) == {"ref": nexus_round.BRANCH}
                return ""
            good = "manifest" in command[2]
            return json.dumps({"workflow_runs": [{"name": "Windows installer", "head_sha": sha, "status": "completed", "conclusion": "success" if good else second}]})
        return do

    waits = []
    for second, sha, said in (("success", "s", ""), ("failure", "s", "Windows installer did not pass"), ("cancelled", "s", "Windows installer did not pass"),
                              ("success", "older", "the checks did not finish in time")):
        monkeypatch.setattr(nexus_round, "_do", runs(second, sha))
        assert nexus_round.checked("a/b", "s", waits.append) == said


def test_the_permission_in_this_repository_is_exact():
    said = json.loads((ROOT / nexus_round.PERMISSION).read_text(encoding="utf-8"))
    assert said["given"] is True and set(said["may"]) == set(nexus_round.NEEDS) and said["job"] == nexus_news.JOB


def test_a_week_and_a_month_are_told_once_when_they_are_over():
    def names(last, now):
        utc = dt.timezone.utc
        return [f"{kind} {nexus_round.span_name(kind, a, b)}" for kind, a, b in
                nexus_round.due(last and dt.datetime(*last, 3, tzinfo=utc), dt.datetime(*now, 3, tzinfo=utc))]

    assert names(None, (2026, 12, 28)) == []
    assert names((2026, 12, 26), (2026, 12, 27)) == []
    assert names((2026, 12, 27), (2026, 12, 28)) == ["week 21 to 27 December"]
    assert names((2026, 12, 28), (2026, 12, 29)) == []
    assert names((2026, 12, 31), (2027, 1, 1)) == ["month December 2026"]
    assert names((2027, 1, 3), (2027, 1, 4)) == ["week 28 December to 3 January"]
    assert names((2026, 12, 1), (2027, 1, 20)) == ["week 11 to 17 January", "month December 2026"]


def test_a_week_counts_as_changed_only_what_is_in_kosika():
    def row(day, **more):
        return {"at": f"2026-12-{day}T03:20:00+00:00", "read": ["a"], "built": [], "left": [], "ideas": [], "news": [], "trouble": "", **more}

    def made(name):
        return {"name": name, "about": "Does it.", "why": "w", "link": "u", "examples": 3, "hidden": 1, "code": "", "exam": ""}

    utc = dt.timezone.utc
    rows = [row(20, built=[made("older")]), row(22, built=[made("inside"), made("waits")]), row(23, left=[{"name": "x", "why": "no answer in 480 seconds", "link": "u"}]),
            row(24, trouble="no model answered @someone")]
    told = nexus_round.review(rows, "week", dt.datetime(2026, 12, 21, tzinfo=utc), dt.datetime(2026, 12, 28, tzinfo=utc), "fn inside(n: Number) -> Number {", ["Finer hair"])
    text = told["text"]
    assert told["title"] == "Nexus's week, 21 to 27 December" and "older" not in text and "@" not in text
    assert "- inside: Does it." in text and "not in Kosika yet: waits." in text and "Finer hair" in text and "1 ran out of time: x" in text
    assert "24 December: no model answered" in text and text.endswith("3 rounds, 3 pages read, 3 functions tried.")


def test_the_pull_requests_of_a_week_are_named(shared):
    root, git = shared
    git("checkout", "-q", "-b", "side", "studio~1")
    (root / "new.txt").write_text("n")
    git("add", "-A")
    git("commit", "-qm", "side work")
    git("checkout", "-q", "-B", "studio", "origin/studio")
    git("merge", "-q", "--no-ff", "side", "-m", "Merge pull request #7 from a/b", "-m", "Finer hair for @all")
    git("push", "-q", "origin", "studio")
    now = dt.datetime.now(dt.timezone.utc)
    assert nexus_round.merged_by_others(now - dt.timedelta(days=1), now + dt.timedelta(days=1), root) == ["Finer hair for all"]
    assert nexus_round.merged_by_others(now - dt.timedelta(days=9), now - dt.timedelta(days=2), root) == []


def test_nexus_answers_about_a_week_or_a_month():
    today = dt.date(2027, 1, 6)  # a Wednesday

    def at(*day):
        return dt.datetime(*day, 12)

    assert nexus_news._within(at(2027, 1, 4), "this", "week", today) and not nexus_news._within(at(2027, 1, 3), "this", "week", today)
    assert nexus_news._within(at(2027, 1, 3), "last", "week", today) and nexus_news._within(at(2026, 12, 2), "last", "month", today)
    assert nexus_news.ASKED.fullmatch("what have you built this week") and not nexus_news.ASKED.fullmatch("what have you built next week")


STAND_IN = """record Source { name: Text url: Text topic: Text kind: Text letters: Number }
record Want { sources: Source[] days: Number }
record Item { source: Text topic: Text kind: Text title: Text text: Text link: Text date: Text }
record Got { items: Item[] unread: Text[] }

workflow main(want: Want) -> Got {
  got = {items: [{source: want.sources[0].name, topic: "software", kind: "official", title: "Agents with a type system @all", text: "Verification of tool use.", link: "https://go.dev/a", date: ""},
                 {source: "x", topic: "", kind: "", title: "Agents with a type system", text: "Verification of tool use.", link: "http://plain.example", date: ""}],
         unread: ["Rust: no answer"]}
}
"""


def test_news_is_told_with_its_source_and_only_once(folder, tmp_path):
    program = tmp_path / "sanjaya.kos"
    program.write_text(STAND_IN, encoding="utf-8")
    row = a_round(folder, "", sanjaya=str(program))
    assert [(i["title"], i["link"]) for i in row["ideas"] if "go.dev" in i["link"]] == [("Go: Agents with a type system all", "https://go.dev/a")]
    assert "I could not read the news of Rust: no answer." in row["news"]
    assert not [i for i in a_round(folder, "", sanjaya=str(program))["ideas"] if "go.dev" in i["link"]]


def test_a_reader_that_fails_does_not_stop_the_round(folder, tmp_path):
    row = a_round(folder, "", sanjaya=str(tmp_path / "missing.kos"))
    assert "I could not read the news: Sanjaya could not read the feeds." in row["news"] and not row["trouble"]


def shelf_of(count):
    find = nexus_sources.finds_in(PAGE, "https://github.com/a/b/blob/m/x.py", "MIT")[0]
    return [{**find, "name": f"count_vowels_{n}"} for n in range(count)]


@pytest.fixture
def two(shared, monkeypatch):
    """The checkout with ten finds on nexus/work, and Nexus's rules in it."""

    root, git = shared
    git("checkout", "-q", "--detach")
    (root / nexus_round.SHELF).write_text(json.dumps(shelf_of(12)))
    git("add", "-A")
    git("commit", "-qm", "shelf")
    git("push", "-q", "origin", "HEAD:refs/heads/nexus/work")
    git("fetch", "-q", "origin", "+refs/heads/nexus/*:refs/remotes/origin/nexus/*")
    return root, git


def test_the_laptop_never_takes_what_github_takes_next(two):
    root, _ = two
    shelf = json.loads((root / nexus_round.SHELF).read_text())
    ours = [f["name"] for f in nexus_laptop.picks(root)]
    githubs = [shelf[int(p["at"])]["name"] for p in nexus_round.rule("choose", {"finds": nexus_round.offered(shelf), "most": 6})["picks"]]
    assert len(ours) == nexus_laptop.MOST and not set(ours) & set(githubs)


def test_the_laptop_saves_each_try_on_its_own_branch_and_tries_nothing_twice(two):
    root, git = two
    before = git("rev-parse", "HEAD"), git("status", "--porcelain"), git("rev-parse", "studio", cwd=root.parent / "hub")
    first = nexus_laptop.turn(root, given=True, think=lambda ask: ("", r"it broke in C:\Users\Someone\x.kos @all"), ready=lambda: "", native="x", told=lambda _: None)
    assert len(first) == 4 and all(r["program"] == "" and "Someone" not in r["why"] and "@" not in r["why"] for r in first)
    second = nexus_laptop.picks(root)
    assert not {f["name"] for f in second} & {r["name"] for r in first}
    assert git("ls-tree", "-r", "--name-only", "nexus/laptop", cwd=root.parent / "hub") == nexus_round.LAPTOP_FILE
    assert git("log", "-1", "--format=%an %ae", "nexus/laptop", cwd=root.parent / "hub") == "Nexus 41898282+github-actions[bot]@users.noreply.github.com"
    assert (git("rev-parse", "HEAD"), git("status", "--porcelain"), git("rev-parse", "studio", cwd=root.parent / "hub")) == before


def test_a_turn_stops_when_the_laptop_has_no_room_or_no_permission(two, monkeypatch, tmp_path):
    root, _ = two
    assert nexus_laptop.turn(root, given=True, think=lambda ask: ("", "no"), ready=lambda: "busy", native="x", told=lambda _: None) == []
    with pytest.raises(nexus_round.Refused):
        nexus_laptop.turn(root, given=False, think=lambda ask: ("", "no"), ready=lambda: "", native="x")
    busy = tmp_path / "busy"
    monkeypatch.setattr(nexus_laptop, "MINI", tmp_path / "mini")
    monkeypatch.setenv("KOSIKA_BUSY", str(busy))
    monkeypatch.setattr(nexus_mind, "_free", lambda: 9 * 1024**3)
    assert nexus_laptop.room() == ""
    busy.write_text("")
    assert "another job" in nexus_laptop.room()
    busy.unlink()
    monkeypatch.setattr(nexus_mind, "_free", lambda: 2 * 1024**3)
    monkeypatch.setattr(nexus_mind, "_ollama", lambda path: {"models": []})
    assert "2.0 GB" in nexus_laptop.room()
    # The model's own memory does not count against the next function.
    monkeypatch.setattr(nexus_mind, "_ollama", lambda path: {"models": [{"name": nexus_laptop.MODEL}]})
    assert nexus_laptop.room() == ""
    monkeypatch.setattr(nexus_mind, "_free", lambda: 512 * 1024**2)
    assert "0.5 GB" in nexus_laptop.room()


@pytest.mark.parametrize("cheats", [False, True])
def test_github_puts_a_program_from_the_laptop_through_the_whole_exam(folder, monkeypatch, cheats):
    find = nexus_sources.finds_in(PAGE, "https://github.com/a/b/blob/m/x.py", "MIT")[0]
    program = "fn count_vowels(sentence: Text) -> Number {\n  return 3\n}\n" if cheats else GOOD
    (folder / "nexus").mkdir(exist_ok=True)
    (folder / nexus_round.SHELF).write_text(json.dumps([find]))
    monkeypatch.setattr(nexus_round, "laptop_rows", lambda root: [{"name": "count_vowels", "program": program, "why": ""}, {"name": "unknown", "program": "x", "why": ""}])
    row = a_round(folder, "", most=0)
    assert [b["name"] for b in row["built"]] == ([] if cheats else ["count_vowels"])
    assert any("Written on the laptop, and tested again here: count_vowels." in n for n in row["news"])


def test_a_turn_needs_its_own_model(monkeypatch):
    class Up:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(nexus_laptop.urllib.request, "urlopen", lambda *_, **__: Up())
    for have, ready in ((["qwen2.5-coder:3b"], False), ([nexus_laptop.MODEL], True)):
        monkeypatch.setattr(kosi_voice, "_installed", lambda have=have: have)
        with nexus_laptop.ollama() as missing:
            assert (missing == "") is ready


def test_a_laptop_with_no_ollama_says_so(monkeypatch):
    def down(*_, **__):
        raise OSError

    monkeypatch.setattr(nexus_laptop.urllib.request, "urlopen", down)
    monkeypatch.setattr(nexus_laptop.shutil, "which", lambda _: None)
    with nexus_laptop.ollama() as missing:
        assert missing == "Ollama is not here"
