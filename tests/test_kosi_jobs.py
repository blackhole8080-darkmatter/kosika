"""Kosi's job board (kosika/kosi_jobs.py): one yes per standing job, only
for its exact terms, never for a step outside the list, and one summary."""

from __future__ import annotations

import datetime as dt
import json
import subprocess

import pytest

from kosika import kosi_door, kosi_gate, kosi_jobs, kosi_parts, kosi_watch

NEWS = {"who": "Viveka", "does": "Reads public news and sorts it.", "may": ["read_web", "send_summary"]}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    return tmp_path


def gate():
    return kosi_gate.Gate(kosi_jobs.gate_actions())


def say(g, action, yes=True):
    card = g.propose(action["action"], action["params"])
    return card, g.answer(card["id"], yes, card["action"], card["params"])


def allow(job="daily-news", yes=True):
    item = next(i for i in kosi_jobs.panel()["items"] if i.get("action", {}).get("params", {}).get("job") == job)
    return say(gate(), item["action"], yes)


def test_one_yes_covers_the_job_until_you_stop_it():
    assert kosi_jobs.offer("daily-news", **NEWS) == {"ok": True, "state": "waiting"}
    assert not kosi_jobs.allowed("daily-news", "read_web")["ok"]
    card, _ = allow()
    assert "public web pages" in card["ask"] and kosi_jobs.NEVER in card["ask"]
    for _ in range(3):
        assert kosi_jobs.allowed("daily-news", "read_web")["ok"]
    kosi_jobs.offer("daily-news", **NEWS)  # the same terms again, every day
    assert kosi_jobs.allowed("daily-news", "read_web")["ok"]
    assert not kosi_jobs.allowed("daily-news", "open_pr")["ok"]
    say(gate(), kosi_jobs.panel()["items"][0]["action"])
    assert kosi_jobs.allowed("daily-news", "read_web") == {"ok": False, "why": "you stopped it"}
    kosi_jobs.offer("daily-news", **NEWS)  # offering again does not undo your stop
    assert not kosi_jobs.allowed("daily-news", "read_web")["ok"]
    kosi_jobs.offer("daily-news", **{**NEWS, "does": "Something else."})
    assert not kosi_jobs.allowed("daily-news", "read_web")["ok"]


def test_a_no_allows_nothing():
    kosi_jobs.offer("daily-news", **NEWS)
    allow(yes=False)
    assert not kosi_jobs.allowed("daily-news", "read_web")["ok"]


def test_changed_terms_need_a_new_yes():
    kosi_jobs.offer("daily-news", **NEWS)
    allow()
    kosi_jobs.offer("daily-news", **{**NEWS, "may": ["read_web", "send_summary", "push_branch"]})
    for step in ("read_web", "push_branch"):
        assert not kosi_jobs.allowed("daily-news", step)["ok"]
    assert "terms changed" in kosi_jobs.standing("daily-news")["why"]


def test_terms_that_change_under_the_card_are_not_allowed():
    kosi_jobs.offer("daily-news", **NEWS)
    g = gate()
    action = kosi_jobs.panel()["items"][0]["action"]
    card = g.propose(action["action"], action["params"])
    kosi_jobs.offer("daily-news", **{**NEWS, "may": ["read_web", "open_pr"]})
    assert g.answer(card["id"], True, card["action"], card["params"])["state"] == "failed"
    assert not kosi_jobs.allowed("daily-news", "open_pr")["ok"]


@pytest.mark.parametrize("step", ["merge", "delete", "pay", "post", "sign_in", "keys", "anything"])
def test_no_job_can_be_given_a_step_outside_the_list(step):
    got = kosi_jobs.offer("daily-news", **{**NEWS, "may": ["read_web", step]})
    assert not got["ok"] and step in got["why"]
    assert kosi_jobs.jobs() == [] and not kosi_jobs.allowed("daily-news", step)["ok"]


def test_bad_offers_are_refused():
    assert not kosi_jobs.offer("../x", **NEWS)["ok"]
    assert not kosi_jobs.offer("daily-news", **{**NEWS, "may": []})["ok"]
    assert not kosi_jobs.offer("daily-news", **{**NEWS, "may": "read_web"})["ok"]
    assert not kosi_jobs.offer("daily-news", **{**NEWS, "does": ""})["ok"]


def merged(monkeypatch, value):
    text = value if isinstance(value, str) else json.dumps(value)
    asked = []

    def run(args, **_):
        asked.append(args)
        return subprocess.CompletedProcess(args, 0 if value else 1, stdout=text, stderr="")

    monkeypatch.setattr(kosi_jobs.subprocess, "run", run)
    return asked


NEXUS = {"who": "Nexus", "does": "Improves Kosika.", "may": ["read_web", "write_code", "run_tests", "push_branch", "send_summary"]}


def test_a_job_on_github_goes_by_the_yes_you_merged(monkeypatch):
    kosi_jobs.offer("nexus-improves", **NEXUS)
    asked = merged(monkeypatch, {"job": "nexus-improves", "given": True, "may": NEXUS["may"], "stop": "https://github.com/x/y/issues/1"})
    assert kosi_jobs.allowed("nexus-improves", "push_branch")["ok"]
    assert asked[0] == ["git", "show", "origin/studio:nexus/permission.json"]  # never the working folder
    assert not kosi_jobs.allowed("nexus-improves", "open_pr")["ok"]
    row = kosi_jobs.panel()["items"][0]
    assert "action" not in row and "issues/1" in row["detail"]
    with pytest.raises(kosi_gate.GateError):
        gate().propose("job.stop", {"job": "nexus-improves"})


