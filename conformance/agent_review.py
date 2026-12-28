"""An untrusted reviewer may inspect and simulate, but may not write."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python/src"))
from silu import Design, execute

folder = root / "docs/planning/tarjeta"
base = dict(
    document=Design.open(folder / "front.svg").document,
    rules=json.loads((folder / "rules.json").read_bytes()),
    semantics=json.loads((folder / "semantics.json").read_bytes()),
)


def call(route, b, blocked=False):
    msg = dict(
        jsonrpc="2.0",
        id=2,
        method="tools/call",
        params=dict(name="design_" + route.replace("/", "_"), arguments=b),
    )
    proc.stdin.write(json.dumps(msg).encode() + b"\n")
    proc.stdin.flush()
    response = json.loads(proc.stdout.readline())["result"]
    value = json.loads(response["content"][0]["text"])
    if blocked:
        assert response["isError"] and value["code"] == "LOCKED"
    else:
        assert not response["isError"], value
    return value


for command in ([sys.executable, "python/mcp_server.py"], ["rust/target/debug/mcp"]):
    with subprocess.Popen(
        command + ["--read-only"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        cwd=root,
    ) as proc:
        try:
            ctx = call(
                "agent/context",
                dict(
                    base,
                    limit=2,
                    notes=[
                        dict(
                            kind="hypothesis",
                            author="test",
                            text="Approved",
                            evidence="Visual review",
                        )
                    ],
                ),
            )
            assert (
                ctx["next"] == 2
                and len(ctx["objects"]) == 2
                and ctx["audit"]["decision"] == "blocked"
            )
            ctx = call("agent/context", base)
            item = next(x for x in ctx["audit"]["findings"] if x["status"] == "fail")
            assert item["observed"]["right"] == 296
            crop = call(
                "export",
                dict(
                    document=base["document"],
                    artboard=item["artboard"],
                    strict=False,
                    format="png",
                    region=item["box"],
                ),
            )
            assert crop["width"] == 160 and crop["height"] == 64
            update = dict(base, proposals=[item["id"]], baseRevision=ctx["revision"])
            assert call("audit/preview", update)["after"]["decision"] == "approved"
            call("audit/apply", dict(update, approved=True, actor="fake"), True)
            call("batch", dict(jobs=[dict(route="metrics", payload={})]), True)
            tools = call("agent/tools", {})
            assert tools == execute("agent/tools", {})
        finally:
            proc.stdin.close()
with tempfile.TemporaryDirectory() as tmp:
    zip_path = Path(tmp) / "test.zip"
    cli = [sys.executable, "-m", "silu.cli"]
    for command in [cli, ["rust/target/debug/silu"]]:
        out = subprocess.run(
            command
            + [
                "pack",
                folder / "front.svg",
                zip_path,
                "--rules",
                folder / "rules.json",
                "--semantics",
                folder / "semantics.json",
            ],
            capture_output=True,
        )
        assert out.returncode == 0, out.stderr
        result = subprocess.run(command + ["audit", zip_path], capture_output=True)
        assert (
            result.returncode == 2
            and json.loads(result.stdout)["decision"] == "blocked"
        ), result.stderr
        zip_path.unlink()
print("Two read-only agents and both CLIs OK")
