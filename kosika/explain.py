"""Explain a diagnostic code with the programs the checker refuses for it.

    kosika explain check/choice
    kosika explain --list

Every message printed here is the one in `conformance/refused/NAME.expected.txt`,
and both engines are held to that line byte for byte: the reference by
`tests/test_conformance.py`, the native engine by the same file and, for every
refusal this module prints, by `tests/test_explain.py`.

The code is not invented for this command. `kosika.diagnostics` already maps a
refusal onto a stable code, and the prefix the CLI adds (`Check failed: `) is
taken off before the mapping, because the message is what gets a code, not the
words around it.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from .diagnostics import CODES, code_for

ROOT = Path(__file__).resolve().parents[1]
REFUSED = ROOT / "conformance" / "refused"
#: What the reference engine writes before a refusal. The message is the part
#: a diagnostic code is matched against.
PREFIX = "Check failed: "
#: The one code that means "no rule claimed this message".
UNMAPPED = "kosika/internal-error"


class ExplainError(ValueError):
    """The code asked about is not reached by any refused program."""


@dataclass(frozen=True)
class Refusal:
    """One refused program: the code it reaches and the message it prints."""

    case: str
    code: str
    message: str
    path: Path

    @property
    def body(self) -> str:
        """The message without the CLI's prefix, as the registry matches it."""

        return self.message.removeprefix(PREFIX)

    def source(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @property
    def where(self) -> str:
        return self.path.relative_to(ROOT).as_posix()


def refusals() -> list[Refusal]:
    """Every refused program, in name order, with its code and message."""

    found: list[Refusal] = []
    for case in sorted(REFUSED.glob("*.kos")):
        message = case.with_suffix(".expected.txt").read_text(encoding="utf-8").strip()
        found.append(
            Refusal(
                case=case.stem,
                code=code_for(message.removeprefix(PREFIX)),
                message=message,
                path=case,
            )
        )
    return found


def by_code(found: list[Refusal] | None = None) -> dict[str, list[Refusal]]:
    """The refusals grouped by code, each group in name order."""

    grouped: dict[str, list[Refusal]] = {}
    for refusal in found if found is not None else refusals():
        grouped.setdefault(refusal.code, []).append(refusal)
    return grouped


def _unknown(code: str) -> ExplainError:
    close = get_close_matches(code, list(CODES), n=1, cutoff=0.5)
    nearest = f" The closest is {close[0]!r}." if close else ""
    return ExplainError(
        f"There is no {code!r} code.{nearest} "
        f"`kosika explain --list` names all {len(CODES)}."
    )


def text(code: str, *, programs: int = 1) -> str:
    """What the code means, the programs that reach it, and the first ones in full."""

    group = by_code().get(code)
    if not group:
        raise _unknown(code)
    many = len(group) != 1
    lines = [f"{code}: {CODES[code]}", ""]
    lines.append(
        f"{len(group)} refused program{'s' if many else ''} reach it:"
    )
    for refusal in group:
        lines.extend(
            [
                f"  {refusal.case}  {refusal.where}",
                f"    {refusal.message}",
            ]
        )
    for refusal in group[: max(programs, 0)]:
        lines.extend(["", f"{refusal.case}:", "", refusal.source().rstrip("\n")])
    return "\n".join(lines) + "\n"


def listing() -> str:
    """Every code, how many refused programs reach it, and what it means."""

    found = by_code()
    reached = sum(1 for code in CODES if found.get(code))
    lines = [
        f"{len(CODES)} codes, {reached} reached by a refused program",
        "",
    ]
    for code in sorted(CODES):
        count = len(found.get(code, ()))
        mark = f"{count:>3}" if count else "  -"
        lines.append(f"{code:<28} {mark}  {CODES[code]}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments or arguments[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if arguments else 2
    if arguments[0] == "--list":
        print(listing(), end="")
        return 0
    try:
        print(text(arguments[0]), end="")
    except ExplainError as exc:
        print(f"Explain failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
