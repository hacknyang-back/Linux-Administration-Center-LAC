"""gzip for the web app (static files, large JSON), except for the answers that carry the session's CSRF token.

Why: LAC listens on 127.0.0.1 and is used remotely through an SSH tunnel or Tailscale Serve. JS and CSS are 360 KB uncompressed (about
100 KB gzipped), `/api/packages/installed` 325 KB, `/api/processes` 77 KB and polled every 5 s: on a slow link that is the page load
(measured in docs/PERFORMANCE.md). Cost: 0.5 to 2 ms of CPU per large answer at level 5; locally the browser sees no difference.

Starlette's middleware already leaves out what is compressed (woff2, png, zip, event streams) and streams partial responses (206) as they
are. Level 5 is the knee of the curve (level 9 costs 3 times as much for 1 % more). Answers below 1 KB are not compressed.

BREACH: compressing a response that contains a secret together with attacker-influenced text lets an observer of the *sizes* guess the
secret. The CSRF token travels in the answers of /api/login and /api/setup only; these and the others about the session are never compressed,
whatever their size, so a later change that makes them bigger cannot open that door.
"""
from __future__ import annotations

from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

SECRET_PATHS = frozenset({"/api/session", "/api/login", "/api/setup", "/api/password"})


class SafeGZip:
    def __init__(self, app: ASGIApp, minimum_size: int = 1024, compresslevel: int = 5):
        self.plain = app
        self.gzip = GZipMiddleware(app, minimum_size=minimum_size, compresslevel=compresslevel,
                                   exclude_content_types=("application/octet-stream", "application/gzip", "application/x-gzip", "application/zip",
                                                          "audio/*", "font/woff", "font/woff2", "image/avif", "image/gif", "image/jpeg",
                                                          "image/png", "image/webp", "text/event-stream", "video/*"))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("path") not in SECRET_PATHS:
            await self.gzip(scope, receive, send)
        else:
            await self.plain(scope, receive, send)
