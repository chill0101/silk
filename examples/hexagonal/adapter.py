import json
from pathlib import Path

from silk_engine import Design, Fault

from .application import InvalidDesign, Review


class SilkAuditor:
    def __init__(self, policy: Path):
        self.reference = (policy / "front.svg").read_bytes()
        self.rules = json.loads((policy / "rules.json").read_bytes())
        self.roles = json.loads((policy / "semantics.json").read_bytes())

    def audit(self, content: bytes, format: str) -> Review:
        try:
            design = Design.from_bytes(content, format)
            # Only this exact revision has reviewed role bindings in the demo.
            if format != "svg" or content != self.reference:
                return Review("needs_review", ("unconfirmed_roles",), ())
            report = design.audit(self.rules, semantics=self.roles)
        except Fault as exc:
            raise InvalidDesign(exc.data["code"]) from exc
        return Review(
            report["decision"],
            tuple(f["id"] for f in report["findings"] if f["status"] == "fail"),
            tuple(p["id"] for p in report["proposals"]),
        )


class CardEngine(SilkAuditor):
    """Advisory findings only. An edited document needs new role verification."""

    def initial(self) -> dict:
        return Design.from_bytes(self.reference, "svg").document

    def inspect(self, document: dict) -> dict:
        try:
            design = Design(document)
            report = design.audit(self.rules, semantics=self.roles)
        except Fault as exc:
            raise InvalidDesign(exc.data["code"]) from exc
        return {
            "snapshot": dict(doc=design.document, rules=self.rules, semantics=self.roles),
            "report": report,
        }
