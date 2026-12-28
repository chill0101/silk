from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Review:
    decision: str
    failures: tuple[str, ...]
    proposals: tuple[str, ...]


class InvalidDesign(Exception):
    pass


class Auditor(Protocol):
    def audit(self, content: bytes, format: str) -> Review: ...


@dataclass(frozen=True)
class ReviewDesign:
    auditor: Auditor

    def __call__(self, content: bytes, format: str) -> Review:
        if not content:
            raise InvalidDesign("EMPTY")
        return self.auditor.audit(content, format)
