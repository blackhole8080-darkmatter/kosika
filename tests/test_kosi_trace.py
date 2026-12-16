"""A coder run's trace (kosika/kosi_trace.py): each step with exactly what
the run kept, "Not run" where it kept nothing, and only a name, never a path."""

import ast
from pathlib import Path

from kosika import kosi_trace

REPORT = """# add Number.clamp to std/number.kos

2026-12-10, 38 s, {verdict}

## Files changed
- kosika/std/number.kos
- tests/test_number.py

## Checked afterwards
- {mark} pytest tests/test_number.py
{why}
## What the coder said

Added clamp and a test; both engines agree.

{fail}Judged by develop.kos.
"""

PATCH = """diff --git a/kosika/std/number.kos b/kosika/std/number.kos
--- a/kosika/std/number.kos
+++ b/kosika/std/number.kos
@@ -1,1 +1,2 @@
+fn clamp(x: Number, lo: Number, hi: Number) -> Number { return x.max(lo).min(hi) }
diff --git a/tests/test_number.py b/tests/test_number.py
--- a/tests/test_number.py
+++ b/tests/test_number.py
@@ -0,0 +1 @@
+def test_clamp(): pass
"""


def run(tmp_path, passed=True, kept=None, report=True):
    folder = tmp_path / "2026-12-10-3"
    folder.mkdir()
    (folder / "request.txt").write_text("add Number.clamp to std/number.kos", encoding="utf-8")
    if report:
        fail = "" if passed else "## pytest tests/test_number.py\n\n```\nE   assert 3 == 2\n```\n\n"
        (folder / "report.md").write_text(REPORT.format(verdict="passed its checks" if passed else "did not pass",
                                                        mark="PASS" if passed else "FAIL", fail=fail,
                                                        why="" if passed else "\nWhy it did not pass: a check failed\n"), encoding="utf-8")
        (folder / "change.patch").write_text(PATCH, encoding="utf-8")
    if kept:
        (folder / "kept.txt").write_text(kept, encoding="utf-8")
    return folder


def test_each_file_step_is_its_exact_diff(tmp_path):
    t = kosi_trace.run_trace(run(tmp_path))
    by = {s["label"]: s for s in t["steps"]}
    assert by["Request"]["text"] == "add Number.clamp to std/number.kos"
    assert by["kosika/std/number.kos"]["kind"] == "diff"
    assert by["kosika/std/number.kos"]["text"].startswith("diff --git a/kosika/std/number.kos")
    assert "test_number" not in by["kosika/std/number.kos"]["text"]  # only that file's part
    assert "both engines agree" in by["Coder worked"]["text"]
    assert by["Waiting for Keep"]["state"] == ""
    assert "action" not in t  # the inspector only reads: Keep stays in Coders


def test_a_failed_check_shows_its_output_and_offers_no_keep(tmp_path):
    t = kosi_trace.run_trace(run(tmp_path, passed=False))
    check = next(s for s in t["steps"] if s["kind"] == "output")
    assert check["state"] == "bad" and check["text"] == "E   assert 3 == 2"  # the fenced output, nothing after it
    assert "action" not in t and t["passed"] is False


def test_a_passed_check_says_its_output_was_not_kept(tmp_path):
    check = next(s for s in kosi_trace.run_trace(run(tmp_path))["steps"] if s["kind"] == "output")
    assert check["state"] == "ok" and "only when it fails" in check["text"]


def test_a_run_without_a_report_says_not_run(tmp_path):
    t = kosi_trace.run_trace(run(tmp_path, report=False))
    assert t["steps"][-1]["text"].startswith(kosi_trace.NOT_RUN)
    assert "action" not in t


def test_a_kept_run_says_so(tmp_path):
    t = kosi_trace.run_trace(run(tmp_path, kept="https://github.com/x/pull/9"))
    assert t["steps"][-1]["label"] == "Kept" and "action" not in t


def test_only_a_run_name_in_the_work_folder_is_read(tmp_path):
    run(tmp_path)
    assert kosi_trace.trace("2026-12-10-3", tmp_path)["steps"]
    for bad in ("../etc", "/etc/passwd", "2026-12-10-3/../..", ""):
        assert "error" in kosi_trace.trace(bad, tmp_path)


def test_the_trace_only_reads():
    tree = ast.parse(Path(kosi_trace.__file__).read_text(encoding="utf-8"))
    called = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
              for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert not called & {"write_text", "write_bytes", "open", "unlink", "run", "Popen", "keep", "keep_all", "start", "urlopen"}
