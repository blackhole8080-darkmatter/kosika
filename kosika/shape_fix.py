"""Mend the shape mistakes small models make most often, before checking.

A 3B model on a laptop writes Kosika as if it were Python or Rust: it ends a
workflow with `return`, or writes `let`, `var`, `for` and `if` straight into
a workflow, where only steps belong. These are not misunderstandings of the
task. The program means the right thing in the wrong place. Kosika can move
it into the right place exactly, without asking a model again:

* `return-step`: a workflow's last `return X` becomes the step `answer = X`.
  If X is the step just above it, the line is dropped.
* `lift-to-fn`: a workflow that does plain computing with `let`, `var`, `for`,
  `if`, `while` or `return` (and no model, tool, agent or step of its own) has
  its body moved into a new `fn NAME_work(...)`, where all of those belong.
  The workflow becomes one step that calls it. A `fn` written inside the
  workflow moves to the top level, and a bare `name = ...` in the new fn
  becomes `var name = ...`.

`mend` only rewrites text. Callers keep the mended program only when Kosika's
own checker likes it better than the original (see `kosika.spec_benchmark`),
so a wrong guess here costs nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_IMPERATIVE = re.compile(r"^\s*(let|var|for|if|while|return|fn)\b")
_NOT_PLAIN = re.compile(r"\b(ask|use_model|agent|tool|parallel|step|execute|classify|extract|summarize|decide|approve)\b")
_WORKFLOW = re.compile(
    r"\s*workflow\s+(\w+)\s*\(([^)]*)\)\s*->\s*([\w\[\]?]+)\s*\{"
)


@dataclass(frozen=True)
class Mended:
    source: str
    fixes: tuple[str, ...]


def _items(text: str) -> list[str]:
    """Split text into top-level items by brace depth (strings ignored)."""

    items: list[str] = []
    current: list[str] = []
    depth = 0
    for line in text.split("\n"):
        if depth == 0 and not current and not line.strip():
            continue
        current.append(line)
        depth += _depth_change(line)
        if depth <= 0 and ("{" not in "".join(current) or "}" in line):
            items.append("\n".join(current))
            current, depth = [], 0
    if current:
        items.append("\n".join(current))
    return items


def _depth_change(line: str) -> int:
    code = re.sub(r'"([^"\\]|\\.)*"', '""', line.split("//")[0])
    return code.count("{") - code.count("}")


def _names(params: str) -> list[str]:
    return [p.split(":")[0].strip() for p in params.split(",") if ":" in p]


def _return_step(body_lines: list[str]) -> tuple[list[str], bool]:
    depth, last, changed, out = 0, None, False, []
    for line in body_lines:
        stripped = line.strip()
        if depth == 0:
            assigned = re.match(r"(\w+)\s*(:\s*[\w\[\]?]+\s*)?=(?!=)", stripped)
            if assigned:
                last = assigned.group(1)
            returned = re.match(r"return\s+(.+)$", stripped)
            if returned:
                changed = True
                if returned.group(1).strip() == last:
                    continue
                line = line.replace("return ", "answer = ", 1)
        depth += _depth_change(line)
        out.append(line)
    return out, changed


def _lift(name: str, params: str, ret: str, body: str) -> tuple[list[str], str]:
    hoisted: list[str] = []
    kept: list[str] = []
    for item in _items(body):
        if re.match(r"\s*fn\s", item):
            hoisted.append(re.sub(r"(?m)^(  |\t)", "", item, count=0))
        else:
            kept.append(item)
    declared = set(_names(params))
    lines: list[str] = []
    depth = 0
    for line in "\n".join(kept).split("\n"):
        stripped = line.strip()
        bare = re.match(r"(\s*)(\w+)\s*=(?!=)\s*(.*)$", line)
        if (
            bare
            and depth == 0
            and bare.group(2) not in declared
            and not stripped.startswith(("let ", "var "))
        ):
            line = f"{bare.group(1)}var {bare.group(2)} = {bare.group(3)}"
            declared.add(bare.group(2))
        named = re.match(r"\s*(?:let|var)\s+(\w+)", line)
        if named:
            declared.add(named.group(1))
        depth += _depth_change(line)
        lines.append(line)
    if not any(re.match(r"\s*return\b", line) for line in lines):
        for line in reversed(lines):
            if line.strip():
                last = re.match(
                    r"\s*(?:let|var)?\s*(\w+)\s*(?::\s*[\w\[\]?]+\s*)?=(?!=)", line
                )
                if last:
                    lines.append(f"  return {last.group(1)}")
                break
    work = f"fn {name}_work({params}) -> {ret} {{\n" + "\n".join(lines) + "\n}"
    args = ", ".join(f"{n}: {n}" for n in _names(params))
    workflow = f"workflow {name}({params}) -> {ret} {{\n  answer = {name}_work({args})\n}}"
    return hoisted + [work], workflow


def mend(source: str) -> Mended:
    """Move misplaced code into the shape Kosika needs. Never runs anything."""

    fixes: list[str] = []
    before: list[str] = []
    after: list[str] = []
    for item in _items(source):
        found = _WORKFLOW.match(item)
        if not found:
            after.append(item)
            continue
        name, params, ret = found.groups()
        close = item.rstrip().rfind("}")
        body = item[found.end() : close]
        lines = body.split("\n")
        plain = not _NOT_PLAIN.search(body)
        lift = plain and any(
            _IMPERATIVE.match(line)
            and not re.match(r"\s*return\b", line)
            for line in lines
        )
        if lift:
            hoisted, workflow = _lift(name, params, ret, body)
            before.extend(hoisted)
            after.append(workflow)
            fixes.append(f"lift-to-fn:{name}")
            continue
        lines, changed = _return_step(lines)
        if changed:
            fixes.append(f"return-step:{name}")
            item = item[: found.end()] + "\n".join(lines) + item[close:]
        after.append(item)
    if not fixes:
        return Mended(source, ())
    return Mended("\n\n".join(before + after).rstrip() + "\n", tuple(fixes))
