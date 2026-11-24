"""Why each checker rule no refused program reaches, one reason per rule.

`tests/test_conformance_coverage.py` holds the suite to a count. This holds the
count to its reasons. Every rule `kosika.coverage.measure()` leaves uncovered is
named here with the check that stands between a source and it, and that check is
run: a parser that refuses first, a module or checker check that shadows it, a
lowering `load_program` always does, or an AST node no source builds.

The table is asserted to be exactly the uncovered set, so a rule becoming
reachable again — a parser that stops refusing first, a shadowing check that is
moved or deleted, a lowering that moves out of `load_program` — fails here,
where the reason is written, instead of only moving a number in the coverage
test.

Where the check that shadows a rule is already shown by a program in
`conformance/refused/`, the entry names that case rather than restating it: the
`case` field is the program, and the assertion is that it is still refused by
the rule the entry names, not by the one it is about.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from kosika.checker import CheckError
from kosika.coverage import REFUSED, _raised_on, measure, rule_sites
from kosika.modules import load_program

#: A record whose field names an undeclared type. The module's unknown-name
#: check refuses it before the checker can say "Unknown field type".
UNKNOWN_TYPE = """record Q { x: Nope }

workflow main(q: Q) -> Q {
  r = q
}
"""

#: A tool step mixing a named argument with a literal that has no name of its
#: own, which the parser refuses before the checker's argument rules run.
TOOL_MIXED = """record Q { text: Text }
record A { text: Text }

tool t {
  source mcp "s"
  operation: "o"
  access: observe
  input: Q
  output: A
}

agent clerk { can: [t] }

workflow main(q: Q) -> A {
  r = execute clerk.t("x", text: q.text)
}
"""

#: A function call with the same mixture: the parser refuses it too.
FUNCTION_MIXED = """record Q { text: Text }

fn keep(text: Text, extra: Text) -> Q {
  return {text: text}
}

