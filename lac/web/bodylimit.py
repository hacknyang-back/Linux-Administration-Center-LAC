"""How much a request may send. FastAPI reads a body whole, before a route has looked at it, so without a limit one login request of
600 MB takes gigabytes of memory, and nobody has to be logged in for that."""
from __future__ import annotations

from fastapi import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

OPEN_PATHS = {"/api/login", "/api/setup"}       # answered without a session
OPEN_LIMIT = 16 * 1024
LIMIT = 8 * 1024 * 1024                         # editor.save_text: up to 1 MiB of text, six times that at worst as JSON; the helper takes 8 MB too


class BodyLimit:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit, got = OPEN_LIMIT if scope["path"] in OPEN_PATHS else LIMIT, 0

        async def limited() -> Message:
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))        # counted while it arrives: Content-Length may be missing or wrong
            if got > limit:
                raise HTTPException(413, "request too large")        # FastAPI passes this one on as the answer
            return message
        await self.app(scope, limited, send)
