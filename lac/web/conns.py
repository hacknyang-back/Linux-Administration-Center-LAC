"""Connections that never ask for anything. uvicorn closes an idle connection only after its first answer; one that stays silent is
kept for ever, and some 1,000 of them use up the files a service may have open: then nobody gets in."""
from __future__ import annotations

import resource

from uvicorn.protocols.http.auto import AutoHTTPProtocol

FIRST_REQUEST = 20          # seconds until the first request must have arrived (its headers)
OPEN_FILES = 8192


class Protocol(AutoHTTPProtocol):
    _first = None

    def connection_made(self, transport) -> None:
        super().connection_made(transport)
        self._first = self.loop.call_later(FIRST_REQUEST, self._silent)

    def _silent(self) -> None:
        # a WebSocket has taken the connection over: its own protocol watches it
        if self.cycle is None and self.transport.get_protocol() is self:
            self.transport.close()

    def connection_lost(self, exc) -> None:
        if self._first:
            self._first.cancel()
        super().connection_lost(exc)


def raise_file_limit() -> None:
    """The soft limit is 1,024 for a user service; the hard one is far higher."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    want = OPEN_FILES if hard == resource.RLIM_INFINITY else min(OPEN_FILES, hard)
    if soft != resource.RLIM_INFINITY and soft < want:
        resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
