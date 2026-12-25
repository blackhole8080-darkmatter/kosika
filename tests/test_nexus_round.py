"""Nexus's rounds: what it may do, what it reads, what it keeps."""

from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path

import pytest

from kosika import nexus_news, nexus_round, nexus_sources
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
                                       "native": str(native_binary() or ""), "told": lambda _: None, **more})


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
