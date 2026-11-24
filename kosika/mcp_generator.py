"""MCP Server Declaration and Generation System for Kosika.

This system makes it easy to declare and generate MCP (Model Context Protocol) servers
directly from Kosika code. MCP servers expose tools and capabilities to AI agents.

Key features:
- Declarative MCP server definition
- Automatic schema generation
- Type-safe tool declarations
- Server generation for multiple languages (Python, TypeScript)
- Built-in MCP server templates
- Validation and testing
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from .mcp_tools import MCPGrantError, parse_grant
from .mcp_tools import declaration as tool_declaration

#: A Kosika identifier, which is what a tool name and a field name must be.
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
#: The five JSON types a declared parameter may have.
_PARAMETER_KINDS = ("string", "number", "boolean", "array", "object")


class MCPDeclarationError(ValueError):
    """A declared MCP server cannot be written as Kosika tool declarations."""


class MCPToolAccess(Enum):
    """Access levels for MCP tools."""

    OBSERVE = "observe"  # Read-only access
    EXECUTE = "execute"  # Read and write access


class MCPToolKind(Enum):
    """Types of MCP tools."""

    FUNCTION = "function"  # Function call
    RESOURCE = "resource"  # Resource access
    PROMPT = "prompt"  # Prompt template


@dataclass
class MCPToolParameter:
    """A parameter for an MCP tool."""

    name: str
    type: str  # string, number, boolean, array, object
    description: str = ""
    required: bool = True
    default: Any = None
    enum: Optional[List[Any]] = None


@dataclass
class MCPTool:
    """A tool exposed by an MCP server."""

    name: str
    description: str
    kind: MCPToolKind
    access: MCPToolAccess
    parameters: List[MCPToolParameter] = field(default_factory=list)
    returns: str = "string"  # Return type
    implementation: Optional[str] = None  # Code implementation
    metadata: Dict[str, Any] = field(default_factory=dict)

    def input_schema(self) -> Dict[str, Any]:
        """The JSON schema of this tool's arguments.

        It is written as Kosika reads a record, so the same declaration can be
        served as an MCP tool and pasted as a `tool` declaration.
        """

        properties: Dict[str, Dict[str, Any]] = {}
        required: List[str] = []

        for param in self.parameters:
            prop: Dict[str, Any] = {
                "type": param.type,
                "description": param.description,
            }
            if param.default is not None:
                prop["default"] = param.default
            if param.enum:
                prop["enum"] = param.enum
            properties[param.name] = prop

            if param.required:
                required.append(param.name)

        schema: Dict[str, Any] = {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
        }
        if required:
            schema["required"] = required
        return schema

    def to_schema(self) -> Dict[str, Any]:
        """Convert to MCP tool schema."""

        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema(),
        }

    def declaration(self, server: str) -> str:
        """The Kosika `tool` declaration that reaches this tool, once granted.

        A declaration asks and never grants: the person running the program
        still says which command `server` stands for.
        """

        return tool_declaration(
            server,
            {
                "name": self.name,
                "description": self.description,
                "input_schema": self.input_schema(),
                "read_only": self.access is MCPToolAccess.OBSERVE,
            },
        )


@dataclass
class MCPResource:
    """A resource exposed by an MCP server."""

    uri: str
    name: str
    description: str
    mime_type: str = "text/plain"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MCPServer:
    """An MCP server declaration."""

    id: str
    name: str
    description: str
    version: str = "1.0.0"
    tools: List[MCPTool] = field(default_factory=list)
    resources: List[MCPResource] = field(default_factory=list)
    capabilities: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def add_tool(self, tool: MCPTool):
        """Add a tool to the server."""
        self.tools.append(tool)

    def add_resource(self, resource: MCPResource):
        """Add a resource to the server."""
        self.resources.append(resource)

    def to_manifest(self) -> Dict[str, Any]:
        """Generate MCP server manifest."""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "capabilities": {
                "tools": {
                    "listChanged": True,
                },
                "resources": {
                    "subscribe": True,
                    "listChanged": True,
                },
            },
            "tools": [tool.to_schema() for tool in self.tools],
            "resources": [
                {
                    "uri": r.uri,
                    "name": r.name,
                    "description": r.description,
                    "mimeType": r.mime_type,
                }
                for r in self.resources
            ],
        }

    def declarations(self) -> str:
        """Kosika declarations for every tool, checked before they are returned.

        The server's `id` is the name a grant uses, so it has to be a name
        `parse_grant` accepts; a server named otherwise could be declared but
        never reached.
        """

        try:
            parse_grant(f"{self.id}=server")
        except MCPGrantError as exc:
            raise MCPDeclarationError(
                f"The server id {self.id!r} cannot be a grant name: {exc}"
            ) from exc
        if not self.tools:
            raise MCPDeclarationError(
                f"MCP server {self.id!r} declares no tools, so it needs no "
                "declarations"
            )
        lines = [
            f"// Generated from the MCP server declaration {self.id!r}.",
            "// These declarations ask. The host still grants the server.",
            "",
        ]
        text = "\n".join(lines) + "\n\n".join(
            tool.declaration(self.id) for tool in self.tools
        )
        text = text.rstrip("\n") + "\n"
        _verify_declarations(text, self)
        return text

    def generate_python_server(self) -> str:
        """Generate Python MCP server code."""
        tools_code = []

        for tool in self.tools:
            params = []
            for param in tool.parameters:
                param_def = f"    {param.name}: {self._python_type(param.type)}"
                if not param.required:
                    param_def += " = None"
                params.append(param_def)

            params_str = ",\n".join(params)

            tools_code.append(f'''
    @mcp.tool()
    async def {tool.name}(
{params_str}
    ) -> str:
        """{tool.description}"""
        # TODO: Implement {tool.name}
        return "Not implemented"
''')

        code = f'''"""
