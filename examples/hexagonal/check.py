"""Run an actual ASGI request without a network listener or an HTTP test client."""

import asyncio
import json

from .application import Review, ReviewDesign
from .main import app, policy


class Stub:
    def audit(self, content, format):
        return Review("approved", (), ())


async def request(data, fmt="svg"):
    events = []
    chunks = iter([(data[:10], True), (data[10:], False)])

    async def read():
        chunk, more = next(chunks)
        return dict(type="http.request", body=chunk, more_body=more)

    async def send(event):
        events.append(event)

    await app(
        dict(
            type="http",
            method="POST",
            scheme="http",
            http_version="1.1",
            path="/designs/review/" + fmt,
            headers=[],
            query_string=b"",
        ),
        read,
        send,
    )
    return events[0]["status"], json.loads(events[-1]["body"])


async def main():
    assert ReviewDesign(Stub())(b"x", "svg").decision == "approved"
    raw = (policy / "front.svg").read_bytes()
    status, data = await request(raw)
    print(status, data)
    assert status == 200 and data["decision"] == "blocked"
    assert data["failures"] == ["position/group42"] and len(data["proposals"]) == 1
    assert (await request(raw + b" "))[1]["decision"] == "needs_review"
    assert (await request(b"invalid"))[0] == 422
    assert (await request(b""))[0] == 422
    assert (await request(b"x" * (8 * 1024 * 1024 + 1)))[0] == 413
    assert (await request(raw, "exe"))[0] == 422
    print("Silk FastAPI port and adapter OK")


if __name__ == "__main__":
    asyncio.run(main())
