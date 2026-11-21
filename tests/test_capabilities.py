"""One capability shape: four adapters, one registry, no change in authority."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kosika.ast import ToolDecl
from kosika.brains import build_default_brain
from kosika.capabilities import (
    ACCESS_LEVELS,
    Capability,
    CapabilityError,
    CapabilityRegistry,
    from_component,
    from_mcp,
    from_skill,
    from_tool,
)

PYTHON_COMPONENT = {
    "schema": "kosika.component/v1",
    "id": "example.uppercase-python",
    "version": "1.0.0",
    "tool": {"name": "uppercase", "operation": "uppercase"},
    "implementation": {
        "artifact": "uppercase.py",
        "sha256": "0" * 64,
        "protocol": "json-stdio/v1",
    },
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "outputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "access": "analyze",
    "effects": ["cpu:compute"],
    "capabilities": [],
    "errors": [{"code": "input:invalid", "retryable": False}],
}


def _tool(**overrides):
    fields = {
        "name": "save_note",
        "source": "files",
        "operation": "write",
        "access": "execute",
        "output": "FileWritten",
        "input": "FileWrite",
    }
    fields.update(overrides)
    return ToolDecl(**fields)


def _offered(**overrides):
    fields = {"name": "save_note", "description": "Write a note.", "read_only": False}
    fields.update(overrides)
    return fields


class ShapeTests(unittest.TestCase):
    def test_a_skill_declares_no_access_because_it_holds_none(self):
        capability = from_skill(build_default_brain().skills["maths"])
        self.assertEqual(capability.kind, "skill")
        self.assertEqual(capability.name, "maths")
        self.assertEqual(capability.source, "maths")
        self.assertIsNone(capability.access)
        self.assertIsNone(capability.output)

    def test_a_system_tool_keeps_its_declared_authority(self):
        capability = from_tool(_tool())
        self.assertEqual(capability.kind, "system-tool")
        self.assertEqual(capability.access, "execute")
        self.assertEqual(capability.source, "files")
        self.assertEqual(
            (capability.input, capability.output), ("FileWrite", "FileWritten")
        )

    def test_a_tool_with_no_input_has_no_input_shape(self):
        capability = from_tool(_tool(input=None))
        self.assertIsNone(capability.input)

    def test_a_component_keeps_its_effects_and_errors(self):
        capability = from_component(PYTHON_COMPONENT)
        self.assertEqual(capability.kind, "component")
        self.assertEqual(capability.name, "uppercase")
        self.assertEqual(capability.access, "analyze")
        self.assertEqual(capability.effects, ("cpu:compute",))
        self.assertEqual(capability.errors, ("input:invalid",))
        self.assertEqual(capability.version, "1.0.0")
        self.assertEqual(capability.source, "example.uppercase-python")

    def test_a_skill_or_a_component_names_no_placeholder_shape(self):
        # `Record` and `object` used to stand in here; neither is a name a
        # reader could look up, so both cells are empty instead.
        for capability in (
            from_skill(build_default_brain().skills["maths"]),
            from_component(PYTHON_COMPONENT),
        ):
            self.assertIsNone(capability.input, capability.name)
            self.assertIsNone(capability.output, capability.name)

    def test_an_mcp_tool_takes_the_servers_words(self):
        capability = from_mcp(
            _tool(
                name="search",
                source="notes",
                operation="search",
                access="observe",
                input="SearchIn",
                output="SearchOut",
            ),
            _offered(name="search", description="Search the notes.", read_only=True),
        )
        self.assertEqual(capability.kind, "mcp-tool")
        self.assertEqual(capability.access, "observe")
        self.assertEqual(capability.description, "Search the notes.")
        self.assertEqual(capability.source, "notes")

    def test_a_write_tool_cannot_claim_to_only_look(self):
        with self.assertRaises(CapabilityError):
            from_mcp(
                _tool(
                    name="write",
                    source="notes",
                    operation="write",
                    access="observe",
                    output="Out",
                    input=None,
                ),
                _offered(name="write", description="", read_only=False),
            )

    def test_an_unknown_access_level_is_refused_at_both_edges(self):
        with self.assertRaises(CapabilityError):
            from_tool(_tool(access="admin"))
        with self.assertRaises(CapabilityError):
            Capability(name="x", kind="skill", access="admin")

    def test_an_unknown_kind_and_a_blank_name_are_refused(self):
        with self.assertRaises(CapabilityError):
            Capability(name="x", kind="magic")
        with self.assertRaises(CapabilityError):
            Capability(name="  ", kind="skill")

    def test_a_capability_serialises_to_plain_json(self):
        again = json.loads(json.dumps(from_tool(_tool()).as_dict()))
        self.assertEqual(again["name"], "save_note")
        self.assertEqual(again["access"], "execute")
        self.assertEqual(again["effects"], [])


class RegistryTests(unittest.TestCase):
    def test_rows_sort_by_name(self):
        registry = CapabilityRegistry()
        registry.add(from_tool(_tool(name="b")))
        registry.add(from_tool(_tool(name="a")))
        self.assertEqual(registry.names(), ["a", "b"])
        self.assertEqual([c.name for c in registry.all()], ["a", "b"])

    def test_a_name_cannot_mean_two_different_things(self):
        registry = CapabilityRegistry()
        registry.add(from_tool(_tool()))
        registry.add(from_tool(_tool()))  # the same one twice is not a conflict
        self.assertEqual(registry.names(), ["save_note"])
        with self.assertRaises(CapabilityError):
            registry.add(from_tool(_tool(source="shell")))

    def test_describe_lists_rows_by_name(self):
        registry = CapabilityRegistry()
        registry.add(from_tool(_tool()))
        registry.add(from_skill(build_default_brain().skills["networks"]))
        # describe() lists by name, so "networks" comes before "save_note".
        self.assertEqual(
            [(row["name"], row["kind"]) for row in registry.describe()],
            [("networks", "skill"), ("save_note", "system-tool")],
        )

    def test_the_table_is_a_header_and_one_aligned_line_each(self):
        registry = CapabilityRegistry()
        registry.add(from_tool(_tool()))
        lines = registry.table()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("NAME"))
        self.assertIn("save_note", lines[1])
        self.assertIn("execute", lines[1])
        self.assertIn("FileWrite -> FileWritten", lines[1])


class BrainCapabilityTests(unittest.TestCase):
    def test_a_brain_lists_what_it_can_do_in_one_shape(self):
        capabilities = build_default_brain().capabilities()
        self.assertEqual(capabilities.names(), ["kosika.science", "maths", "networks"])
        for capability in capabilities.all():
            self.assertEqual(capability.kind, "skill")
            self.assertIn(capability.access, (None, *ACCESS_LEVELS))


PROGRAM = """
record FileWrite { path: Text text: Text }
record FileWritten { bytes: Number }
record SearchIn { query: Text }
record SearchOut { text: Text }
tool save_note {
  source system "files"
  operation: "write"
  access: execute
  input: FileWrite
  output: FileWritten
}
tool search_notes {
  source mcp "notes"
  operation: "search"
  access: observe
  input: SearchIn
  output: SearchOut
}
record In { }
record Out { ok: Bool }
fn build() -> Out { return { ok: true } }
workflow main(input: In) -> Out { out = build() }
"""


class CapabilityCommandTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.program = Path(self._dir.name) / "main.kos"
        self.program.write_text(PROGRAM, encoding="utf-8")

    def tell(self, argv):
        from kosika import cli

        output, errors = io.StringIO(), io.StringIO()
        with (
            patch("sys.argv", ["kosika", *argv]),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            code = cli.main()
        return code, output.getvalue(), errors.getvalue()

    def test_a_program_lists_the_tools_it_can_reach(self):
        code, out, err = self.tell(["capabilities", str(self.program)])
        self.assertEqual(code, 0, err)
        self.assertIn("save_note", out)
        self.assertIn("system-tool", out)
        self.assertIn("search_notes", out)
        self.assertIn("mcp-tool", out)

    def test_json_lists_the_same_rows_as_objects(self):
        code, out, err = self.tell(
            ["capabilities", str(self.program), "--format", "json"]
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        kinds = {row["name"]: row["kind"] for row in payload["capabilities"]}
        self.assertEqual(
            kinds, {"save_note": "system-tool", "search_notes": "mcp-tool"}
        )

    def test_an_ungranted_mcp_server_is_reported_as_a_declaration_only(self):
        code, out, err = self.tell(
            ["capabilities", str(self.program), "--format", "json"]
        )
        self.assertEqual(code, 0, err)
        rows = {row["name"]: row for row in json.loads(out)["capabilities"]}
        self.assertEqual(rows["search_notes"]["source"], "notes")
        self.assertEqual(rows["search_notes"]["description"], "")

    def test_a_brain_lists_every_skill_on_the_one_bus(self):
        code, out, err = self.tell(["capabilities", "--brain"])
        self.assertEqual(code, 0, err)
        for name in ("maths", "networks", "kosika.maths", "kosika.memory"):
            self.assertIn(name, out)
        self.assertIn("the default brain:", out)

    def test_a_missing_program_is_refused(self):
        code, _, err = self.tell(["capabilities"])
        self.assertEqual(code, 2)
        self.assertIn("--brain", err)


if __name__ == "__main__":
    unittest.main()
