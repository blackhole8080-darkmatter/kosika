"""The science engine, registered as one capability.

`std/science.kos` is the library; this module is how a brain reaches it. One
`Skill` named `kosika.science`, whose handler asks the engine a question and
answers in the engine's own records, so a science row appears in
`kosika capabilities` beside maths, memory and networks and is routed on the
same bus.

    from .science_engine import load_science_engine
    load_science_engine(brain.registry)
    brain.invoke("kosika.science", {"formula": "H2O"})

The program is loaded and checked once, then run per question, so a second
call costs a workflow rather than a compile. Nothing here computes chemistry:
the arithmetic is in Kosika, and this module only carries the question.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from .skills_framework import (
    Skill,
    SkillKind,
    SkillOutput,
    SkillParameter,
    SkillRegistry,
    SkillStatus,
)

SCIENCE = "kosika.science"
LIBRARY = Path(__file__).resolve().parent / "std" / "science.kos"

#: The engine's five questions. Each is one operation of the workflow.
OPERATIONS = ("atoms", "mass", "moles", "balance", "convert")

_program: Optional[Any] = None


def _loaded() -> Any:
    """The engine, parsed and checked once, then reused for every question."""

    global _program
    if _program is None:
        from .checker import check
        from .modules import load_program

        program = load_program(LIBRARY)
        check(program)
        _program = program
    return _program


def ask(
    op: str,
    formula: str = "",
    value: float = 0.0,
    from_unit: str = "",
    to_unit: str = "",
) -> Dict[str, Any]:
    """Ask the engine one question; returns its `SeAnswer` as plain values."""

    if op not in OPERATIONS:
        raise ValueError(
            f"unknown science op {op!r}; use one of: {', '.join(OPERATIONS)}"
        )
    from .runtime import run

    answer = run(
        _loaded(),
        "se_ask",
        None,
        inputs={
            "ask": {
                "op": op,
                "formula": formula,
                "value": value,
                "from": from_unit,
                "to": to_unit,
            }
        },
    )
    return dict(answer)


def science_skill() -> Skill:
    """The engine as a `Skill`, so it is routable and listable like any other."""

    def handle(type: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        payload = payload or {}
        op = str(payload.get("op", type))
        return ask(
            op,
            formula=str(payload.get("formula", "")),
            value=float(payload.get("value", 0.0)),
            from_unit=str(payload.get("from", "")),
            to_unit=str(payload.get("to", "")),
        )

    return Skill(
        id=SCIENCE,
        name="Science",
        kind=SkillKind.ALGORITHM,
        description="Atoms, molar mass, moles, balanced reactions and unit "
        "conversion, from Kosika's own arithmetic.",
        parameters=[
            SkillParameter("type", "Text", description="the message type"),
            SkillParameter(
                "payload", "Record", required=False, description="the message body"
            ),
        ],
        output=SkillOutput("Record"),
        implementation=handle,
        status=SkillStatus.VALIDATED,
        tags=["science", "chemistry", "units"],
    )


def load_science_engine(registry: SkillRegistry) -> SkillRegistry:
    """Load the engine onto a bus, so it composes with the other skills."""

    registry.load_skill(science_skill())
    return registry
