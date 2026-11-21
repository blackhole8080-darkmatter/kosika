"""One shape for every capability Kosika can reach.

A program reaches a thing in four ways, and each grew its own record of what
that thing is:

    a skill        kosika/skills_framework.py    Skill
    a system tool  kosika/ast.py                 ToolDecl
    an MCP tool    kosika/ast.py + mcp_tools.py  ToolDecl + the server's offer
    a component    kosika/components.py          ComponentContract

Four shapes is four places to change to add an engine, four spellings of "what
does this need", and no single answer to "what can this brain do?".

This module is that single answer, and nothing else: a `Capability`, four
adapters that read the existing shapes without changing them, and a registry
that lists them. Nothing here executes anything, and no authority moves: the
modules that already enforce access keep enforcing it.

    registry = CapabilityRegistry()
    for skill in brain.registry.skills.values():
        registry.add(from_skill(skill))
    registry.get("maths")            # one row, whatever it came from

`access` is the field worth reading. A granted tool always declares one of
`observe`, `analyze`, `prepare` or `execute`, and the host enforces it. A skill
declares none: it is Python in this process, reaching nothing the host grants,
so claiming a level for it would claim an authority it does not have. `None`
is the honest answer, and it keeps the distinction the language rests on
visible in one table.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

#: The levels a granted tool may declare, least to most authority.
ACCESS_LEVELS: Tuple[str, ...] = ("observe", "analyze", "prepare", "execute")

#: The families a capability may belong to.
KINDS: Tuple[str, ...] = ("skill", "system-tool", "mcp-tool", "component")


class CapabilityError(ValueError):
    """A capability cannot be described as one of the four shapes."""


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _strings(values: Any) -> Tuple[str, ...]:
    return () if not values else tuple(_text(value) for value in values)


def _access(value: Any, where: str) -> Optional[str]:
    """A declared access level, or None when the shape declares none."""

    if value is None or _text(value) == "":
        return None
    text = _text(value)
    if text not in ACCESS_LEVELS:
        raise CapabilityError(
            f"{where} declares access {text!r}, which is not one of "
            f"{', '.join(ACCESS_LEVELS)}"
        )
    return text


@dataclass(frozen=True)
class Capability:
    """What one reachable thing is, in the only shape Kosika lists.

    `access` is None for a capability that declares no authority, which is
    every in-process skill and nothing a host grants.
    """

    name: str
    kind: str
    description: str = ""
    access: Optional[str] = None
    source: str = ""
    input: Optional[str] = None
    output: Optional[str] = None
    effects: Tuple[str, ...] = ()
    errors: Tuple[str, ...] = ()
    version: str = ""

    def __post_init__(self) -> None:
        if not _text(self.name):
            raise CapabilityError("a capability needs a name")
        if self.kind not in KINDS:
            raise CapabilityError(
                f"capability {self.name!r} has kind {self.kind!r}, which is not "
                f"one of {', '.join(KINDS)}"
            )
        _access(self.access, f"capability {self.name!r}")

    def as_dict(self) -> Dict[str, Any]:
        """The shape as plain JSON values, for a listing or a manifest."""

        return {
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "access": self.access,
            "source": self.source,
            "input": self.input,
            "output": self.output,
            "effects": list(self.effects),
            "errors": list(self.errors),
            "version": self.version,
        }


def from_skill(skill: Any) -> Capability:
    """A `skills_framework.Skill` as a capability.

    It declares no access level: a skill is in-process and reaches nothing a
    host grants. Whether it reads or writes Kosika's own graph is the skill's
    business, not an authority the host enforces.
    """

    name = _text(getattr(skill, "id", "")) or _text(getattr(skill, "name", ""))
    output = getattr(skill, "output", None)
    return Capability(
        name=name,
        kind="skill",
        description=_text(getattr(skill, "description", "")),
        source=name,
        output=_text(getattr(output, "type", "")) or None,
        version=_text(getattr(skill, "version", "")),
    )


def from_tool(tool: Any, *, description: str = "") -> Capability:
    """A `ToolDecl` whose source is a system kind (files, shell, db, ...)."""

    source = _text(getattr(tool, "source", ""))
    operation = _text(getattr(tool, "operation", ""))
    name = _text(getattr(tool, "name", ""))
    # A parsed declaration carries `system:files`; the kind is what it names,
    # and the prefix is already visible in `source`.
    kind = source.partition(":")[2] or source
    label = description or (f"{kind}:{operation}" if kind else "")
    return Capability(
        name=name,
        kind="system-tool",
        description=label,
        access=_access(getattr(tool, "access", None), f"tool {name!r}"),
        source=source,
        input=_text(getattr(tool, "input", "")) or None,
        output=_text(getattr(tool, "output", "")) or None,
    )


def from_mcp(
    tool: Any,
    offered: Optional[Mapping[str, Any]] = None,
    *,
    server: Optional[str] = None,
) -> Capability:
    """A `ToolDecl` bound to a granted MCP server, plus what the server says.

    A declaration that claims to only look at a tool the server does not mark
    read-only is refused here, as it is at call time, so a listing never shows
    an access level the call would not honour.

    `offered` is None when the server is not granted: nothing about it is known
    beyond the declaration, so the declaration is reported as it stands and the
    read-only check is not made, because there is nothing to check against.
    """

    offered = offered or {}
    name = _text(getattr(tool, "name", ""))
    where = f"MCP tool {name!r}"
    declared = _access(getattr(tool, "access", None), where)
    if (
        offered
        and declared is not None
        and declared != "execute"
        and not bool(offered.get("read_only", False))
    ):
        raise CapabilityError(
            f"{where} is declared access: {declared}, but MCP server "
            f"{_text(getattr(tool, 'source', ''))!r} does not mark "
            f"{_text(getattr(tool, 'operation', ''))!r} as read-only"
        )
    return Capability(
        name=name,
        kind="mcp-tool",
        description=_text(offered.get("description", ""))
        or _text(offered.get("name", "")),
        access=declared,
        source=_text(server or getattr(tool, "source", "")),
        input=_text(getattr(tool, "input", "")) or None,
        output=_text(getattr(tool, "output", "")) or None,
    )


def _component_parts(contract: Any) -> Dict[str, Any]:
    """A `ComponentContract` or the contract JSON, read the same way."""

    if isinstance(contract, Mapping):
        tool = contract.get("tool") or {}
        errors = contract.get("errors") or ()
        return {
            "name": _text(tool.get("name") if isinstance(tool, Mapping) else ""),
            "id": _text(contract.get("id")),
            "version": _text(contract.get("version")),
            "access": contract.get("access"),
            "effects": contract.get("effects") or (),
            "errors": [
                error.get("code") if isinstance(error, Mapping) else error
                for error in errors
            ],
        }
    return {
        "name": _text(getattr(contract, "tool_name", "")),
        "id": _text(getattr(contract, "component_id", "")),
        "version": _text(getattr(contract, "version", "")),
        "access": getattr(contract, "access", None),
        "effects": getattr(contract, "effects", ()) or (),
        "errors": [
            getattr(error, "code", error)
            for error in (getattr(contract, "errors", ()) or ())
        ],
    }


def from_component(contract: Any) -> Capability:
    """A pinned `kosika.component/v1` contract, as an object or as its JSON."""

    parts = _component_parts(contract)
    return Capability(
        name=parts["name"],
        kind="component",
        description=f"Component {parts['id']}" if parts["id"] else "",
        access=_access(parts["access"], f"component {parts['name']!r}"),
        source=parts["id"],
        input="object",
        output="object",
        effects=_strings(parts["effects"]),
        errors=_strings(parts["errors"]),
        version=parts["version"],
    )


@dataclass
class CapabilityRegistry:
    """Every capability a brain or a program can name, in one table."""

    _items: Dict[str, Capability] = field(default_factory=dict, repr=False)

    def add(self, capability: Capability) -> Capability:
        existing = self._items.get(capability.name)
        if existing is not None and existing != capability:
            raise CapabilityError(
                f"two capabilities are both named {capability.name!r}: "
                f"a {existing.kind} from {existing.source or 'nowhere'} and "
                f"a {capability.kind} from {capability.source or 'nowhere'}"
            )
        self._items[capability.name] = capability
        return capability

    def extend(self, capabilities: Iterable[Capability]) -> None:
        for capability in capabilities:
            self.add(capability)

    def get(self, name: str) -> Optional[Capability]:
        return self._items.get(name)

    def all(self) -> List[Capability]:
        return [self._items[name] for name in sorted(self._items)]

    def by_kind(self, kind: str) -> List[Capability]:
        return [capability for capability in self.all() if capability.kind == kind]

    def names(self) -> List[str]:
        return sorted(self._items)

    def describe(self) -> List[Dict[str, Any]]:
        return [capability.as_dict() for capability in self.all()]

    def table(self) -> List[str]:
        """The registry as aligned lines: a header, then one per capability."""

        rows = [("NAME", "KIND", "ACCESS", "IN -> OUT", "SOURCE")]
        for capability in self.all():
            rows.append(
                (
                    capability.name,
                    capability.kind,
                    capability.access or "-",
                    f"{capability.input or '-'} -> {capability.output or '-'}",
                    capability.source or "-",
                )
            )
        widths = [max(len(row[column]) for row in rows) for column in range(5)]
        return [
            "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
            for row in rows
        ]

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, name: object) -> bool:
        return name in self._items

    def __iter__(self):
        return iter(self.all())
