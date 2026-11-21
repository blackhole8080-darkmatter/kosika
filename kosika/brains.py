"""Kosika brains: the one skill orchestrator.

This module used to hold a second, thinner registry beside
`skills_framework.SkillRegistry`. It no longer does: a brain is a thin facade
on that single registry, so a skill registered here is routable there, and
`brain_skills` joins the same bus.

Maths sits *on top of* the foundational kosika-maths substrate: the brain
decides when and how to use maths (graphs, memory, paths) to solve programs,
render designs, and reason. Networks provide cross-device manifests the brain
can attach to.

    brain = build_default_brain()
    brain.invoke("maths", {"inputs": {"input": {}}})        # a direct call
    brain.route(SkillMessage("agent", "maths", "call"))     # over the bus
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .skills_framework import (
    Skill,
    SkillKind,
    SkillMessage,
    SkillOutput,
    SkillParameter,
    SkillRegistry,
    SkillStatus,
)


def _message_parameters() -> List[SkillParameter]:
    """What every handler takes: the bus message's type and its payload."""
    return [
        SkillParameter("type", "Text", description="the message type"),
        SkillParameter(
            "payload", "Record", required=False, description="the message body"
        ),
    ]


@dataclass
class BrainSkill:
    """A capability as a plain callable: kept so older callers still work.

    A `Skill` is what the registry routes to; this is the shorthand for one
    whose handler takes a payload and nothing else, and `to_skill()` bridges
    the two rather than keeping a second registry alive.
    """

    name: str
    description: str
    run: Callable[[dict[str, Any]], dict[str, Any]]
    kind: SkillKind = SkillKind.TOOL
    tags: List[str] = field(default_factory=list)

    def to_skill(self) -> Skill:
        def handle(type: str, payload: Optional[Dict[str, Any]] = None) -> Any:
            return self.run(payload or {})

        return Skill(
            id=self.name,
            name=self.name.title(),
            kind=self.kind,
            description=self.description,
            parameters=_message_parameters(),
            output=SkillOutput("Record"),
            implementation=handle,
            status=SkillStatus.VALIDATED,
            tags=list(self.tags),
        )


def _as_skill(skill: "Skill | BrainSkill") -> Skill:
    return skill if isinstance(skill, Skill) else skill.to_skill()


@dataclass
class Brain:
    """One memory, one registry. Every capability lives in `registry`."""

    memory: dict[str, Any] = field(default_factory=dict)
    registry: SkillRegistry = field(default_factory=SkillRegistry)

    def register(self, skill: "Skill | BrainSkill") -> str:
        """Load a capability onto the shared bus; returns its id."""
        return self.registry.load_skill(_as_skill(skill))

    @property
    def skills(self) -> dict[str, Skill]:
        """The registered capabilities, keyed by id (the old name-keyed view)."""
        return self.registry.skills

    def remember(self, key: str, value: Any) -> None:
        self.memory[key] = value

    def recall(self, key: str) -> Any:
        return self.memory.get(key)

    def route(self, msg: SkillMessage) -> SkillMessage:
        """Send a message to another skill; composition goes through here."""
        return self.registry.route(msg)

    def tick_all(self, dt: float) -> dict[str, Any]:
        return self.registry.tick_all(dt)

    def capabilities(self):
        """Every skill this brain holds, in the one shape a listing reads."""
        from .capabilities import CapabilityRegistry, from_skill

        found = CapabilityRegistry()
        for skill in self.registry.skills.values():
            found.add(from_skill(skill))
        return found

    def invoke(
        self, skill_name: str, payload: dict[str, Any] | None = None
    ) -> Any:
        """Call a skill directly, raising as its handler does. A caller that
        wants an error reply instead of an exception uses `route`."""
        skill = self.registry.get(skill_name)
        if skill is None:
            raise KeyError(f"unknown skill: {skill_name}")
        return skill.execute({"type": "call", "payload": payload or {}})


