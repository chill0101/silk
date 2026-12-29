"""Local MCP JSON-RPC over stdio. No file or URL inputs."""

import json
import sys

from .agents import PATHS
from .contract import schema
from .engine import ROUTES, Fault, execute

tools = {"design_" + k.replace("/", "_"): k for k in ROUTES}


def handle(req, read_only=False):
    def allowed(route):
        return not read_only or PATHS["/v1/" + route]["post"]["x-permission"] in (
            "read",
            "simulate",
        )

    method = req.get("method")
    if "id" not in req:
        return None
    response = {"jsonrpc": "2.0", "id": req["id"]}
    args = req.get("params", {})
    if method == "initialize":
        result = {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "silk-python", "version": "0.4.0-beta.1"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": name,
                    "description": PATHS["/v1/" + route]["post"]["summary"],
                    "inputSchema": {
                        **schema["$defs"][ROUTES[route]],
                        "$defs": schema["$defs"],
                    },
                }
                for name, route in tools.items()
                if allowed(route)
            ]
        }
    elif method == "tools/call" and args.get("name") in tools:
        try:
            if not allowed(tools[args["name"]]):
                raise Fault("LOCKED", "/permission")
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


def main():
    for line in sys.stdin.buffer:
        try:
            if len(line) > 50331648:
                raise ValueError
            reply = handle(json.loads(line), "--read-only" in sys.argv)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Invalid request"},
            }
        if reply:
            print(json.dumps(reply), flush=True)
