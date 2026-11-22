"""Typed splices: preview, validate, then write only the selected lines."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from kosika.edit import (
    EditError,
    apply_edit,
    body_span,
    plan_body_edit,
    plan_edit,
    to_text,
)

SOURCE = """record Out { text: Text }

fn greet() -> Out {
  return {text: "hi"}
}

workflow main() -> Out {
  out = greet()
}
"""


def project(tmp_path: Path) -> Path:
    path = tmp_path / "main.kos"
    # Write bytes, not text: text mode would turn LF into CRLF on Windows and
    # make the expected line endings depend on the test machine.
    path.write_bytes(SOURCE.encode("utf-8"))
    return path


def test_a_preview_changes_nothing_and_shows_the_selected_lines(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = plan_edit(path, 4, 4, '  return {text: "bye"}')
    assert path.read_text(encoding="utf-8") == SOURCE
    assert 'return {text: "hi"}' in preview.diff
    assert 'return {text: "bye"}' in preview.diff
    assert to_text(preview).startswith(f"Edit    {path.resolve()}")
    assert preview.to_dict()["start"] == 4


def test_apply_writes_the_checked_result(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = plan_edit(path, 4, 4, '  return {text: "bye"}')
    apply_edit(preview)
    assert '"bye"' in path.read_text(encoding="utf-8")
    assert path.read_text(encoding="utf-8") == preview.after


def test_apply_refuses_a_file_that_changed_after_the_preview(tmp_path: Path) -> None:
    path = project(tmp_path)
    preview = plan_edit(path, 4, 4, '  return {text: "bye"}')
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(EditError, match="changed after this preview"):
        apply_edit(preview)


def test_an_out_of_range_span_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path)
    with pytest.raises(EditError, match="not inside"):
        plan_edit(path, 9, 12, "x")


def test_a_file_outside_the_root_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    path = project(outside)
    with pytest.raises(EditError, match="outside"):
        plan_edit(path, 4, 4, "x", root=tmp_path / "main.kos")


def test_an_edit_that_does_not_parse_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path)
    with pytest.raises(EditError, match="does not parse"):
        plan_edit(path, 4, 4, "  return {text:")


def test_an_edit_that_does_not_check_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path)
    with pytest.raises(EditError, match="does not check"):
        plan_edit(path, 2, 2, "record Missing { value: Nope }\n")


def test_a_nested_module_finds_the_nearest_project_root(tmp_path: Path) -> None:
    source = tmp_path / "src" / "lib"
    source.mkdir(parents=True)
    lib = source / "lib.kos"
    lib.write_text(
        "export [Point, make_point]\n\n"
        "record Point {\n  x: Number\n}\n\n"
        "fn make_point(x: Number) -> Point {\n  return {x: x}\n}\n",
        encoding="utf-8",
    )
    (tmp_path / "main.kos").write_text(
        'import "src/lib/lib.kos"\n\nworkflow main() -> Point {\n'
        "  p = make_point(1)\n}\n",
        encoding="utf-8",
    )
    (tmp_path / "kosika.toml").write_text(
        'name = "demo"\nentry = "main.kos"\n\n[targets.pack]\n'
        'workflow = "main"\noutput = "pack"\n',
        encoding="utf-8",
    )
    # No --root: the file is two folders down, and the project file above it
    # must be found without the caller naming it.
    replacement = (
        "export [Point, make_other]\n\n"
        "record Point {\n  x: Number\n}\n\n"
        "fn make_other(x: Number) -> Point {\n"
    )
    with pytest.raises(EditError, match="does not check"):
        plan_edit(lib, 1, 7, replacement)


def test_a_declaration_body_is_selected_by_name(tmp_path: Path) -> None:
    path = project(tmp_path)
    assert body_span(SOURCE, "greet") == (4, 4)
    preview = plan_body_edit(path, "greet", '  return {text: "bye"}')
    assert preview.start == 4
    assert preview.end == 4
    assert '"bye"' in preview.after


def test_an_unknown_declaration_body_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path)
    with pytest.raises(EditError, match="No declaration"):
        plan_body_edit(path, "missing", '  return {text: "bye"}')


def test_a_one_line_body_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(b"fn tiny() -> Number { return 1 }\n")
    with pytest.raises(EditError, match="whole lines"):
        plan_body_edit(path, "tiny", "  return 2")


def test_a_nested_declaration_is_not_a_body_target() -> None:
    source = (
        "fn outer() -> Number {\n"
        "  fn inner() -> Number {\n"
        "    return 1\n"
        "  }\n"
        "  return inner()\n"
        "}\n"
    )
    with pytest.raises(EditError, match="top level"):
        body_span(source, "inner")
    assert body_span(source, "outer") == (2, 5)


def test_the_nearest_project_root_wins_over_an_outer_one(tmp_path: Path) -> None:
    (tmp_path / "kosika.toml").write_text(
        'name = "outer"\nentry = "outer.kos"\n\n[targets.outer]\n'
        'workflow = "outer"\noutput = "pack"\n',
        encoding="utf-8",
    )
    (tmp_path / "outer.kos").write_text(
        'import "src/lib.kos"\n\nworkflow outer() -> Out {\n  out = old_name()\n}\n',
        encoding="utf-8",
    )
    inner = tmp_path / "src"
    inner.mkdir()
    (inner / "kosika.toml").write_text(
        'name = "inner"\nentry = "inner.kos"\n\n[targets.inner]\n'
        'workflow = "inner"\noutput = "pack"\n',
        encoding="utf-8",
    )
    (inner / "inner.kos").write_text(
        'import "lib.kos"\n\nworkflow inner() -> Out {\n  out = new_name()\n}\n',
        encoding="utf-8",
    )
    lib = inner / "lib.kos"
    lib.write_text(
        "export [Out, old_name, new_name]\n\n"
        "record Out { text: Text }\n\n"
        'fn old_name() -> Out { return {text: "old"} }\n\n'
        'fn new_name() -> Out { return {text: "new"} }\n',
        encoding="utf-8",
    )
    # The outer project still calls old_name; the inner one already calls the
    # replacement. Only the nearest project root passes this edit.
    replacement = (
        "export [Out, new_name]\n\n"
        "record Out { text: Text }\n\n"
        'fn new_name() -> Out { return {text: "new"} }\n'
    )
    preview = plan_edit(lib, 1, 7, replacement)
    assert '"new"' in preview.after


def test_an_expected_program_is_held_to_the_result(tmp_path: Path) -> None:
    path = project(tmp_path)
    expected = SOURCE.replace('"hi"', '"bye"')
    preview = plan_edit(path, 4, 4, '  return {text: "bye"}', expected=expected)
    assert preview.after == expected
    with pytest.raises(EditError, match="expected AST"):
        plan_edit(path, 4, 4, '  return {text: "bye"}', expected=SOURCE)


def test_an_unchanged_span_is_refused(tmp_path: Path) -> None:
    path = project(tmp_path)
    with pytest.raises(EditError, match="already say"):
        plan_edit(path, 4, 4, '  return {text: "hi"}')


def test_a_non_kosika_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "main.py"
    path.write_text("print('hi')\n", encoding="utf-8")
    with pytest.raises(EditError, match=".kos"):
        plan_edit(path, 1, 1, "print('bye')")


def test_crlf_files_stay_crlf(tmp_path: Path) -> None:
    path = tmp_path / "main.kos"
    path.write_bytes(SOURCE.replace("\n", "\r\n").encode("utf-8"))
    preview = plan_edit(path, 4, 4, '  return {text: "bye"}')
    assert "\r\n" in preview.after
    assert "\n" not in preview.after.replace("\r\n", "")
    apply_edit(preview)
    data = path.read_bytes()
    assert b'"bye"' in data
    assert data.count(b"\r\n") == data.count(b"\n")


def run_cli(*arguments: object) -> subprocess.CompletedProcess[str]:
    root = Path(__file__).resolve().parent.parent
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", "edit", *map(str, arguments)],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_the_cli_previews_without_writing(tmp_path: Path) -> None:
    path = project(tmp_path)
    result = run_cli(
        path, "--lines", "4:4", "--text", '  return {text: "bye"}', "--json"
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["applied"] is False
    assert '"hi"' in path.read_text(encoding="utf-8")


def test_the_cli_applies_the_same_preview(tmp_path: Path) -> None:
    path = project(tmp_path)
    result = run_cli(
        path, "--body", "greet", "--text", '  return {text: "bye"}', "--apply"
    )
    assert result.returncode == 0, result.stderr
    assert "Applied" in result.stdout
    assert '"bye"' in path.read_text(encoding="utf-8")
