"""Trusted, per-project authority for a host exposing commands to users or agents."""

from collections import deque
from copy import deepcopy
from threading import Lock

from .engine import Fault, execute
from .sdk import Design

FIELDS = {
    "summary": (),
    "brief": ("offset",),
    "externalBrief": ("offset",),
    "audit": (),
    "crop": ("finding",),
    "context": ("offset", "limit"),
    "preview": ("proposals",),
    "approve": ("proposals",),
    "reject": ("proposal", "reason"),
    "edit": ("operations",),
    "fill": ("changes",),
    "undo": (),
    "redo": (),
    "publish": ("format", "artboard"),
}


def _blocked(before, after):
    def failures(report):
        return {
            (f["id"], f["status"])
            for f in report["findings"]
            if f["severity"] == "error" and f["status"] in ("fail", "unknown")
        }

    return bool(failures(after) - failures(before)) or (
        before["decision"] == "approved" and after["decision"] != "approved"
    )


class Workspace:
    """The host supplies the authenticated actor separately from command data."""

    def __init__(self, design: Design, policy: dict):
        self._lock = Lock()
        self._project = deepcopy(policy)
        if (
            not isinstance(policy, dict)
            or not {"rules", "grants"} <= policy.keys()
            or set(policy)
            - {"rules", "grants", "semantics", "slots", "context", "mode"}
            or policy.get("mode", "strict") not in ("strict", "warn", "review")
        ):
            raise Fault("SHAPE", "/policy")
        grants = policy["grants"]
        if not isinstance(grants, dict) or any(
            not isinstance(k, str)
            or not k.strip()
            or not isinstance(v, list)
            or any(not isinstance(a, str) or a not in FIELDS for a in v)
            for k, v in grants.items()
        ):
            raise Fault("SHAPE", "/grants")
        self._doc = design.document
        self._options = {
            k: self._project[k]
            for k in ("rules", "semantics", "context")
            if k in policy
        }
        self._undo, self._redo = deque(maxlen=25), deque(maxlen=25)
        self._journal = deque(maxlen=256)
        self._audit(self._doc)
        if "slots" in policy:
            execute(
                "templates/apply",
                dict(
                    document=self._doc,
                    slots=policy["slots"],
                    baseRevision=self._doc["revision"],
                    changes=[],
                    dryRun=True,
                ),
            )

    def _audit(self, doc):
        return execute("audit/run", dict(self._options, document=doc))

    def snapshot(self):
        with self._lock:
            return deepcopy(self._doc)

    def journal(self):
        with self._lock:
            return deepcopy(list(self._journal))

    def _policy_id(self):
        from .campaign import fingerprint

        return fingerprint(
            {
                "workspacePolicy": {
                    k: v for k, v in self._project.items() if k != "grants"
                }
            }
        )

    def checkpoint(self, project: str):
        """Private host data. Never grant this method to a user or agent."""
        from .campaign import fingerprint

        if not isinstance(project, str) or not project.strip() or len(project) > 256:
            raise Fault("SHAPE", "/project")
        with self._lock:
            data = dict(
                profile="workspace/1",
                project=project,
                policy=self._policy_id(),
                document=self._doc,
                undo=list(self._undo),
                redo=list(self._redo),
                journal=list(self._journal),
            )
            return deepcopy(dict(data, checksum=fingerprint({"checkpoint": data})))

    @classmethod
    def restore(cls, project: str, saved: dict, policy: dict):
        """Rehydrate from trusted storage, using the host's current grants."""
        from .campaign import fingerprint

        if (
            not isinstance(saved, dict)
            or set(saved)
            != {
                "profile",
                "project",
                "policy",
                "document",
                "undo",
                "redo",
                "journal",
                "checksum",
            }
            or saved.get("profile") != "workspace/1"
            or not isinstance(project, str)
            or not project.strip()
            or len(project) > 256
        ):
            raise Fault("SHAPE", "/checkpoint")
        data = deepcopy(saved)
        checksum = data.pop("checksum")
        if data["project"] != project or checksum != fingerprint({"checkpoint": data}):
            raise Fault("REVISION", "/checkpoint")
        host = cls(Design(data["document"]), policy)
        if data["policy"] != host._policy_id():
            raise Fault("REVISION", "/policy")
        for k, q in (
            ("undo", host._undo),
            ("redo", host._redo),
            ("journal", host._journal),
        ):
            entries = data[k]
            if not isinstance(entries, list) or len(entries) > q.maxlen:
                raise Fault("LIMIT", "/checkpoint")
            for entry in entries:
                if not isinstance(entry, dict):
                    raise Fault("SHAPE", "/checkpoint")
                if k != "journal":
                    Design(entry)
                    if (
                        entry["id"] != host._doc["id"]
                        or entry["revision"] >= host._doc["revision"]
                    ):
                        raise Fault("REVISION", "/history")
                q.append(entry)
        return host

    def call(self, actor: str, action: str, request: dict):
        with self._lock:
            return self._call(actor, action, deepcopy(request))

    def _call(self, actor, action, req):
        if not isinstance(actor, str) or action not in self._project["grants"].get(
            actor, []
        ):
            raise Fault("LOCKED", "/permission")
        if not isinstance(req, dict) or set(req) - {"baseRevision", *FIELDS[action]}:
            raise Fault("SHAPE", "/request")
        doc = self._doc
        rev = doc["revision"]
        if type(req.get("baseRevision")) is not int or req["baseRevision"] != rev:
            raise Fault("REVISION", "/baseRevision")
        base = dict(self._options, document=doc)
        if action == "context":
            return deepcopy(
                execute(
                    "agent/context",
                    {**base, **{k: v for k, v in req.items() if k != "baseRevision"}},
                )
            )
        report = self._audit(doc)
        if action in ("brief", "externalBrief"):
            return _brief(report, req.get("offset", 0))
        if action == "summary":
            return {k: report[k] for k in ("revision", "decision", "coverage")}
        if action == "audit":
            return deepcopy(report)
        if action == "reject":
            reason = req.get("reason")
            if reason not in ("wrongTarget", "conflict", "manualEdit", "other"):
                raise Fault("SHAPE", "/reason")
            proposal = req.get("proposal")
            if not any(p["id"] == proposal for p in report["proposals"]):
                raise Fault("REFERENCE", "/proposal")
            entry = dict(
                actor=actor,
                action=action,
                revision=rev,
                proposal=proposal,
                reason=reason,
                record=report["record"],
                decision=report["decision"],
            )
            self._journal.append(entry)
            return deepcopy(entry)
        if action == "preview":
            result = execute("audit/preview", dict(base, **req))
            result.pop("document", None)
            return deepcopy(result)
        if action == "crop":
            item = next(
                (
                    f
                    for f in report["findings"]
                    if f["id"] == req.get("finding")
                    and f["status"] in ("fail", "unknown")
                ),
                None,
            )
            if not item or not item.get("box"):
                raise Fault("REFERENCE", "/finding")
            x, y, w, h = item["box"]
            if not (1 <= w <= 512 and 1 <= h <= 512):
                raise Fault("LIMIT", "/finding")
            return execute(
                "export",
                dict(
                    document=doc,
                    format="png",
                    strict=True,
                    artboard=item["artboard"],
                    region=[x, y, w, h],
                ),
            )
        if action == "publish":
            if report["decision"] != "approved" or req.get("format") not in (
                "png",
                "jpg",
                "webp",
                "pdf",
            ):
                raise Fault("LOCKED", "/publication")
            if len(doc["artboards"]) > 1 and not any(
                f["status"] == "pass"
                and f["artboard"] == req.get("artboard")
                and f["artboard"] is not None
                for f in report["findings"]
            ):
                raise Fault("LOCKED", "/artboard")
            result = execute(
                "export",
                dict(
                    document=doc,
                    format=req["format"],
                    artboard=req.get("artboard"),
                    strict=True,
                ),
            )
            self._journal.append(
                dict(
                    actor=actor,
                    action=action,
                    revision=rev,
                    record=report["record"],
                    format=req["format"],
                    artboard=req["artboard"],
                )
            )
            return result
        if rev >= 2147483647:
            raise Fault("LIMIT", "/revision")
        if action == "approve":
            candidate = execute(
                "audit/apply", dict(base, **req, actor=actor, approved=True)
            )["document"]
        elif action == "edit":
            candidate = execute("operations", dict(req, document=doc, dryRun=False))[
                "document"
            ]
        elif action == "fill":
            if not self._project.get("slots") or not req.get("changes"):
                raise Fault("LOCKED", "/slots")
            candidate = execute(
                "templates/apply",
                dict(req, document=doc, dryRun=False, slots=self._project["slots"]),
            )["document"]
        else:
            history = self._undo if action == "undo" else self._redo
            if not history:
                raise Fault("REFERENCE", "/history")
            candidate = dict(history[-1], revision=rev + 1)
        after = self._audit(candidate)
        if self._project.get("mode", "strict") == "strict" and _blocked(report, after):
            raise Fault("LOCKED", "/policy")
        if action in ("undo", "redo"):
            history.pop()
        else:
            self._redo.clear()
        (self._redo if action == "undo" else self._undo).append(doc)
        self._doc = candidate
        entry = dict(
            actor=actor,
            action=action,
            baseRevision=rev,
            revision=candidate["revision"],
            before=report["record"],
            after=after["record"],
            decision=after["decision"],
        )
        if action == "approve":
            entry["proposals"] = req["proposals"]
        self._journal.append(entry)
        return deepcopy(entry)

    def advise(self, actor, request, *, model, provider, remote=True):
        """Invoke only a host-owned callback. Never execute any provider response."""
        if (
            not isinstance(model, str)
            or not model.strip()
            or len(model) > 120
            or type(remote) is not bool
        ):
            raise Fault("SHAPE", "/model")
        data = self.call(actor, "externalBrief" if remote else "brief", request)
        response = provider(deepcopy(data))
        if not isinstance(response, list) or len(response) > 25:
            raise Fault("SHAPE", "/notes")
        ids = {item["ref"] for item in data["findings"]}
        for note in response:
            if (
                not isinstance(note, dict)
                or set(note) != {"ref", "kind", "text", "confidence"}
                or not isinstance(note["ref"], str)
                or note["ref"] not in ids
                or note["kind"] not in ("observation", "hypothesis", "suggestion")
                or type(note["confidence"]) not in (float, int)
                or not 0 <= note["confidence"] <= 1
                or not isinstance(note["text"], str)
                or not note["text"].strip()
                or len(note["text"]) > 1024
            ):
                raise Fault("SHAPE", "/notes")
        with self._lock:
            if self._doc["revision"] != data["revision"]:
                raise Fault("REVISION", "/baseRevision")
            return dict(
                measurements=data, model=model, remote=remote, notes=deepcopy(response)
            )


def _brief(report, offset):
    if type(offset) is not int or not 0 <= offset <= 100000:
        raise Fault("SHAPE", "/offset")

    def numeric(value):
        numeric_keys = (
            "min",
            "max",
            "exact",
            "minimum",
            "preferred",
            "tolerance",
            "left",
            "right",
            "top",
            "bottom",
            "step",
        )
        if type(value) in (int, float):
            return value
        if not isinstance(value, dict):
            return None
        return {
            k: numeric(value[k])
            for k in numeric_keys
            if k in value and type(value[k]) in (int, float, dict)
        }

    page = []
    all_items = report["findings"]
    for i, f in enumerate(all_items[offset : offset + 25], offset):
        page.append(
            dict(
                ref="f" + str(i),
                check=f["expected"]["check"],
                units=f["units"],
                status=f["status"],
                severity=f["severity"],
                observed=numeric(f["observed"]),
                limits=numeric(f["expected"]),
            )
        )
    return dict(
        revision=report["revision"],
        decision=report["decision"],
        findings=page,
        next=offset + 25 if offset + 25 < len(all_items) else None,
    )
