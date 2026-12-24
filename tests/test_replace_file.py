"""Several runs may write the same file at once: none fails, none is mixed."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from kosika.remembered import Remembered
from kosika.replace_file import replace_file


def test_many_writers_of_one_file(tmp_path: Path) -> None:
    path = tmp_path / "kept.json"
    texts = [chr(65 + i) * 100_000 for i in range(40)]
    with ThreadPoolExecutor(20) as pool:
        list(pool.map(lambda text: replace_file(path, text), texts))
    assert path.read_text(encoding="utf-8") in texts
    assert [item.name for item in tmp_path.iterdir()] == ["kept.json"]


def test_a_failed_write_leaves_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "kept.json"
    replace_file(path, "old")
    with pytest.raises(UnicodeEncodeError):
        replace_file(path, "\ud800")
    assert path.read_text(encoding="utf-8") == "old"
    assert [item.name for item in tmp_path.iterdir()] == ["kept.json"]


def test_runs_that_remember_the_same_step_at_once(tmp_path: Path) -> None:
    def keep(_: int) -> None:
        Remembered(tmp_path).keep("key", "main.step", {"n": 1}, {"n": 2}, [])

    with ThreadPoolExecutor(20) as pool:
        list(pool.map(keep, range(200)))