workflow main(q: Q) -> Q {
  r = keep("x", text: q.text)
}
"""


@dataclass(frozen=True)
class Blocked:
    """One rule the suite leaves uncovered, and the check that keeps it so.

    `source` is a program written here, or `case` names one already in
    `conformance/refused/`; exactly one of the two is given. `outcome` says what
    the loader does with it instead: `parse` refuses it before the checker
    (`phrase` is the parser's words), `module` refuses it before the checker runs
    at all, `refused` reaches another checker rule first (`refused_at`), and
    `accepted` loads.
    """

    line: int
    says: str
    why: str
    source: str = ""
    case: str = ""
    files: tuple[tuple[str, str], ...] = ()
    outcome: str = ""
    phrase: str = ""
    refused_at: int | None = None


BLOCKED: tuple[Blocked, ...] = (
    Blocked(
        157,
        "Unknown record type ",
        "`_record_fields` is asked for a record the program does not declare, "
        "but the module's unknown-name check refuses that name first, naming it.",
        source=UNKNOWN_TYPE,
        outcome="module",
    ),
    Blocked(
        305,
        "Unknown field type ",
        "a field's type that names nothing is refused by the module's "
        "unknown-name check before the checker types a field.",
        source=UNKNOWN_TYPE,
        outcome="module",
    ),
    Blocked(
        445,
        "Unsupported literal value ",
        "a literal is written as a text, a number, or `true`/`false`, and "
        "`_literal_type` names all of them; the `LiteralExpr(None)` the parser "
        "builds itself is the empty `else` of a loop or an `if` without one, "
        "and a branch with no value is never typed.",
        source="""record Ask { text: Text }

fn word(n: Number, empty: Bool) -> Text {
  let label: Text = "many"
  let off: Number = -1
  if empty { return "none" }
  if n > 1000 { return f"big {n}" }
  return label
}

workflow main(a: Ask) -> Ask {
  r = a
}
""",
        outcome="accepted",
    ),
    Blocked(
        813,
        "Non-exhaustive match: add a final case _",
        "the guard after the arms is for a match that read no arm at all; an "
        "empty match is refused by the earlier raise, and any arm gives a type.",
        source="""fn f(n: Number) -> Number {
  return match n {
  }
}
""",
        outcome="refused",
        refused_at=811,
    ),
    Blocked(
        852,
        "Step  uses return outside a function body",
        "`return` is only read inside a function body or a step block, and both "
        "set the returns type the rule tests; anywhere else it is a parse error.",
        source="""record Q { text: Text }

workflow main(q: Q) -> Q {
  return q
}
""",
        outcome="parse",
        phrase="Unexpected workflow item 'return'",
    ),
    Blocked(
        917,
        "Step  fail expects a Text reason, got ",
        '`fail` is only read when a text follows it (`fail "..."` or '
        '`fail f"..."`); with any other reason the word is a variable, and '
        "the unknown-variable rule refuses it.",
        source="""fn f() -> Number {
  fail 1
  return 1
}
""",
        outcome="refused",
        refused_at=837,
    ),
    Blocked(
        1453,
        "Step  has unknown operator ",
        "every operator the parser builds is one the checker knows; a symbol "
        "it does not build is a lexer or parse error.",
        source="""fn f(n: Number) -> Bool {
  return n @ 2
}
""",
        outcome="parse",
        phrase="Unexpected character",
    ),
    Blocked(
        1539,
        "Step  uses unknown function ",
        "the call check that runs before typing names a step's missing "
        "function, so the typed walk never reaches this one; the suite's own "
        "program for it is refused by that earlier rule.",
        case="step_unknown_function.kos",
        outcome="refused",
        refused_at=1818,
    ),
    Blocked(
        1553,
        "Step  contains an unsupported expression",
        "the fall-through covers an expression class the checker does not type; "
        "`ChoiceExpr` is the only one, and no parser path builds it. The test "
        "after this table checks both halves of that.",
    ),
    Blocked(
        1567,
        "Step  argument needs a name; write name: value",
        "the parser refuses an unnamed argument beside a named one before a "
        "call reaches the checker, so `_check_arguments` never sees one.",
        source=FUNCTION_MIXED,
        outcome="parse",
        phrase="needs a name; write name: value",
    ),
    Blocked(
        1577,
        "Step  argument needs a name; write name: value",
        "the tool step's argument rule is behind the same parser refusal as the "
        "function's.",
        source=TOOL_MIXED,
        outcome="parse",
        phrase="needs a name; write name: value",
    ),
    Blocked(
        1711,
        "Step  cannot verify: a match step makes ",
        "a verify needs one call to check, and a match step's cases are the "
        "only steps with branches; the one-line form returns the match step "
        "before it reads `verify`, so no step has both.",
        source="""record Q { text: Text }
record A { text: Text }

model w { input: Q output: A }

fn short(a: A) -> Bool {
  return a.text != ""
}

workflow main(q: Q) -> A {
  r = match q.text { case "a" { use_model w(q.text) } case _ { use_model w(q.text) } } verify short
}
""",
        outcome="parse",
        phrase="Unexpected workflow item 'verify'",
    ),
    Blocked(
        1828,
        "Step  uses unknown agent ",
        "the call check that runs before typing names a missing agent first.",
        case="step_unknown_agent.kos",
        outcome="refused",
        refused_at=2142,
    ),
    Blocked(
        1852,
        "Step  uses unknown model ",
        "the call check that runs before typing names a missing model first.",
        case="step_unknown_model.kos",
        outcome="refused",
        refused_at=2146,
    ),
    Blocked(
        1864,
        "Step  uses unknown tool ",
        "the call check that runs before typing names a missing tool first.",
        case="step_unknown_tool.kos",
        outcome="refused",
        refused_at=2138,
    ),
    Blocked(
        2156,
        "Unknown workflow ",
        "the call check that runs before the graph walk refuses a call to a "
        "name that is not a workflow, naming it as one.",
        case="workflow_unknown_call.kos",
        outcome="refused",
        refused_at=2157,
    ),
    Blocked(
        2229,
        "Unlowered thinking steps: use lower_thinking(program)",
        "`load_program` lowers thinking steps before it checks, so a source "
        "never presents an unlowered program. Only a caller holding a parsed "
        "program can, and the suite is made of sources.",
        source="""record T { text: Text }
model assistant
workflow main(t: T) -> Summary {
  s = summarize t.text
}
""",
        outcome="accepted",
    ),
    Blocked(
        2323,
        "Unlowered nested functions: use lower_nested_functions(program)",
        "`load_program` hoists nested functions before it checks, so a source "
        "never presents one.",
        source="""record Q { text: Text }

fn outer(q: Q) -> Q {
  fn inner(x: Q) -> Q { return x }
  return inner(x: q)
}

workflow main(q: Q) -> Q {
  r = outer(q)
}
""",
        outcome="accepted",
    ),
    Blocked(
        2327,
        "Unresolved imports: use load_program(path)",
        "`load_program` resolves imports before it checks, so a source never "
        "presents one.",
        source="""record Q { text: Text }

import "other.kos"

workflow main(q: Q) -> Q {
  r = q
}
""",
        files=(("other.kos", "record Side { text: Text }\n"),),
        outcome="accepted",
    ),
    Blocked(
        2442,
        "Swarm  requires at least one agent",
        "the parser refuses a swarm with an empty agents list first, in its own words.",
        source="""record Msg { text: Text }

agent a { can: [] }

workflow discuss(m: Msg) -> Msg {
  r = m
}

workflow main(m: Msg) -> Msg {
  r = call discuss(m)
}

swarm crew {
  agents: []
  workflow: discuss
  require approval
}
""",
        outcome="parse",
        phrase="needs at least one agent",
    ),
    Blocked(
        2455,
        "Swarm  must require human approval",
        "the parser refuses a swarm without `require approval` first, in its "
        "own words.",
        source="""record Msg { text: Text }

agent a { can: [] }

workflow discuss(m: Msg) -> Msg {
  r = m
}

workflow main(m: Msg) -> Msg {
  r = call discuss(m)
}

swarm crew {
  agents: [a]
  workflow: discuss
}
""",
        outcome="parse",
        phrase="must declare `require approval`",
    ),
    Blocked(
        2475,
        "Unknown workflow ",
        "the graph walk only meets a call the earlier call check has allowed; a "
        "call to a name that is not a workflow is named there first.",
        case="workflow_unknown_call.kos",
        outcome="refused",
        refused_at=2157,
    ),
    Blocked(
        2485,
        "Workflow call depth exceeds 32",
        "the walk refuses on the 33rd call that is already open, so the height "
        "it computes on the way back up can never be the first refusal.",
        case="workflow_call_depth.kos",
        outcome="refused",
        refused_at=2477,
    ),
    Blocked(
        2498,
        "Function values are not allowed in external record schemas",
        "a record field holding a function type is refused by the module's "
        "unknown-name check, which reads the type as an undefined name.",
        source="""record Msg { text: Text }

record R { f: fn(m: Msg) -> Text }

workflow main(m: Msg) -> Msg {
  r = m
}
""",
        outcome="module",
    ),
    Blocked(
        2547,
        "Recursive function call involving  requires recurse limits",
        "the cycle guard fires on the first function of the cycle, so the sweep "
        "for a member without a limit after it is never reached.",
        source="""record Msg { text: Text }

fn a(m: Msg) -> Msg {
  return b(m)
}

fn b(m: Msg) -> Msg {
  return a(m)
}

workflow main(m: Msg) -> Msg {
  r = a(m)
}
""",
        outcome="refused",
        refused_at=2536,
    ),
    Blocked(
        2563,
        "Function call depth exceeds 32",
        "the walk refuses when the 33rd function is already open, before the "
        "height it computes on the way back up can be too large.",
        case="function_call_depth.kos",
        outcome="refused",
        refused_at=2556,
    ),
    Blocked(
        2575,
        "Recursion limit must be an integer from 1 to 128",
        "the parser refuses a limit outside 1 to 128 first, in its own words.",
        source="""record Msg { text: Text }

fn a(m: Msg) -> Msg recurse 0 {
  return a(m)
}

workflow main(m: Msg) -> Msg {
  r = a(m)
}
""",
        outcome="parse",
        phrase="Recursion limit must be an integer from 1 to 128",
    ),
)


def program(entry: Blocked) -> Path | None:
    """The entry's program: a case the suite holds, or one written for it."""

    return REFUSED / entry.case if entry.case else None


def failure(entry: Blocked) -> BaseException | None:
    """What the loader does with the entry's program, or None if it loads."""

    held = program(entry)
    if held is not None:
        assert held.is_file(), f"{held.name} is no longer in conformance/refused"
        try:
            load_program(held)
        except (CheckError, ValueError) as exc:
            return exc
        return None
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "main.kos").write_text(entry.source, encoding="utf-8")
        for name, text in entry.files:
            (root / name).write_text(text, encoding="utf-8")
        try:
            load_program(root / "main.kos")
        except (CheckError, ValueError) as exc:
            return exc
    return None


