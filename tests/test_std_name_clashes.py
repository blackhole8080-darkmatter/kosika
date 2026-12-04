"""No two standard-library modules may claim the same name.

A program that imports both modules is refused when they export one name
(`Conflicting module declaration ...`), and records, choices, models and the
other shared declarations clash even when neither module exports them. So a
new std module that reuses a name only breaks the programs that import it
next to the other module, long after the module was merged. This check
catches it when the module is added.

The clashes below were already in the library when the check was written.
The list may only shrink: rename one side and remove its line here.
"""

from __future__ import annotations

import unittest
from collections import defaultdict
from functools import cache
from pathlib import Path

from kosika.modules import CATEGORIES
from kosika.parser import parse

STD = Path(__file__).resolve().parents[1] / "kosika" / "std"

#: Function and workflow names, like `train`, belong to their own file
#: unless exported, so only exported ones can clash. Every other kind of
#: declaration is shared by the whole program and always can.
_FILE_SCOPED = ("functions", "workflows")

KNOWN_CLASHES = {
    "Layer": ("layers.kos", "nn.kos"),
    "Link": ("designs_draw.kos", "paths.kos"),
    "MemoryKey": ("brain.kos", "brain_core.kos", "designs_generative.kos"),
    "MemorySaved": ("brain.kos", "brain_core.kos", "designs_generative.kos"),
    "MemoryText": ("brain.kos", "brain_core.kos"),
    "Net": ("designs_network.kos", "nn.kos"),
    "accuracy": ("layers.kos", "learn.kos"),
    "an_problems": ("anime.kos", "designs_anim.kos"),
    "guess": ("layers.kos", "learn.kos"),
    "loss": ("layers.kos", "nn.kos"),
    "memory": (
        "brain.kos",
        "brain_core.kos",
        "designs_generative.kos",
        "maths.kos",
    ),
    "probabilities": ("layers.kos", "learn.kos"),
    "train": ("learn.kos", "nn.kos"),
}


@cache
def claimed_names() -> dict[str, tuple[str, ...]]:
    """Each name two or more std modules claim, with the modules."""

    owners: dict[str, set[str]] = defaultdict(set)
    for path in sorted(STD.glob("*.kos")):
        program = parse(path.read_text(encoding="utf-8"))
        exported = set(program.exports)
        for category in CATEGORIES:
            for item in getattr(program, category):
                if category in _FILE_SCOPED and item.name not in exported:
                    continue
                owners[item.name].add(path.name)
    return {
        name: tuple(sorted(modules))
        for name, modules in owners.items()
        if len(modules) > 1
    }


class StdNameClashTests(unittest.TestCase):
    def test_no_new_name_is_claimed_by_two_std_modules(self) -> None:
        clashes = claimed_names()
        new = {
            name: modules
            for name, modules in clashes.items()
            if KNOWN_CLASHES.get(name) != modules
        }
        self.assertEqual(
            new,
            {},
            "Two std modules claim the same name, so a program importing both "
            "is refused. Give the new one a name only it uses (std modules "
            "use a short prefix, such as sw_ or Dz).",
        )

    def test_the_known_list_only_names_clashes_that_still_exist(self) -> None:
        clashes = claimed_names()
        fixed = sorted(name for name in KNOWN_CLASHES if name not in clashes)
        self.assertEqual(
            fixed, [], "These clashes are gone: remove them from KNOWN_CLASHES."
        )


if __name__ == "__main__":
    unittest.main()
