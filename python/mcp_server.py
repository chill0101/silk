"""Local MCP JSON-RPC over stdio. No file or URL inputs."""

import json
import sys

from contract import schema
from engine import ROUTES, Fault, execute

tools = {"design_" + k.replace("/", "_"): k for k in ROUTES}


def handle(req):
    method = req.get("method")
    if "id" not in req:
        return None
    response = {"jsonrpc": "2.0", "id": req["id"]}
    args = req.get("params", {})
    if method == "initialize":
        result = {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "design-python", "version": "0.3.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": name,
                    "description": "POST /v1/" + route,
                    "inputSchema": {
                        **schema["$defs"][ROUTES[route]],
                        "$defs": schema["$defs"],
                    },
                }
                for name, route in tools.items()
            ]
        }
    elif method == "tools/call" and args.get("name") in tools:
        try:
            value = execute(tools[args["name"]], args.get("arguments", {}))
            result = {
                "isError": False,
                "content": [
                    {"type": "text", "text": json.dumps(value, ensure_ascii=False)}
                ],
            }
        except Fault as e:
            result = {
                "isError": True,
                "content": [{"type": "text", "text": json.dumps(e.data)}],
            }
    else:
        return dict(
            response, error={"code": -32601, "message": "Unknown tool or method"}
        )
    return dict(response, result=result)


if __name__ == "__main__":
    for line in sys.stdin.buffer:
        try:
            if len(line) > 50331648:
                raise ValueError
            reply = handle(json.loads(line))
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Invalid request"},
            }
        if reply:
            print(json.dumps(reply), flush=True)