def test_the_table_names_exactly_the_rules_still_uncovered() -> None:
    report = measure()
    named = {entry.line for entry in BLOCKED}
    left = set(report.uncovered)
    assert named == left, (
        f"the blocked table names {len(named)} rules and {len(left)} are "
        f"uncovered. Only in the table: {sorted(named - left)} (a rule is now "
        f"reached, so remove its entry and raise FLOOR if a case was added). "
        f"Only uncovered: {sorted(left - named)} (a rule lost the check that "
        f"held it back: write the entry, or the case it now allows)."
    )


def test_each_entry_has_exactly_one_program() -> None:
    for entry in BLOCKED:
        where = f"checker.py:{entry.line}"
        given = [field for field in (entry.source, entry.case) if field]
        assert len(given) <= 1, f"{where} gives both a source and a case"
        if entry.outcome:
            assert given, f"{where} claims an outcome but has no program"


def test_each_entry_still_names_the_rule_it_is_for() -> None:
    rules = rule_sites()
    for entry in BLOCKED:
        where = f"checker.py:{entry.line}"
        assert entry.line in rules, f"{where} is no longer a rule"
        assert rules[entry.line].startswith(entry.says), (
            f"{where} now says {rules[entry.line]!r}, not {entry.says!r}: the "
            "entry is about a different rule."
        )