@pytest.mark.parametrize("value", [
    None, "not json", "[]", {"job": "nexus-improves", "given": False, "may": NEXUS["may"]},
    {"job": "other", "given": True, "may": NEXUS["may"]}, {"job": "nexus-improves", "given": "true", "may": NEXUS["may"]},
    {"job": "nexus-improves", "given": True, "may": [*NEXUS["may"], "merge"]}, {"job": "nexus-improves", "given": True, "may": ["read_web"]},
    {"job": "nexus-improves", "given": True, "may": [["read_web"]]}])
def test_a_merged_file_that_is_not_a_clear_yes_is_a_no(monkeypatch, value):
    kosi_jobs.offer("nexus-improves", **NEXUS)
    merged(monkeypatch, value or "")
    assert not kosi_jobs.allowed("nexus-improves", "read_web")["ok"]


def test_a_report_counts_once_and_the_summary_keeps_checked_apart():
    kosi_jobs.offer("daily-news", **NEWS)
    allow()
    first = {"key": "a", "did": "Read 30 stories.", "state": "found", "needs": ["A form closes on Friday"]}
    assert kosi_jobs.report("daily-news", **first) == {"ok": True, "again": False}
    assert kosi_jobs.report("daily-news", **first) == {"ok": True, "again": True}
    kosi_jobs.report("daily-news", key="b", did="Mended the sorter.", proof="5 of 5 tests")
    kosi_jobs.report("daily-news", key="c", did="Tidied up.")
    got = kosi_jobs.summary()
    assert got["count"] == 3 and got["needs"] == 1
    assert got["text"].index("Needs you") < got["text"].index("Done and checked") < got["text"].index("Done, not checked") < got["text"].index("Found")
    assert kosi_jobs.summary("2020-01-01")["text"] == "No agent reported anything on 2020-01-01."


def test_work_without_your_yes_is_told_as_that():
    kosi_jobs.offer("daily-news", **NEWS)
    kosi_jobs.report("daily-news", key="a", did="Read 30 stories.", state="found")
    assert "without your yes" in kosi_jobs.summary()["text"]


def test_bad_reports_are_refused_and_never_raise():
    assert not kosi_jobs.report("nobody", key="a", did="x")["ok"]
    kosi_jobs.offer("daily-news", **NEWS)
    for bad in ({"state": "great"}, {"link": "http://x.y"}, {"link": "javascript:alert(1)"}, {"did": "x" * 900}, {"did": ""},
                {"did": "used gsk_abcdefgh12345678"}, {"needs": ["x"] * 9}, {"needs": 5}):
        assert not kosi_jobs.report("daily-news", **{"key": "k", "did": "x", **bad})["ok"], bad
    assert kosi_jobs.summary()["count"] == 0


def test_a_report_cut_short_does_not_hide_the_others(home):
    kosi_jobs.offer("daily-news", **NEWS)
    kosi_jobs.report("daily-news", key="a", did="Read.", state="found")
    with (kosi_jobs.folder() / "reports.jsonl").open("a", encoding="utf-8") as out:
        out.write('{"job": "dai\n')
    kosi_jobs.report("daily-news", key="b", did="Read again.", state="found")
    assert kosi_jobs.summary()["count"] == 2


def test_kosi_answers_what_the_agents_did():
    kosi_jobs.offer("nexus-try", who="Nexus", does="Improves Kosika.", may=["run_tests"])
    kosi_jobs.report("nexus-try", key="a", did="Mended the word counter.", proof="12 of 12 tests")
    got = kosi_door.ask("What has Nexus done today?")
    assert got["tool"] == "Chat" and "Mended the word counter. (12 of 12 tests)" in got["chat"]["text"] and got["studio"]["view"] == "jobs"
    assert "Nexus did not report anything yesterday." == kosi_door.ask("what did Nexus do yesterday")["chat"]["text"]


def test_a_waiting_job_is_in_the_briefing_and_the_part():
    kosi_jobs.offer("daily-news", **NEWS)
    quiet = {"waiting": lambda: [], "morning_approved": lambda _: True, "failed_today": lambda _: [], "scores": lambda: (True, [])}
    got = kosi_watch.briefing(dt.datetime.now(), **quiet)
    assert got["need"] == 1 and got["items"][0]["action"]["action"] == "job.allow"
    assert {"job.allow", "job.stop"} <= {a.name for a in kosi_gate.studio_actions(None)}
    part = kosi_parts.part(None, "jobs")
    assert part["name"] == "Jobs" and part["count"] == 1 and "1 thing needs you." in part["told"]


def test_work_told_later_counts_on_the_day_it_was_done():
    kosi_jobs.offer("daily-news", **NEWS)
    then = dt.datetime.now().astimezone() - dt.timedelta(days=1)
    for key, when in (("a", then.isoformat()), ("b", then.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))):
        assert kosi_jobs.report("daily-news", key=key, did="Read.", state="found", when=when)["ok"]
    assert kosi_jobs.summary()["count"] == 0
    assert kosi_jobs.summary(then.date().isoformat())["count"] == 2
    for bad in ("soon", (dt.datetime.now().astimezone() + dt.timedelta(days=1)).isoformat(), 5):
        assert not kosi_jobs.report("daily-news", key="c", did="Read.", state="found", when=bad)["ok"]


def test_a_job_on_github_says_where_its_yes_is_given(monkeypatch):
    kosi_jobs.offer("nexus-improves", **NEXUS)
    merged(monkeypatch, "")
    assert "Its yes is a file you merge on GitHub." in kosi_jobs.summary()["text"]


def test_only_a_merged_file_can_give_merging():
    assert not kosi_jobs.offer("some-job", who="Nexus", does="x", may=["merge_own"])["ok"]
    assert kosi_jobs.offer("nexus-improves", who="Nexus", does="x", may=["merge_own"])["ok"]
