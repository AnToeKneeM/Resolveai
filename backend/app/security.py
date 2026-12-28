"""Protections that apply to every request, whatever the route."""
import time
from collections import defaultdict, deque
from threading import Lock

from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException

MAX_BODY_BYTES = 64 * 1024

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}
# Only our own scripts may run, and no other site may frame us.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


class SecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        received = 0

        async def limited_receive():
            # Count real bytes, because a Content-Length header can be missing or wrong.
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY_BYTES:
                raise HTTPException(413, "Request is too large.")
            return message

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(HEADERS)
                # The /docs page loads its scripts from a public CDN.
                if path not in ("/docs", "/redoc"):
                    headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
                if path.startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, limited_receive, send_with_headers)


class RateLimiter:
    """At most `limit` events per person in any 60 seconds.

    Kept in memory, so it covers one server process. Several would need a shared store.
    """

    def __init__(self, limit: int, clock=time.monotonic):
        self.limit = limit
        self.clock = clock
        self.events: dict[int, deque[float]] = defaultdict(deque)
        self.lock = Lock()  # requests run in parallel threads

    def allow(self, person_id: int) -> bool:
        with self.lock:
            now, events = self.clock(), self.events[person_id]
            while events and events[0] <= now - 60:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True
