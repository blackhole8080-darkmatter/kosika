"""B1 (first half): every standard-library module parses and passes the checker.

The point is not that they are right — it is that nothing in `kosika/std` has
drifted into a state the compiler cannot read. The glob means a module added
tomorrow is covered without editing this file, and one test reports every
failure at once, named, so a broken module cannot hide behind a green run.

Still open for B1 proper: proving each module exports what it claims.
"""

from pathlib import Path

from kosika.checker import check
from kosika.modules import load_program

STD = Path(__file__).resolve().parents[1] / "kosika" / "std"


def test_the_standard_library_is_here() -> None:
    modules = sorted(STD.glob("*.kos"))
    assert modules, f"no modules under {STD}"


def test_every_std_module_parses_and_checks() -> None:
    modules = sorted(STD.glob("*.kos"))
    failures: dict[str, str] = {}
    for path in modules:
        try:
            check(load_program(path))
        except Exception as error:  # noqa: BLE001 - report every failure, not the first
            failures[path.name] = f"{type(error).__name__}: {error}"
    assert not failures, failures
