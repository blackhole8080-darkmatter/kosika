"""`kosika explain` names a code and shows the programs that reach it.

The lines it prints are the ones in `conformance/refused/*.expected.txt`. Both
engines are already held to those bytes by `tests/test_conformance.py`, so this
file asks no engine: it holds the command to that corpus, and holds the mapping
to the registry `kosika.diagnostics.code_for` owns.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from kosika import explain
from kosika.diagnostics import CODES

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "Check failed: "


def test_every_refused_message_maps_to_its_own_code() -> None:
    for refusal in explain.refusals():
        assert refusal.code in CODES and refusal.code != explain.UNMAPPED, (
            f"{refusal.case}'s message maps to {refusal.code!r}, which is not a "
            "code the registry holds, so `kosika explain` cannot name it: "
            f"{refusal.message!r}"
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


def test_no_refusal_says_a_record_has_no_methods() -> None:
    """A record's methods are its own `fn NAME(self, ...)`, so no message may
    deny them. `KOSIKA.md` defines record methods and the accepted cases use
    them, where a refusal saying otherwise teaches a language that does not
    exist; `tests/test_v01_checker_gaps.py` checks the program that proves it.
    """

    said = [
        refusal.case
        for refusal in explain.refusals()
        if "record has no methods" in refusal.message
    ]
    assert not said, (
        "these refusals tell the writer a record has no methods, which "
        f"KOSIKA.md and the accepted cases contradict: {said}"
    )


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