MCP Server: {self.name}
Generated from Kosika MCP declaration
"""

from mcp import FastMCP

mcp = FastMCP("{self.name}")

{"".join(tools_code)}

if __name__ == "__main__":
    mcp.run()
'''
        return code

    def generate_typescript_server(self) -> str:
        """Generate TypeScript MCP server code."""
        tools_code = []

        for tool in self.tools:
            params = []
            for param in tool.parameters:
                param_def = f"    {param.name}: {self._ts_type(param.type)}"
                if not param.required:
                    param_def += "?"
                params.append(param_def)

            tools_code.append(f'''
  server.addTool({{
    name: "{tool.name}",
    description: "{tool.description}",
    inputSchema: {{
      type: "object",
      properties: {{
{self._ts_properties(tool.parameters)}
      }},
      required: {self._ts_required(tool.parameters)},
    }},
  }}, async (input: any) => {{
    // TODO: Implement {tool.name}
    return {{ content: [{{ type: "text", text: "Not implemented" }}] }};
  }});
''')

        code = f'''/**
 * MCP Server: {self.name}
 * Generated from Kosika MCP declaration
 */

import {{ Server }} from "@modelcontextprotocol/sdk/server/index.js";
import {{ StdioServerTransport }} from "@modelcontextprotocol/sdk/server/stdio.js";

const server = new Server({{
  name: "{self.name}",
  version: "{self.version}",
}}, {{
  capabilities: {{
    tools: {{}},
  }},
}},

{"".join(tools_code)}

async function main() {{
  const transport = new StdioServerTransport();
  await server.connect(transport);
}}

main().catch(console.error);
'''
        return code

    def _python_type(self, mcp_type: str) -> str:
        """Map MCP type to Python type."""
        type_map = {
            "string": "str",
            "number": "float",
            "boolean": "bool",
            "array": "list",
            "object": "dict",
        }
        return type_map.get(mcp_type, "Any")

    def _ts_type(self, mcp_type: str) -> str:
        """Map MCP type to TypeScript type."""
        type_map = {
            "string": "string",
            "number": "number",
            "boolean": "boolean",
            "array": "any[]",
            "object": "Record<string, any>",
        }
        return type_map.get(mcp_type, "any")

    def _ts_properties(self, parameters: List[MCPToolParameter]) -> str:
        """Generate TypeScript properties schema."""
        props = []
        for param in parameters:
            prop = f'        "{param.name}": {{ type: "{param.type}"'
            if param.description:
                prop += f', description: "{param.description}"'
            if param.default is not None:
                prop += f", default: {json.dumps(param.default)}"
            if param.enum:
                prop += f", enum: {json.dumps(param.enum)}"
            prop += " },"
            props.append(prop)
        return "\n".join(props)

    def _ts_required(self, parameters: List[MCPToolParameter]) -> str:
        """Generate TypeScript required array."""
        required = [p.name for p in parameters if p.required]
        return json.dumps(required)


class MCPGenerator:
    """Generator for MCP servers from Kosika declarations."""

    def __init__(self):
        self.servers: Dict[str, MCPServer] = {}

    def create_server(
        self,
        id: str,
        name: str,
        description: str,
        version: str = "1.0.0",
    ) -> MCPServer:
        """Create a new MCP server."""
        server = MCPServer(
            id=id,
            name=name,
            description=description,
            version=version,
        )
        self.servers[id] = server
        return server

    def get_server(self, server_id: str) -> Optional[MCPServer]:
        """Get an MCP server by ID."""
        return self.servers.get(server_id)

    def generate_manifest(self, server_id: str) -> str:
        """Generate MCP manifest for a server."""
        server = self.get_server(server_id)
        if not server:
            raise ValueError(f"Server not found: {server_id}")
        return json.dumps(server.to_manifest(), indent=2)

    def generate_python(self, server_id: str) -> str:
        """Generate Python server code."""
        server = self.get_server(server_id)
        if not server:
            raise ValueError(f"Server not found: {server_id}")
        return server.generate_python_server()

    def generate_typescript(self, server_id: str) -> str:
        """Generate TypeScript server code."""
        server = self.get_server(server_id)
        if not server:
            raise ValueError(f"Server not found: {server_id}")
        return server.generate_typescript_server()

    def save_server(self, server_id: str, output_dir: str, language: str = "python"):
        """Save generated server code to file."""
        server = self.get_server(server_id)
        if not server:
            raise ValueError(f"Server not found: {server_id}")

        import os

        os.makedirs(output_dir, exist_ok=True)

        if language == "python":
            code = self.generate_python(server_id)
            filename = f"{server.name.lower().replace(' ', '_')}.py"
            filepath = os.path.join(output_dir, filename)
            with open(filepath, "w") as f:
                f.write(code)
        elif language == "typescript":
            code = self.generate_typescript(server_id)
            filename = f"{server.name.lower().replace(' ', '_')}.ts"
            filepath = os.path.join(output_dir, filename)
            with open(filepath, "w") as f:
                f.write(code)
        else:
            raise ValueError(f"Unsupported language: {language}")

        return filepath


# Global MCP generator
_global_generator: Optional[MCPGenerator] = None


def get_mcp_generator() -> MCPGenerator:
    """Get the global MCP generator."""
    global _global_generator
    if _global_generator is None:
        _global_generator = MCPGenerator()
    return _global_generator


def declared_server(data: Any) -> MCPServer:
    """The server one JSON declaration file describes, or a refusal.

    The file names the grant (`id`) and the tools under it; everything else is
    optional. Unknown keys are refused by name, because a misspelled `access`
    would otherwise silently declare a tool that changes something as one that
    only looks.
    """

    if not isinstance(data, Mapping):
        raise MCPDeclarationError("An MCP declaration must be a JSON object")
    unknown = sorted(set(data) - {"id", "name", "description", "version", "tools"})
    if unknown:
        raise MCPDeclarationError(f"Unknown keys in the MCP declaration: {unknown!r}")
    server_id = data.get("id")
    if not isinstance(server_id, str) or not server_id:
        raise MCPDeclarationError(
            'An MCP declaration needs an "id", the name a grant uses'
        )
    entries = data.get("tools")
    if not isinstance(entries, list) or not entries:
        raise MCPDeclarationError(
            f"MCP server {server_id!r} declares no tools in its \"tools\" list"
        )
    return MCPServer(
        id=server_id,
        name=str(data.get("name") or server_id),
        description=str(data.get("description", "")),
        version=str(data.get("version", "1.0.0")),
        tools=[_declared_tool(entry, server_id) for entry in entries],
    )


def _declared_tool(entry: Any, server_id: str) -> MCPTool:
    """One declared tool, refused rather than guessed at when it is unclear."""

    if not isinstance(entry, Mapping):
        raise MCPDeclarationError(
            f"Every tool of MCP server {server_id!r} must be a JSON object"
        )
    unknown = sorted(
        set(entry) - {"name", "description", "access", "parameters", "returns"}
    )
    if unknown:
        raise MCPDeclarationError(f"Unknown keys in a declared tool: {unknown!r}")
    name = entry.get("name")
    if not isinstance(name, str) or not _IDENTIFIER.fullmatch(name):
        raise MCPDeclarationError(
            f"Tool name {name!r} is not a Kosika identifier, so no declaration "
            "can reach it"
        )
    access = entry.get("access", "observe")
    try:
        level = MCPToolAccess(access)
    except ValueError as exc:
        names = ", ".join(level.value for level in MCPToolAccess)
        raise MCPDeclarationError(
            f"Tool {name!r} declares access {access!r}; a tool is one of {names}"
        ) from exc
    parameters = entry.get("parameters", [])
    if not isinstance(parameters, list):
        raise MCPDeclarationError(f"Tool {name!r} needs a list of parameters")
    for parameter in parameters:
        _check_parameter(parameter, name)
    return create_mcp_tool(
        name=name,
        description=str(entry.get("description", "")),
        access=level,
        parameters=parameters,
        returns=str(entry.get("returns", "string")),
    )


def _check_parameter(parameter: Any, tool: str) -> None:
    if not isinstance(parameter, Mapping):
        raise MCPDeclarationError(
            f"Every parameter of tool {tool!r} must be a JSON object"
        )
    unknown = sorted(
        set(parameter)
        - {"name", "type", "description", "required", "default", "enum"}
    )
    if unknown:
        raise MCPDeclarationError(f"Unknown keys in a parameter of {tool!r}: {unknown!r}")
    field_name = parameter.get("name")
    if not isinstance(field_name, str) or not _IDENTIFIER.fullmatch(field_name):
        raise MCPDeclarationError(
            f"Parameter name {field_name!r} of tool {tool!r} is not a Kosika field name"
        )
    kind = parameter.get("type")
    if kind not in _PARAMETER_KINDS:
        raise MCPDeclarationError(
            f"Parameter {field_name!r} of tool {tool!r} has type {kind!r}; "
            f"a parameter is one of {list(_PARAMETER_KINDS)!r}"
        )


def _verify_declarations(text: str, server: MCPServer) -> None:
    # Imported here so this module stays free of the checker's import graph.
    from .checker import CheckError, check
    from .parser import ParseError, parse

    try:
        program = parse(text)
        check(program)
    except (ParseError, CheckError) as exc:
        raise MCPDeclarationError(f"Generated declarations do not check: {exc}") from exc
    declared = {tool.operation for tool in program.tools}
    if declared != {tool.name for tool in server.tools} or any(
        tool.source != server.id for tool in program.tools
    ):
        raise MCPDeclarationError(
            "Generated declarations do not name the server's own tools"
        )


def create_mcp_tool(
    name: str,
    description: str,
    access: MCPToolAccess = MCPToolAccess.OBSERVE,
    parameters: Optional[List[Dict[str, Any]]] = None,
    returns: str = "string",
) -> MCPTool:
    """Helper function to create an MCP tool."""
    params = []
    if parameters:
        for p in parameters:
            params.append(
                MCPToolParameter(
                    name=p["name"],
                    type=p["type"],
                    description=p.get("description", ""),
                    required=p.get("required", True),
                    default=p.get("default"),
                    enum=p.get("enum"),
                )
            )

    return MCPTool(
        name=name,
        description=description,
        kind=MCPToolKind.FUNCTION,
        access=access,
        parameters=params,
        returns=returns,
    )
