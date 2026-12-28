"""Local command line. All structured data goes to stdout as JSON."""

import argparse
import json
import sys
from pathlib import Path

from . import Design, Fault, Project, execute, load_rules
from .sdk import decode


def main():
    parser = argparse.ArgumentParser(prog="silu")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tools")
    call = commands.add_parser("call")
    call.add_argument("route")
    call.add_argument("input", nargs="?", default="-")
    for command in ("inspect", "audit", "context", "export", "pack"):
        sub = commands.add_parser(command)
        sub.add_argument("design", type=Path)
        if command in ("export", "pack"):
            sub.add_argument("output", type=Path)
        if command in ("context", "audit", "pack"):
            sub.add_argument("--rules", type=Path)
            sub.add_argument("--semantics", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "tools":
            result = execute("agent/tools", {})
        elif args.command == "call":
            raw = (
                sys.stdin.buffer.read(50331649)
                if args.input == "-"
                else Path(args.input).read_bytes()
            )
            if len(raw) > 50331648:
                raise Fault("LIMIT")
            result = execute(args.route, decode(raw))
        else:
            project = (
                Project.open(args.design)
                if args.design.is_dir() or args.design.suffix.lower() == ".zip"
                else Project(Design.open(args.design))
            )
            design = project.design
            if args.command == "inspect":
                result = design.inspect()
            elif args.command == "export":
                output = design.export(args.output)
                result = {"mediaType": output.media_type, "losses": output.losses}
            else:
                if args.rules:
                    project.metadata["rules"] = load_rules(
                        args.rules.read_bytes(), args.rules.suffix[1:]
                    )
                if args.semantics:
                    project.metadata["semantics"] = decode(args.semantics.read_bytes())
                if args.rules or args.semantics:
                    project.metadata.pop("audit", None)
                if args.command == "pack":
                    project.save(args.output)
                    result = {"revision": design.revision}
                else:
                    req = {
                        k: v
                        for k, v in project.metadata.items()
                        if k in ("rules", "semantics")
                    }
                    result = execute(
                        "audit/run" if args.command == "audit" else "agent/context",
                        dict(req, document=design.document),
                    )
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        if args.command == "audit" and result["decision"] != "approved":
            sys.exit(2)
    except (Fault, ValueError, OSError) as e:
        print(
            json.dumps(
                e.data if isinstance(e, Fault) else {"code": "IO", "message": str(e)}
            ),
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
