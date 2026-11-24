"""The counts in "Kosika x the software map" must be the ones in this tree.

That document is an artifact, not a file here, so the numbers it states are
restated below with the sentence each one appears in. The doc and this table are
one change: when a count moves, this fails with the doc's own wording and the
measured value side by side, the same way `FLOOR` in
`tests/test_conformance_coverage.py` holds the rule count.

The counts are of tracked files, as `tests/test_conformance.py` counts the
corpus: an untracked working copy of `kosika/std/designs_plot.kos` is not part
of the collection the doc describes.

The artifact is "Kosika x the software map: what is already in, what is next",
revision 33.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from kosika import explain
from kosika.coverage import measure
from kosika.diagnostics import CODES

ROOT = Path(__file__).resolve().parents[1]

#: The doc's "two engines" paragraph: "`kosika/parser.py` at 2,169 lines,
#: `kosika/checker.py` at 2,946 and `kosika/runtime.py` at 3,100, against
#: `native/parser.go` at 1,201, `native/check.go` at 2,058 (the workflow half is
#: a further 965 in `native/check_workflows.go`) and `native/eval.go` at 701".
ENGINE_LINES = {
    "kosika/parser.py": 2169,
    "kosika/checker.py": 2946,
    "kosika/runtime.py": 3100,
    "native/parser.go": 1201,
    "native/check.go": 2058,
    "native/check_workflows.go": 965,
    "native/eval.go": 701,
}

#: The doc's declines section: "244 rules, 48 accepted programs in
#: `conformance/cases/`, 247 refused ones in `conformance/refused/`", "217 of
#: 244 rules held today", and "the other 27".
RULES = 244
HELD = 217
BLOCKED = 27

CASES = 48
REFUSED = 247
#: "217 of them reach a checker rule, and the other 21 are refused by the
#: parser or the module loader."
REFUSED_ELSEWHERE = 21

#: "a standard library of 34 files and about 16,000 lines".
STD_FILES = 34
STD_THOUSANDS = 16

#: The ranked list's landed item: "247 refused programs, every one mapped to a
#: registered code, 120 codes in all of which 87 are reached by a refusal".
DIAGNOSTIC_CODES = 120
CODES_REACHED = 87


def _tracked(folder: str, suffix: str) -> list[Path]:
    """The tracked `suffix` files directly under `folder`.

    `git ls-files` lets a `*` match across directories, so a folder's own
    `lib/` modules come back too; they are filtered out, because the corpus
    counts its cases, not the modules they import.
    """

    listed = subprocess.run(
        ["git", "ls-files", "-z", f"{folder}/*"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    here = ROOT / folder
    return [
        path
        for path in (ROOT / name for name in listed.split("\0") if name)
        if path.parent == here and path.name.endswith(suffix)
    ]


def _lines(relative: str) -> int:
    return len((ROOT / relative).read_text(encoding="utf-8").splitlines())


def test_the_engine_line_counts_are_the_ones_the_doc_gives() -> None:
    measured = {name: _lines(name) for name in ENGINE_LINES}
    drifted = {
        name: (ENGINE_LINES[name], measured[name])
        for name in ENGINE_LINES
        if ENGINE_LINES[name] != measured[name]
    }
    assert not drifted, (
        "the software map doc's engine sizes no longer match the tree "
        f"(doc, tree): {drifted}. Change its two-engines paragraph and "
        "ENGINE_LINES together."
    )


def test_the_rule_counts_are_the_ones_the_doc_gives() -> None:
    report = measure()
    measured = (len(report.rules), len(report.covered), len(report.uncovered))
    assert measured == (RULES, HELD, BLOCKED), (
        f"the software map doc says {RULES} rules, {HELD} held and {BLOCKED} "
        f"blocked; the tree has {measured[0]} rules, {measured[1]} held and "
        f"{measured[2]} blocked. Change the doc and RULES, HELD and BLOCKED "
        "together."
    )


def test_the_corpus_sizes_are_the_ones_the_doc_gives() -> None:
    cases = len(_tracked("conformance/cases", ".kos"))
    refused = len(_tracked("conformance/refused", ".kos"))
    assert (cases, refused) == (CASES, REFUSED), (
        f"the software map doc says {CASES} accepted programs and {REFUSED} "
        f"refused; the tree has {cases} and {refused}. Change the doc and "
        "CASES and REFUSED together."
    )


def test_the_split_between_checker_and_parser_refusals_is_the_one_the_doc_gives() -> None:
    elsewhere = len(measure().refused_elsewhere)
    assert elsewhere == REFUSED_ELSEWHERE, (
        f"the software map doc says {REFUSED_ELSEWHERE} refused programs never "
        f"reach a checker rule; the tree has {elsewhere}. Change the doc and "
        "REFUSED_ELSEWHERE together."
    )


def test_the_standard_library_size_is_the_one_the_doc_gives() -> None:
    files = _tracked("kosika/std", ".kos")
    total = sum(len(path.read_text(encoding="utf-8").splitlines()) for path in files)
    assert len(files) == STD_FILES, (
        f"the software map doc says the standard library is {STD_FILES} files; "
        f"the tree has {len(files)}. Change the doc and STD_FILES together."
    )
    assert round(total / 1000) == STD_THOUSANDS, (
        f"the software map doc says 'about {STD_THOUSANDS},000 lines'; the tree "
        f"has {total}. Change the doc and STD_THOUSANDS together."
    )


def test_the_diagnostic_code_counts_are_the_ones_the_doc_gives() -> None:
    grouped = explain.by_code()
    reached = sum(1 for code in CODES if grouped.get(code))
    assert (len(CODES), reached) == (DIAGNOSTIC_CODES, CODES_REACHED), (
        f"the software map doc says {DIAGNOSTIC_CODES} diagnostic codes with "
        f"{CODES_REACHED} reached by a refused program; the tree has "
        f"{len(CODES)} codes with {reached} reached. Change the doc and "
        "DIAGNOSTIC_CODES and CODES_REACHED together."
    )
