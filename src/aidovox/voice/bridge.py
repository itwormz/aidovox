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

    def __init__(self) -> None:
        self.outbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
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
            self._closed = True
            waiting = list(self._waiting.values())
            self._waiting.clear()
        for answers in waiting:
            answers.put(("offline", None))


class _Body(httpx.SyncByteStream):
    def __init__(self, transport: BridgeTransport, number: int, answers, request: httpx.Request):
        self._transport, self._number = transport, number
        self._answers, self._request = answers, request

    def __iter__(self) -> Iterator[bytes]:
        while True:
            kind, value = self._transport.next(self._answers, self._request)
            if kind == "end":
                return
            if kind == "chunk":
                yield value

    def close(self) -> None:
        self._transport.link.forget(self._number)


class BridgeTransport(httpx.BaseTransport):
    def __init__(self, link: BridgeLink | None):
        self._link = link

    @property
    def link(self) -> BridgeLink:
        if self._link is None:
            raise BrowserOffline("no tab carries requests to this computer")
        return self._link

    @staticmethod
    def next(answers: queue.SimpleQueue, request: httpx.Request) -> tuple[str, Any]:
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

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:  # the answer arrives through this very loop, so waiting here would never end
            raise RuntimeError("bridge requests must run in a worker thread")
        body = request.read()
        number, answers = self.link.ask(
            {
                "method": request.method,
                "url": str(request.url),
                "headers": {
                    name: value
                    for name, value in request.headers.items()
                    if name.lower() not in BROWSER_HEADERS
                },
                "body": base64.b64encode(body).decode("ascii") if body else None,
            }
        )
        try:
            kind, head = self.next(answers, request)
            if kind != "head":
                raise httpx.RemoteProtocolError("an answer without a status", request=request)
        except BaseException:
            self.link.forget(number)
            raise
        return httpx.Response(
            head["status"],
            headers={"content-type": head["type"]} if head["type"] else {},
            stream=_Body(self, number, answers, request),
        )


class BrowserBridge:
    """The connected tab of each account; the first one stays until it leaves."""

    def __init__(self) -> None:
        self._links: dict[str, BridgeLink] = {}
        self._lock = threading.Lock()

    def connect(self, account_id: str) -> BridgeLink | None:
        """None if another tab already carries this account's requests."""
        with self._lock:
            if account_id in self._links:
                return None
            link = self._links[account_id] = BridgeLink()
            return link

    def disconnect(self, account_id: str, link: BridgeLink) -> None:
        with self._lock:
            if self._links.get(account_id) is link:
                del self._links[account_id]
        link.close()

    def connected(self, account_id: str) -> bool:
        with self._lock:
            return account_id in self._links

    def transport(self, account_id: str) -> BridgeTransport:
        with self._lock:
            return BridgeTransport(self._links.get(account_id))
