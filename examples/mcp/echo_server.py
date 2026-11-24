"""A tiny MCP stdio server: one read-only tool that says back what it is told.

Its schemas are written the way Kosika reads a record, so the declarations
printed by `kosika mcp declaration examples/mcp/echo.json` match it exactly and
the run binds with no schema to reconcile by hand.
"""

from __future__ import annotations

import json
import sys

TEXT_OBJECT = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}


def send(message: dict) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> None:
    for raw_line in sys.stdin:
        if not raw_line.strip():
            continue
        request = json.loads(raw_line)
        method = request.get("method")
        request_id = request.get("id")

        if method == "initialize":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "protocolVersion": request["params"].get("protocolVersion"),
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "kosika-echo-mcp", "version": "0.1.0"},
                    },
                }
            )
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "tools": [
                            {
                                "name": "echo",
                                "description": "Say the text back, prefixed.",
                                "inputSchema": TEXT_OBJECT,
                                "outputSchema": TEXT_OBJECT,
                                "annotations": {"readOnlyHint": True},
                            }
                        ]
                    },
                }
            )
        elif method == "tools/call":
            params = request["params"]
            if params.get("name") != "echo":
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "result": {
                            "isError": True,
                            "content": [{"type": "text", "text": "unknown tool"}],
                        },
                    }
                )
                continue
            payload = {"text": "echo: " + str(params["arguments"].get("text", ""))}
            send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "isError": False,
                        "structuredContent": payload,
                        "content": [{"type": "text", "text": json.dumps(payload)}],
                    },
                }
            )
        elif request_id is not None:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32601, "message": f"unknown method: {method}"},
                }
            )


if __name__ == "__main__":
    main()
