"""The parts of an app that Kosika has no piece for, written by Nexus.

A rule works out one more fact about a thing from its own fields: a grade from
a score, a price for each kilometre. Two questions go to the model, apart from
each other. One works out what the answer should be for a few things, and
never sees a program. The other writes the function, and never sees what was
worked out unless its answer differs. Kosika runs the function on every
example. A rule that does not come to agree with them is left out of the app,
and the person is told.

That the two agree is good evidence and no proof: one model did both.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

from .app_reader import WORDS, ReadError, _list, _record

TRIES = 3
EXAMPLES = """You check a rule by hand. For each example, make up plain values and work out the answer the rule gives, step by step in your head. Make the examples differ, and put one right at an edge of the rule."""


def _taken() -> list[str]:
    """The words the app's own code keeps for itself, from where it says so."""

    source = Path(__file__).with_name("app_assets").joinpath("app_builder.kos").read_text(encoding="utf-8")
    return json.loads(re.search(r"^  let taken = (\[.*\])$", source, re.M)[1])


def _name(text: str) -> str:
    """A field's name as the app's own code spells it (ap_ident)."""

    out = re.sub(r"[^a-z0-9]+", "_", text.lower().lstrip("0123456789 ")).strip("_")
    return f"the_{out}" if out in _taken() else out


def _type(kind: str) -> str:
    return {"number": "Number", "yesno": "Bool"}.get(kind, "Text")


def _said(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else f"{value:g}"


def examples_of(part: dict[str, Any], fields: list[dict[str, Any]], ask: Callable[..., Any]) -> list[dict[str, Any]]:
    kinds = {"number": {"type": "number"}, "yesno": {"type": "boolean"}}
    inputs = {f["name"]: {"enum": f["options"]} if f["kind"] == "choice" else kinds.get(f["kind"], WORDS) for f in fields}
    one = _record(**inputs, answer={"type": "number"} if part["how"] == "number" else WORDS)
    got = ask("examples for " + part["title"], EXAMPLES, f"The rule: {part['says']}\nIts answer is called “{part['title']}”.", _record(examples=_list(one, 3, 4)), 400)
    return list(got["examples"])


def program_of(function: str, name: str, fields: list[dict[str, Any]], examples: list[dict[str, Any]]) -> str:
    calls = [f"  expect {name}({', '.join(_said(e[f['name']]) for f in fields)}) == {_said(e['answer'])}" for e in examples]
    return function.strip() + '\n\ntest "the examples" {\n' + "\n".join(calls) + "\n}\n"


def write(part: dict[str, Any], number: int, thing: dict[str, Any], ask: Any, tell: Callable[[str], None] = lambda _t: None) -> dict[str, Any]:
    """The function for one rule: {"code", "examples", "tries", "why"}. `code`
    is "" when Nexus could not write it."""

    from .mcp_server import test_program
    from .nexus_worker import CARD, faults_of, hints_for, program_in, tidied, with_heads, without_tests

    fields = [f for n in part["by"].split(", ") for f in thing["fields"] if f["name"] == n]
    name = f"rule_{number}"
    head = f"fn {name}({', '.join(_name(f['name']) + ': ' + _type(f['kind']) for f in fields)}) -> {'Number' if part['how'] == 'number' else 'Text'}"
    out: dict[str, Any] = {"by": "Nexus", "code": "", "examples": [], "tries": 0, "why": ""}
    try:
        out["examples"] = examples_of(part, fields, ask)
        wanted = f"Write this one function, and nothing else:\n{head}\nWhat it gives: {part['says']}\nReply with the function in one ```kosika block, without a test."
        for out["tries"] in range(1, TRIES + 1):
            tell(f"Nexus writes “{part['title']}”" + (f", try {out['tries']}" if out["tries"] > 1 else ""))
            source, _notes = tidied(program_in(ask.words(f"the program for {part['title']}", CARD, wanted, 500)))
            code = without_tests(with_heads(source, {name: head}))
            if f"fn {name}(" not in code or "import " in code or "workflow " in code or "model " in code:
                out["why"] = "it did not write the function"
                continue
            faults = faults_of(test_program({"source": program_of(code, name, fields, out["examples"])}))
            if not faults:
                return {**out, "code": code.strip(), "why": ""}
            out["why"] = faults[0][:200]
            wanted = (f"This function is not right yet:\n```kosika\n{code.strip()}\n```\nKosika says: " + "\n".join(faults[:3]) + hints_for(code, faults)
                      + f"\nWhat it should give: {part['says']}\nReply with the whole corrected function in one ```kosika block, without a test.")
    except ReadError as exc:
        out["why"] = str(exc)
    return out
