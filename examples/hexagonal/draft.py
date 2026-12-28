"""Application port and single-process draft store for the local demo."""
from dataclasses import dataclass
from threading import Lock
from typing import Protocol
from uuid import uuid4


class Conflict(Exception):
    pass


class DraftEngine(Protocol):
    def initial(self) -> dict: ...
    def inspect(self, document: dict) -> dict: ...


@dataclass(frozen=True)
class Draft:
    version: str
    state: dict
    report: dict


class Drafts:
    def __init__(self, engine: DraftEngine):
        self.engine = engine
        self.lock = Lock()
        self.current = self._build("Tarjeta", engine.initial())

    def _build(self, name: str, document: dict) -> Draft:
        result = self.engine.inspect(document)
        state = dict(name=name, index=0, sel=None, **result["snapshot"])
        return Draft(uuid4().hex, state, result["report"])

    def read(self) -> Draft:
        with self.lock:
            return self.current

    def save(self, version: str, name: str, document: dict) -> Draft:
        if version != self.read().version:
            raise Conflict
        candidate = self._build(name, document)
        with self.lock:
            if version != self.current.version:
                raise Conflict
            self.current = candidate
            return candidate
