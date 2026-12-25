"""The jobs Studio runs for Kosi each day (kosika/kosi_daily.py): only after
your yes, only on the sites your yes named, once a day."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from kosika import kosi_daily, kosi_gate, kosi_jobs

DAY = dt.date(2026, 12, 25)
#: Stands in for Viveka: gives back the ask's own words, reads nothing.
STUB = '''record Source { url: Text }
record Ask { short: Text state: Text sources: Source[] }
record News { text: Text short: Text state: Text found: Number }
workflow main(ask: Ask) -> News { news = {text: "all of " + ask.short, short: ask.short, state: ask.state, found: 1} }
'''


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KOSIKA_KOSI_HOME", str(tmp_path / "kosi"))
    monkeypatch.setenv("KOSIKA_AGENTS_HOME", str(tmp_path / "agents-repo"))
    kosi_daily._misses.clear()
    return tmp_path


def place(home, **ask):
    folder = home / "agents-repo" / "agents" / "news"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "main.kos").write_text(STUB, encoding="utf-8")
    said = {"short": "1 story to read first.", "state": "found", "sources": [{"url": "https://a.example/feed"}], **ask}
    (folder / "ask.example.json").write_text(json.dumps({"ask": said}), encoding="utf-8")


def yes():
    g = kosi_gate.Gate(kosi_jobs.gate_actions())
    action = kosi_jobs.panel()["items"][0]["action"]
    card = g.propose(action["action"], action["params"])
    g.answer(card["id"], True, card["action"], card["params"])
    return card["ask"]


def ran(monkeypatch, news=None, error=None):
    calls = []

    def run(ask, where):
        calls.append(where)
        if error:
            raise error
        return news or {"short": "1 story.", "state": "found", "text": "1 story, in full"}

    monkeypatch.setattr(kosi_daily, "_run", run)
    return calls


def test_nothing_is_offered_without_the_agent():
    assert kosi_daily.round_of_news(DAY) == "absent" and kosi_jobs.jobs() == []


def test_nothing_runs_before_your_yes_and_then_once_a_day(home, monkeypatch):
    place(home)
    calls = ran(monkeypatch)
    assert kosi_daily.round_of_news(DAY) == "not allowed" and calls == []
    assert "It reads only: a.example." in yes()
    assert [kosi_daily.round_of_news(DAY) for _ in range(3)] == ["told", "already", "already"]
    assert calls == [["a.example"]]
    assert kosi_daily.round_of_news(DAY + dt.timedelta(1)) == "told"
    assert "1 story, in full" in (kosi_jobs.folder() / "daily-news" / "latest.txt").read_text(encoding="utf-8")


def test_another_site_needs_a_new_yes(home, monkeypatch):
    place(home)
    calls = ran(monkeypatch)
    kosi_daily.round_of_news(DAY)
    yes()
    mine = {"ask": {"sources": [{"url": "https://a.example/feed"}, {"url": "https://b.example/feed"}]}}
    (kosi_jobs.folder() / "daily-news.json").write_text(json.dumps(mine), encoding="utf-8")
    assert kosi_daily.round_of_news(DAY) == "not allowed" and calls == []
    yes()
    assert kosi_daily.round_of_news(DAY) == "told" and calls == [["a.example", "b.example"]]


def test_a_stopped_job_stays_stopped(home, monkeypatch):
    place(home)
    calls = ran(monkeypatch)
    kosi_daily.round_of_news(DAY)
    yes()
    yes()  # the same button is Stop now
    assert kosi_daily.round_of_news(DAY) == "not allowed" and calls == []


def test_being_stuck_is_told_once_after_three_tries(home, monkeypatch):
    place(home)
    ran(monkeypatch, error=ValueError("no line"))
    kosi_daily.round_of_news(DAY)
    yes()
    assert [kosi_daily.round_of_news(DAY) for _ in range(4)] == ["stuck", "stuck", "told", "already"]
    assert "Stuck\n- Viveka: The news could not be read: no line" in kosi_jobs.summary()["text"]


@pytest.mark.parametrize("url", ["http://a.example/feed", "file:///etc/passwd", "https://localhost/x", "https://127.0.0.1.:x", "", None])
def test_a_source_without_a_plain_https_site_is_never_offered(home, url):
    place(home, sources=[{"url": url}])
    try:
        assert kosi_daily.round_of_news(DAY) == "absent"
    finally:
        assert kosi_jobs.jobs() == []


def test_the_real_run_is_kosika_in_its_own_process(home):
    place(home)
    kosi_daily.round_of_news(DAY)
    yes()
    assert kosi_daily.round_of_news(DAY) == "told"
    assert "Viveka: 1 story to read first." in kosi_jobs.summary()["text"]
