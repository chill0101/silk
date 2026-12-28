"""Exercise the same agent workflow over stdio on both implementations."""

import subprocess
import json
import sys
from pathlib import Path
from base64 import b64decode

root = Path(__file__).resolve().parents[1]
cmd = sys.argv[1:] or [sys.executable, "python/mcp_server.py"]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=root)
index = 0


def send(method, params):
    global index
    index += 1
    proc.stdin.write(
        (
            json.dumps(dict(jsonrpc="2.0", id=index, method=method, params=params))
            + "\n"
        ).encode()
    )
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, proc.poll()
    response = json.loads(line)
    assert response["id"] == index and "result" in response, str(response)[:200]
    return response["result"]


def tool(name, **args):
    result = send("tools/call", dict(name="design_" + name, arguments=args))
    assert not result["isError"], str(result)[:250]
    return json.loads(result["content"][0]["text"])


try:
    print(
        send(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )["serverInfo"],
        flush=True,
    )
    proc.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    tools = send("tools/list", {})["tools"]
    assert len(tools) >= 25, len(tools)
    src = (root / "fixtures/litoral.svg").read_text(encoding="utf8")
    d = tool("import", data=src, format="svg", strict=True)["document"]
    part = tool(
        "components_extract",
        document=d,
        target="card",
        id="passcard",
        bounds=[792, 792],
        fields=["price"],
    )
    g = tool("guidelines_infer", documents=[d], brand="Litoral")
    g = tool("guidelines_approve", guide=g, baseVersion=0)
    result = tool(
        "compose",
        guide=g,
        library=part["document"],
        component="passcard",
        headline="VERANO",
        formats=[dict(width=1080, height=1080)],
    )
    design = result["designs"][0]
    op = dict(
        type="setTransform", target="product", transform=[0.7, 0, 0, 0.7, 10, 150]
    )
    bad = tool(
        "operations", document=design, baseRevision=0, dryRun=False, operations=[op]
    )["document"]
    assert tool("guidelines_check", document=bad, guide=g)["blocked"]
    op["transform"][4] = g["margin"]
    fixed = tool(
        "operations", document=bad, baseRevision=1, dryRun=False, operations=[op]
    )["document"]
    assert not tool("guidelines_check", document=fixed, guide=g)["blocked"]
    img = tool(
        "export",
        document=fixed,
        artboard="canvas",
        format="png",
        width=200,
        strict=True,
    )
    assert b64decode(img["data"]).startswith(bytes([137]) + b"PNG")
    print(len(tools), "MCP tools. End-to-end OK", flush=True)
finally:
    proc.stdin.close()
    proc.wait(timeout=30)
