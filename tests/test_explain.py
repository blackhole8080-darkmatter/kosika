"""`kosika explain` names a code and shows the programs that reach it.

The messages it prints are the ones in `conformance/refused/*.expected.txt`, and
both engines must print each of those lines byte for byte: the reference is
asked here, the native engine is built and asked too (the native half is skipped
on a machine without Go, as `tests/test_conformance.py` does).

The mapping itself is not re-derived: `kosika.diagnostics.code_for` owns it, and
every refused message has to land on a registered code, never on the fallback.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from kosika import conformance, explain
from kosika.diagnostics import CODES
from kosika.engines import child_environment

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "native"
PREFIX = "Check failed: "


def _programs() -> list[Path]:
    return sorted((ROOT / "conformance" / "refused").glob("*.kos"))


def test_every_refused_message_maps_to_a_registered_code() -> None:
    unregistered = {
        refusal.case: refusal.code
        for refusal in explain.refusals()
        if refusal.code not in CODES
    }
    assert not unregistered, (
        "a refused program's message maps to a code the registry does not "
        f"hold, so `kosika explain` cannot name it: {unregistered}"
    )


def test_no_refused_message_falls_back_to_the_unmapped_code() -> None:
    fell_back = [
        refusal.case
        for refusal in explain.refusals()
        if refusal.code == explain.UNMAPPED
    ]
    assert not fell_back, (
        "these refused messages match no diagnostic code, so explaining them "
        f"would say only 'no rule claimed this': {fell_back}"
    )


def test_the_corpus_is_every_refused_program() -> None:
    found = {refusal.case for refusal in explain.refusals()}
    assert found == {path.stem for path in _programs()}, (
        "explain's table and conformance/refused/ disagree about which "
        "programs exist"
    )


def test_explain_prints_every_message_of_a_code_verbatim() -> None:
    grouped = explain.by_code()
    assert grouped, "no refused program reaches a code"
    for code, group in grouped.items():
        printed = explain.text(code, programs=0)
        assert printed.startswith(f"{code}: {CODES[code]}"), printed
        for refusal in group:
            assert refusal.message in printed, (
                f"`kosika explain {code}` does not print {refusal.case}'s "
                f"message as the corpus holds it: {refusal.message!r}"
            )


def test_explain_prints_the_program_behind_the_message() -> None:
    code = "check/choice"
    first = explain.by_code()[code][0]
    printed = explain.text(code, programs=1)
    assert first.source().rstrip("\n") in printed
    assert first.where in printed
    assert first.message in printed


def test_an_unknown_code_names_the_nearest() -> None:
    with pytest.raises(explain.ExplainError) as raised:
        explain.text("check/choise")
    assert "'check/choice'" in str(raised.value)


def test_the_listing_holds_every_code() -> None:
    printed = explain.listing()
    for code in CODES:
        assert code in printed


def _cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "kosika.cli", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_the_cli_explains_a_code() -> None:
    ran = _cli("explain", "check/choice")
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.startswith("check/choice: ")
    assert PREFIX in ran.stdout


def test_the_cli_lists_the_codes() -> None:
    ran = _cli("explain", "--list")
    assert ran.returncode == 0, ran.stderr
    assert "check/choice" in ran.stdout


def test_the_cli_refuses_an_unknown_code() -> None:
    ran = _cli("explain", "check/nonsense")
    assert ran.returncode == 2
    assert "There is no 'check/nonsense' code" in ran.stderr


def test_the_reference_engine_prints_every_refused_message() -> None:
    for program in _programs():
        printed, code = conformance.report(program)
        wanted = conformance.expected_path(program).read_text(encoding="utf-8")
        assert printed == wanted, program.name
        assert code == 2, program.name


@pytest.mark.skipif(
    shutil.which("go") is None, reason="Go is not installed, so the native engine is not built"
)
def test_the_native_engine_prints_every_refused_message_byte_for_byte() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = Path(folder) / "kosika-native.exe"
        built = subprocess.run(
            ["go", "build", "-o", str(engine), "."],
            cwd=NATIVE,
            capture_output=True,
            text=True,
            env=child_environment(),
        )
        assert built.returncode == 0, "the native engine does not build:\n" + built.stderr
        for program in _programs():
            ran = subprocess.run(
                [str(engine), "test", str(program)],
                capture_output=True,
                env=child_environment(),
            )
            printed = ran.stdout.decode("utf-8").replace("\r\n", "\n")
            wanted = conformance.expected_path(program).read_text(encoding="utf-8")
            assert printed == wanted, program.name
            assert ran.returncode == 2, program.name
