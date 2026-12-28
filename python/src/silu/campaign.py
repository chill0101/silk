"""Resumable campaigns. Fingerprints exclude only the pagination controls."""

from copy import deepcopy
from hashlib import sha256
from struct import pack

from .engine import execute


def fingerprint(job):
    digest = sha256(b"campaign/1")

    def add(value):
        if isinstance(value, dict):
            digest.update(b"{")
            for k in sorted(value):
                add(k)
                add(value[k])
            digest.update(b"}")
        elif isinstance(value, (list, tuple)):
            digest.update(b"[")
            for item in value:
                add(item)
            digest.update(b"]")
        elif isinstance(value, str):
            data = value.encode()
            digest.update(b"s" + pack(">Q", len(data)))
            digest.update(data)
        elif value is None or isinstance(value, bool):
            digest.update(b"n" if value is None else b"t" if value else b"f")
        else:
            digest.update(b"d" + pack(">d", value or 0))

    add({k: v for k, v in job.items() if k not in ("offset", "limit", "resume")})
    return digest.hexdigest()


def campaign_pages(job, *, cancelled=None):
    """Iterate over bounded pages until completion, cancellation or an error."""
    request = deepcopy(job)
    while cancelled is None or not cancelled():
        page = execute("campaign/run", request)
        offset = page["next"]
        request["resume"] = page["fingerprint"]
        yield page
        if offset is None:
            break
        request["offset"] = offset
