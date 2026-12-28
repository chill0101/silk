"""Test real HTTP processes on ephemeral loopback ports and the Python library."""

import json, socket, subprocess, sys, time
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from xml.etree import ElementTree as ET

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "python"))
from engine import execute, Fault, check


@contextmanager
def service(cmd):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        cmd + [str(port) if cmd[0] == sys.executable else f"127.0.0.1:{port}"],
        cwd=root,
        stdout=subprocess.DEVNULL,
    )
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(cmd)
            try:
                with urlopen(url + "/openapi.json", timeout=2) as res:
                    assert json.load(res) == json.loads(
                        (root / "specification/openapi.json").read_text(encoding="utf8")
                    )
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError(cmd)
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def post(url, route, body):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    try:
        res = urlopen(
            Request(
                f"{url}/v1/{route}",
                data=raw,
                headers={"Content-Type": "application/json"},
            ),
            timeout=30,
        )
    except HTTPError as e:
        res = e
    with res:
        return res.status, json.load(res)


def suite(urls):
    count = 0

    def call(route, b, code="OK"):
        nonlocal count
        count += 1

        outcomes = [post(url, route, b) for url in urls]
        if not isinstance(b, bytes):
            before = deepcopy(b)
            try:
                outcomes.append((200, execute(route, b)))
            except Fault as e:
                outcomes.append((e.status, e.data))
            assert before == b
        for status, out in outcomes:
            assert status == (
                {"LIMIT": 413, "REVISION": 409, "LOCKED": 409, "OK": 200}.get(code, 422)
            ), (count, outcomes)
            assert out.get("code", "OK") == code, (count, outcomes)
            check(
                "Error"
                if code != "OK"
                else {
                    "documents": "Document",
                    "operations": "Change",
                    "validate": "Report",
                    "export": "Output",
                }[route]
            ).validate(out)
            if out.get("mediaType") == "application/json":
                out["data"] = json.loads(out["data"])
        assert all(x == outcomes[0] for x in outcomes), (count, outcomes)
        return outcomes[0][1]

    for case in json.loads(
        (root / "conformance/cases.json").read_text(encoding="utf8")
    ):
        call("documents", case["document"], case["expected"])
    doc = json.loads((root / "fixtures/campaign.json").read_text(encoding="utf8"))
    empty = deepcopy(doc)
    layer = empty["artboards"][0]["children"].pop()
    logo, title = layer["content"].pop("children")
    layer["content"]["children"] = []
    call("documents", empty)

    def insert(parent, node, index=0):
        return dict(type="insert", parent=parent, node=node, index=index)

    def batch(d, *ops):
        return dict(
            document=d, operations=list(ops), dryRun=False, baseRevision=d["revision"]
        )

    def rule(d, *rules):
        return call("validate", dict(document=d, rules=list(rules)))["findings"]

    def export(d, fmt="svg", strict=True):
        return dict(document=d, artboard="square", format=fmt, strict=strict)

    text = dict(type="setText", target="title", value='Sol & <mar> "2026"')
    creation = batch(
        empty,
        insert("square", layer),
        insert("main", logo),
        insert("main", title, 1),
        text,
    )
    created = call("operations", creation)["document"]
    assert created["revision"] == 1
    safe = dict(id="safe", type="margin", target="logo", minimum=48)
    color = doc["styles"][0]["fill"]
    palette = dict(id="ink", type="palette", target="main", allowed=[color])
    fail, ok = rule(created, safe, palette)
    assert (
        fail["status"] == "fail" and fail["observed"] == 24 and ok["status"] == "pass"
    )
    move = dict(type="setTransform", target="logo", transform=[1, 0, 0, 1, 48, 64])
    correction = batch(created, move)
    preview = call("operations", correction | {"dryRun": True})
    assert preview["simulated"] and preview["document"]["revision"] == 1
    fixed = call("operations", correction)["document"]
    assert fixed["revision"] == 2
    passed, unknown = rule(fixed, safe, dict(safe, id="font", target="title"))
    assert (
        passed["observed"] == 48
        and passed["status"] == "pass"
        and unknown["status"] == "unknown"
    )
    svg = call("export", export(fixed))["data"]
    tree = ET.fromstring(svg)
    assert tree.find(".//{*}text").text == text["value"]
    assert tree.find(".//{*}use").get("href") == "#brand"
    assert call("export", export(fixed, "json"))["data"] == fixed
    call(
        "operations",
        batch(fixed, text, dict(type="remove", target="missing")),
        "REFERENCE",
    )
    call("operations", correction | {"baseRevision": 9}, "REVISION")
    call("operations", batch(fixed, dict(text, target="logo")), "OPERATION")
    call("operations", batch(fixed, insert("main", logo)), "DUPLICATE")
    remove = dict(type="remove", target="logo")
    call("operations", batch(fixed, remove, insert("main", logo)), "DUPLICATE")
    assert call("operations", batch(fixed, remove))["changed"] == ["logo"]
    locked = deepcopy(doc)
    parent = locked["artboards"][0]["children"][0]
    parent["locked"] = True
    call("operations", batch(locked, text), "LOCKED")
    parent["locked"] = False
    parent["content"]["children"][0]["locked"] = True
    call("operations", batch(locked, dict(remove, target="main")), "LOCKED")
    alt = deepcopy(doc)
    alt["styles"].append(dict(id="red", fill=dict(type="srgb", channels=[1, 0, 0])))
    red = call(
        "operations", batch(alt, dict(type="setStyle", target="title", style="red"))
    )["document"]
    assert rule(red, palette)[0]["status"] == "fail"
    red["styles"][1]["fill"] = dict(type="spot", name="Red", tint=1)
    call("export", export(red), "LOSS")
    assert call("export", export(red, strict=False))["losses"][0]["target"] == "title"
    curve = deepcopy(doc)
    curve["components"][0]["children"][0]["content"]["commands"] = [
        dict(type="M", points=[100, 100]),
        dict(type="C", points=[100, 0, 200, 0, 200, 100]),
        dict(type="Z", points=[]),
    ]
    assert rule(curve, safe)[0]["observed"] == 89
    rect = dict(
        logo, id="box", content=dict(type="rect", width=40, height=20, style="ink")
    )
    group = dict(
        layer,
        id="group",
        transform=[2, 0, 0, 2, 10, 10],
        content=dict(type="group", children=[rect]),
    )
    geo = call("operations", batch(doc, insert("main", group)))["document"]
    geo["styles"][0]["stroke"] = dict(width=4, color=color)
    assert rule(geo, dict(safe, target="box"))[0]["observed"] == 54
    assert (
        ET.fromstring(call("export", export(geo))["data"]).find(".//{*}rect")
        is not None
    )
    call("validate", dict(document=doc, rules=[safe, safe]), "DUPLICATE")
    call(
        "validate", dict(document=doc, rules=[dict(safe, target="absent")]), "REFERENCE"
    )
    call("export", export(doc) | {"artboard": "absent"}, "REFERENCE")
    call("documents", b'{"x":1,"x":2}', "SHAPE")
    call("documents", b" " * (48 * 1024 * 1024 + 1), "LIMIT")
    poster = json.loads((root / "examples/costa.json").read_text(encoding="utf8"))
    assert call("export", export(poster) | {"artboard": "poster"})["data"] == (
        root / "examples/costa.svg"
    ).read_text(encoding="utf8")
    print(f"{count} scenarios passed. Margin 24 -> 48 px. SVG and JSON verified.")
    if "--record" in sys.argv:
        folder = root / "fixtures/stage1"
        folder.mkdir(exist_ok=True)
        for name, value in dict(
            create=creation,
            before=fail,
            correct=correction,
            after=passed,
            document=fixed,
        ).items():
            (folder / (name + ".json")).write_text(
                json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8"
            )
        (folder / "campaign.svg").write_text(svg, encoding="utf8")


def servers(run):
    with ExitStack() as stack:
        py = stack.enter_context(
            service(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "api:app",
                    "--app-dir",
                    "python",
                    "--log-level",
                    "warning",
                    "--port",
                ]
            )
        )
        rs = stack.enter_context(
            service(
                [
                    str(root / "rust/target/debug/server")
                    + (".exe" if sys.platform == "win32" else "")
                ]
            )
        )
        run([py, rs])


if __name__ == "__main__":
    servers(suite)
