"""Requests to models on the operator's computer, carried by an open AidoVox tab.

The server cannot reach a model behind a home router, but the operator's browser can. The
tab keeps a WebSocket to the server, runs the requests it receives with ``fetch`` and sends
the answers back in pieces. For the adapters it is an ordinary ``httpx`` transport.
"""

from __future__ import annotations

import asyncio
import base64
import itertools
import queue
import threading
from collections.abc import Iterator
from typing import Any

import httpx

# The browser sets these itself or does not let a page set them.
BROWSER_HEADERS = frozenset(
    {"accept-encoding", "connection", "content-length", "host", "transfer-encoding", "user-agent"}
)


class BrowserOffline(httpx.ConnectError):
    """No tab carries requests to the operator's computer right now."""


class BridgeLink:
    """One connected tab. Requests come from worker threads, answers from the event loop."""

    def __init__(self, session: str | None) -> None:
        self.session = session
        self.outbox: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()  # None: closed
        self._loop = asyncio.get_running_loop()
        self._ids = itertools.count(1)
        self._waiting: dict[int, queue.SimpleQueue[tuple[str, Any]]] = {}
        self._lock = threading.Lock()
        self._closed = False

    def ask(self, message: dict[str, Any]) -> tuple[int, queue.SimpleQueue[tuple[str, Any]]]:
        answers: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()
        with self._lock:
            if self._closed:
                raise BrowserOffline("the tab with the models is closed")
            number = next(self._ids)
            self._waiting[number] = answers
            self._loop.call_soon_threadsafe(self.outbox.put_nowait, {"id": number, **message})
        return number, answers

    def forget(self, number: int) -> None:
        """Stop a request nobody waits for any more; a finished one is already gone."""
        with self._lock:
            if self._waiting.pop(number, None) is not None and not self._closed:
                message = {"id": number, "cancel": True}
                self._loop.call_soon_threadsafe(self.outbox.put_nowait, message)

    def answer(self, number: int, kind: str, value: Any = None) -> None:
        """A piece of an answer from the tab; late pieces of a stopped request are dropped."""
        with self._lock:
            last = kind in ("end", "error")
            answers = self._waiting.pop(number, None) if last else self._waiting.get(number)
        if answers is not None:
            answers.put((kind, value))

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._loop.call_soon_threadsafe(self.outbox.put_nowait, None)
            self._closed = True
            waiting = list(self._waiting.values())
            self._waiting.clear()
        for answers in waiting:
            answers.put(("offline", None))


class _Body(httpx.SyncByteStream):
    def __init__(self, link: BridgeLink, number: int, answers, request: httpx.Request):
        self._link, self._number = link, number
        self._answers, self._request = answers, request

    def __iter__(self) -> Iterator[bytes]:
        while True:
            kind, value = next_piece(self._answers, self._request)
            if kind == "end":
                return
            if kind == "chunk":
                yield value

    def close(self) -> None:
        self._link.forget(self._number)


def next_piece(answers: queue.SimpleQueue, request: httpx.Request) -> tuple[str, Any]:
    patience = request.extensions.get("timeout", {}).get("read")
    try:
        kind, value = answers.get(timeout=patience)
    except queue.Empty:
        raise httpx.ReadTimeout("no answer from the tab", request=request) from None
    if kind == "offline":
        raise BrowserOffline("the tab with the models was closed", request=request)
    if kind == "error":
        raise httpx.ConnectError("the tab could not reach the model", request=request)
    return kind, value


class BridgeTransport(httpx.BaseTransport):
    """Finds the tab for each request, so a repeated one goes to the tab that came back."""

    def __init__(self, bridge: BrowserBridge, account_id: str):
        self._bridge, self._account_id = bridge, account_id

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:  # the answer arrives through this very loop, so waiting here would never end
            raise RuntimeError("bridge requests must run in a worker thread")
        body = request.read()
        link = self._bridge.link(self._account_id)
        if link is None:
            raise BrowserOffline("no tab carries requests to this computer")
        number, answers = link.ask(
            {
                "method": request.method,
                # The tab writes the rest of the address itself, so it stays on its computer.
                "host": request.url.host,
                "port": request.url.port or 80,
                "path": request.url.path,
                "query": request.url.query.decode("ascii"),
                "headers": {
                    name: value
                    for name, value in request.headers.items()
                    if name.lower() not in BROWSER_HEADERS
                },
                "body": base64.b64encode(body).decode("ascii") if body else None,
            }
        )
        try:
            kind, head = next_piece(answers, request)
            if kind != "head":
                raise httpx.RemoteProtocolError("an answer without a status", request=request)
        except BaseException:
            link.forget(number)
            raise
        return httpx.Response(
            head["status"],
            headers={"content-type": head["type"]} if head["type"] else {},
            stream=_Body(link, number, answers, request),
        )


class BrowserBridge:
    """The connected tab of each account.

    A tab of the same session replaces the old connection: after a network change the
    server may keep the dead one for a while. Another computer has to wait.
    """

    def __init__(self) -> None:
        self._links: dict[str, BridgeLink] = {}
        self._lock = threading.Lock()

    def connect(self, account_id: str, session: str | None = None) -> BridgeLink | None:
        """None if another computer already carries this account's requests."""
        with self._lock:
            old = self._links.get(account_id)
            if old is not None and old.session != session:
                return None
            link = self._links[account_id] = BridgeLink(session)
        if old is not None:
            old.close()
        return link

    def disconnect(self, account_id: str, link: BridgeLink) -> None:
        with self._lock:
            if self._links.get(account_id) is link:
                del self._links[account_id]
        link.close()

    def link(self, account_id: str) -> BridgeLink | None:
        with self._lock:
            return self._links.get(account_id)

    def connected(self, account_id: str) -> bool:
        return self.link(account_id) is not None

    def transport(self, account_id: str) -> BridgeTransport:
        return BridgeTransport(self, account_id)