def test_each_reason_still_holds() -> None:
    for entry in BLOCKED:
        where = f"checker.py:{entry.line}"
        if not entry.outcome:
            continue
        happened = failure(entry)
        if entry.outcome == "accepted":
            assert happened is None, (
                f"{where} was expected to load the probe, and instead it was "
                f"refused: {happened}"
            )
        elif entry.outcome == "parse":
            assert isinstance(happened, ValueError) and not isinstance(
                happened, CheckError
            ), (
                f"{where} is held back by the parser, but the probe was not a "
                f"parse error: {happened!r}"
            )
            assert entry.phrase in str(happened), (
                f"{where} is held back by the parser saying {entry.phrase!r}; "
                f"it said {str(happened).splitlines()[0]!r}"
            )
        elif entry.outcome == "module":
            assert isinstance(happened, CheckError), (
                f"{where} is held back by the module's unknown-name check, but "
                f"the probe was not refused by it: {happened!r}"
            )
            assert _raised_on(happened) is None, (
                f"{where} is held back by the module, but the probe reached "
                f"checker.py:{_raised_on(happened)} instead."
            )
        elif entry.outcome == "refused":
            assert isinstance(happened, CheckError), (
                f"{where} is held back by another checker rule, but the probe "
                f"was not refused by one: {happened!r}"
            )
            assert _raised_on(happened) == entry.refused_at, (
                f"{where} is held back by checker.py:{entry.refused_at}, but "
                f"the probe was refused at checker.py:{_raised_on(happened)}."
            )
        else:  # pragma: no cover - a typo in the table
            raise AssertionError(f"{where} has an unknown outcome {entry.outcome!r}")


def test_the_untyped_fallthrough_is_a_node_no_parser_builds() -> None:
    """`contains an unsupported expression` is for a class nothing constructs.

    Every expression class `kosika.ast` unions is handled by `_expression_type`
    except `ChoiceExpr`, and no source builds a `ChoiceExpr`: a constructed
    choice value is parsed as a record literal with the choice's name, so the
    fall-through at the end of the typing function cannot be reached by a
    program.
    """

    import ast as py_ast

    from kosika import checker

    def tree(path: Path) -> py_ast.Module:
        return py_ast.parse(path.read_text(encoding="utf-8"))

    ast_tree = tree(Path(checker.__file__).with_name("ast.py"))
    union = next(
        node.value
        for node in ast_tree.body
        if isinstance(node, py_ast.Assign)
        and getattr(node.targets[0], "id", "") == "Expression"
    )

    def names(node: py_ast.AST) -> set[str]:
        if isinstance(node, py_ast.BinOp):
            return names(node.left) | names(node.right)
        if isinstance(node, py_ast.Tuple):
            found: set[str] = set()
            for item in node.elts:
                found |= names(item)
            return found
        if isinstance(node, py_ast.Name):
            return {node.id}
        return set()

    handled: set[str] = set()
    for node in py_ast.walk(tree(Path(checker.__file__))):
        if isinstance(node, py_ast.FunctionDef) and node.name == "_expression_type":
            for inner in py_ast.walk(node):
                if (
                    isinstance(inner, py_ast.Call)
                    and getattr(inner.func, "id", "") == "isinstance"
                    and len(inner.args) > 1
                ):
                    handled |= names(inner.args[1])

    untyped = names(union) - handled
    assert untyped == {"ChoiceExpr"}, (
        f"`_expression_type` no longer handles {sorted(untyped, reverse=True)}; "
        "an expression the checker cannot type would reach the fall-through "
        "marked unsupported, and a source can now build it."
    )
    built = [
        path.name
        for path in sorted(Path(checker.__file__).parent.glob("*.py"))
        if "ChoiceExpr(" in path.read_text(encoding="utf-8") and path.name != "ast.py"
    ]
    assert not built, (
        f"{built} construct a ChoiceExpr, so the one untyped expression class "
        "can now come from a source, and the unsupported-expression rule is "
        "reachable."
    )