def make_maths_skill() -> Skill:
    def handle(
        type: str, payload: Optional[Dict[str, Any]] = None
    ) -> dict[str, Any]:
        payload = payload or {}
        from kosika.checker import check
        from kosika.parser import parse
        from kosika.runtime import run as kos_run

        src = payload.get("source")
        if not src:
            src = """
record Node { id: Text label: Text kind: Text }
record Edge { from: Text to: Text rel: Text }
record Graph { nodes: Node[] edges: Edge[] }
fn graph() -> Graph { return { nodes: [], edges: [] } }
fn add_node(g: Graph, id: Text, kind: Text, label: Text) -> Graph {
  for n in g.nodes { if n.id == id { return g } }
  return { nodes: g.nodes.concat([{id: id, label: label, kind: kind}]), edges: g.edges }
}
fn add_edge(g: Graph, from: Text, to: Text, rel: Text) -> Graph {
  return { nodes: g.nodes, edges: g.edges.concat([{from: from, to: to, rel: rel}]) }
}
fn node_count(g: Graph) -> Number { return g.nodes.length() }
fn path(g: Graph, start: Text, goal: Text) -> Text[] {
  if start == goal { return [start] }
  var visited: Text[] = [start]
  var frontier: Text[] = [start]
  var parent: Text{} = {}
  var found = false
  while frontier.length() > 0 and not found {
    let cur: Text = frontier[0]
    frontier = frontier.slice(1, frontier.length())
    if cur == goal { found = true }
    else {
      for e in g.edges {
        if e.from == cur {
          if not visited.contains(e.to) {
            visited = visited.append(e.to)
            parent = parent.set(e.to, cur)
            frontier = frontier.append(e.to)
          }
        }
      }
    }
  }
  if not visited.contains(goal) { return [] }
  var out: Text[] = [goal]
  var cur: Text = goal
  while cur != start {
    cur = parent.get(cur).or(start)
    out = [cur].concat(out)
  }
  return out
}
record In { }
record Out { n: Number p: Text[] }
fn build() -> Out {
  let g = add_edge(add_node(add_node(graph(), "a", "concept", "a"), "b", "concept", "b"), "a", "b", "r")
  return { n: node_count(g), p: path(g, "a", "b") }
}
workflow main(input: In) -> Out { out = build() }
"""
        program = parse(src)
        check(program)
        inputs = payload.get("inputs", {"input": {}})
        result = kos_run(program, "main", None, inputs=inputs)
        return {"maths_result": result}

    return Skill(
        id="maths",
        name="Maths",
        kind=SkillKind.ALGORITHM,
        description="Foundational maths (graphs, memory, paths) as a skill.",
        parameters=_message_parameters(),
        output=SkillOutput("Record"),
        implementation=handle,
        status=SkillStatus.VALIDATED,
        tags=["maths", "graphs", "paths"],
    )


def make_network_skill() -> Skill:
    def handle(
        type: str, payload: Optional[Dict[str, Any]] = None
    ) -> dict[str, Any]:
        payload = payload or {}
        from kosika.network import network_to_dict, new_network_manifest, render_network

        net_id = payload.get("network_id", "kosika-brain-net")
        name = payload.get("name", "Kosika Brain Network")
        manifest = new_network_manifest(net_id, name)
        return {
            "network": network_to_dict(manifest),
            "rendered": render_network(manifest, "text"),
        }

    return Skill(
        id="networks",
        name="Networks",
        kind=SkillKind.COMMUNICATION,
        description="Cross-device network manifests the brain can attach to.",
        parameters=_message_parameters(),
        output=SkillOutput("Record"),
        implementation=handle,
        status=SkillStatus.VALIDATED,
        tags=["networks", "sync"],
    )


def build_default_brain() -> Brain:
    brain = Brain()
    brain.register(make_maths_skill())
    brain.register(make_network_skill())
    return brain
