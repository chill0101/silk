"""Save the editable Illustrator document and individual layer/component payloads."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--api", help="HTTP base URL, for example http://127.0.0.1:8001"
    )
    parser.add_argument(
        "--legacy-encoding", default="latin1", choices=["latin1", "windows-1251"]
    )
    args = parser.parse_args()

    def call(route, payload):
        if args.api:
            req = Request(
                args.api.rstrip("/") + "/v1/" + route,
                data=json.dumps(
                    payload, ensure_ascii=False, separators=(",", ":")
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urlopen(req, timeout=240) as response:
                    return json.load(response)
            except HTTPError as ex:
                raise SystemExit(ex.read(1024).decode(errors="replace")) from ex
        from engine import Fault, execute

        try:
            return execute(route, payload)
        except Fault as ex:
            raise SystemExit(str(ex.data)) from ex

    if args.output.exists():
        parser.error("Use a new output directory")
    if args.file.stat().st_size > 25165824:
        parser.error("File exceeds the base64 import limit")
    result = call(
        "import",
        {
            "format": "ai",
            "aiSource": "native",
            "strict": False,
            "legacyEncoding": args.legacy_encoding,
            "data": base64.b64encode(args.file.read_bytes()).decode(),
        },
    )
    doc = result["document"]
    from contract import descendants

    owners = {
        v["id"]: board
        for board in doc["artboards"]
        for v in descendants(board["children"])
    }
    nodes = {
        v["id"]: v for board in doc["artboards"] for v in descendants(board["children"])
    }
    args.output.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        p = args.output / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )

    save("document.json", doc)

    def styles(item):
        keys = {v["content"].get("style") for v in descendants([item])}
        return [s for s in doc["styles"] if s["id"] in keys]

    for board in doc["artboards"]:
        save("boards/" + board["id"] + ".json", {**doc, "artboards": [board]})
    for asset in doc["assets"]:
        if asset["kind"] == "image":
            blob = base64.b64decode(asset["data"].split(",", 1)[1], validate=True)
            if hashlib.sha256(blob).hexdigest() != asset["sha256"]:
                raise ValueError("Image integrity")
            folder = args.output / "images"
            folder.mkdir(exist_ok=True)
            (folder / (asset["id"] + ".png")).write_bytes(blob)
    for part in doc["components"]:
        save(
            "symbols/" + part["id"] + ".json",
            {
                "component": part,
                "styles": doc["styles"],
                "resources": doc["resources"],
                "assets": doc["assets"],
            },
        )
    save(
        "texts.json",
        [
            {"board": owners[k]["id"], "id": k, **v["content"]}
            for k, v in nodes.items()
            if v["content"]["type"] == "text"
        ],
    )
    for key in result["layers"]:
        item = nodes[key]
        save(
            "layers/" + key + ".json",
            {
                "board": owners[key]["id"],
                "node": item,
                "styles": styles(item),
                "assets": doc["assets"],
                "resources": doc["resources"],
            },
        )
    candidates = result["inspection"]["componentCandidates"]
    for group in candidates:
        target = group["target"]
        item = nodes[target]
        # Only send the chosen subtree. This also avoids the HTTP body limit on unrelated artwork.
        subset = {
            **doc,
            "styles": styles(item),
            "components": [],
            "artboards": [{**owners[target], "children": [item]}],
        }
        out = call(
            "components/extract",
            dict(document=subset, id="part_" + target, fields=[], **group),
        )
        save(
            "components/" + target + ".json",
            {
                "component": out["component"],
                "styles": subset["styles"],
                "resources": doc["resources"],
                "assets": doc["assets"],
            },
        )
    save(
        "index.json",
        {
            "inspection": result["inspection"],
            "layers": result["layers"],
            "losses": doc["losses"],
        },
    )
    print(
        f"{len(result['layers'])} layers, {len(candidates)} components, {result['inspection']['paths']} paths, {len(doc['losses'])} warnings"
    )


if __name__ == "__main__":
    main()
