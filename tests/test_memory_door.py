"""The read-only memory door: one recall over every store, nothing merged,
nothing written, and one project's memories never shown for another."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from kosika import memory_door
from kosika.lessons import Lessons
from kosika.memory import MemoryStore
from kosika.remembered import Remembered

ROOT = Path(__file__).resolve().parents[1]


def snapshot(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def make_brain(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "timeline.json").write_text(json.dumps({
        "e1": {"part": "kosi", "session": "kosi-2026-12-20", "seq": 1, "at": "2026-12-20T10:00:00",
               "ask": "draw a parser diagram for dates", "did": "designs", "outcome": "passed",
               "checked_by": "check", "words": ""},
        "e2": {"part": "kosi", "session": "kosi-2026-12-21", "seq": 2, "at": "2026-12-21T10:00:00",
               "ask": "summarise the anime plan", "did": "research", "outcome": "unchecked",
               "checked_by": "", "words": ""},
    }), encoding="utf-8")
    (folder / "working.json").write_text(json.dumps({
        "working:kosi-2026-12-21": {"turns": ["what did we say about date parsing?"]},
    }), encoding="utf-8")
    return folder


def make_kosi(home: Path) -> Path:
    (home / "memory").mkdir(parents=True)
    (home / "memory" / "brain.json").write_text(json.dumps({
        "n1": {"kind": "lesson", "topic": "date questions", "text": "code"},
        "n2": {"kind": "fact", "topic": "ignored", "text": "not a lesson"},
    }), encoding="utf-8")
    return home


def make_project(folder: Path, answer: str) -> Path:
    folder.mkdir(parents=True)
    Lessons(folder).keep("parse_date", "How do I parse ISO dates?", answer)
    Remembered(folder).keep("k1", "tidy", {"text": "dates in March"}, {"text": "2026-03-01"}, [])
    MemoryStore(folder).remember("notes", "dates", {"note": "parse dates with to_date"})
    return folder


def test_one_recall_reads_every_store(tmp_path: Path) -> None:
    scope = memory_door.Scope(make_brain(tmp_path / "brain"), make_kosi(tmp_path / "kosi"),
                              (make_project(tmp_path / "alpha", "use to_date"),))
    got = memory_door.recall("parse dates", scope, most=50)
    stores = {hit.store for hit in got.hits}
    assert {"brain episodes", "brain talk", "kosi taught", "lessons", "steps", "memories"} <= stores
    assert got.hits[0].score >= got.hits[-1].score
    checked = {hit.store: hit.checked for hit in got.hits}
    assert checked["brain episodes"] == "passed"
    assert checked["lessons"].startswith("kept after acceptance")
    assert checked["kosi taught"] == "taught by you"
    assert all("ignored" not in hit.text for hit in got.hits)


def test_nothing_is_written(tmp_path: Path) -> None:
    make_brain(tmp_path / "brain")
    make_kosi(tmp_path / "kosi")
    make_project(tmp_path / "alpha", "use to_date")
    before = snapshot(tmp_path)
    scope = memory_door.Scope(tmp_path / "brain", tmp_path / "kosi", (tmp_path / "alpha", tmp_path / "missing"))
    memory_door.recall("parse dates anime", scope)
    memory_door.stores(scope)
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "missing").exists()


def test_a_project_sees_only_its_own_folder(tmp_path: Path) -> None:
    make_project(tmp_path / "alpha", "alpha-secret-answer")
    beta = make_project(tmp_path / "beta", "beta answer")
    got = memory_door.recall("parse dates", memory_door.Scope(projects=(beta,)))
    assert got.hits
    assert all("alpha" not in hit.text and "alpha" not in hit.where for hit in got.hits)
    assert all(store.where.startswith(str(beta)) for store in got.stores)


def test_the_map_says_what_each_store_holds(tmp_path: Path) -> None:
    scope = memory_door.Scope(make_brain(tmp_path / "brain"), tmp_path / "no-kosi",
                              (make_project(tmp_path / "alpha", "x"),))
    listed = {s.name: s for s in memory_door.stores(scope)}
    assert listed["brain episodes"].entries == 2
    assert listed["kosi taught"].note == "not there"
    assert listed["lessons"].entries == 1
    assert listed["steps"].entries == 1
    assert listed["memories"].entries == 1


def test_a_broken_store_is_said_not_fatal(tmp_path: Path) -> None:
    brain = tmp_path / "brain"
    brain.mkdir()
    (brain / "timeline.json").write_text("{not json", encoding="utf-8")
    listed = {s.name: s for s in memory_door.stores(memory_door.Scope(brain=brain))}
    assert listed["brain episodes"].note.startswith("cannot be read")
    assert memory_door.recall("anything", memory_door.Scope(brain=brain)).hits == []


def test_no_words_no_hits(tmp_path: Path) -> None:
    scope = memory_door.Scope(make_brain(tmp_path / "brain"))
    assert memory_door.recall("the and of", scope).hits == []


def test_the_command_line(tmp_path: Path) -> None:
    project = make_project(tmp_path / "alpha", "use to_date")
    env = {"KOSIKA_BRAIN_MEMORY": str(make_brain(tmp_path / "brain")), "KOSIKA_KOSI_HOME": str(tmp_path / "kosi")}
    import os

    run = subprocess.run(
        [sys.executable, "-m", "kosika.cli", "memory", "recall", "parse dates", "--project", str(project), "--json"],
        capture_output=True, text=True, cwd=ROOT, env={**os.environ, **env}, timeout=60,
    )
    assert run.returncode == 0, run.stderr
    got = json.loads(run.stdout)
    assert {h["store"] for h in got["hits"]} >= {"brain episodes", "lessons"}
    shown = subprocess.run(
        [sys.executable, "-m", "kosika.cli", "memory", "map", "--project", str(project)],
        capture_output=True, text=True, cwd=ROOT, env={**os.environ, **env}, timeout=60,
    )
    assert shown.returncode == 0 and "lessons" in shown.stdout
