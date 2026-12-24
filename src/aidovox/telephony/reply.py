"""One reply of the assistant: what the model decided and how it is being spoken."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SpokenReply:
    text: str
    end_call: bool = False
    dtmf: str = ""
    # What the other side is: "person", "ivr" or "hold"; empty when unknown.
    line: str = ""
    # A remark for the operator only; never spoken.
    note: str = ""
    # How the call ended up (one of ``OUTCOMES``) and what was learned.
    outcome: str = ""
    result: Mapping[str, object] | None = None
    # Asks the operator to step in (one of ``ALERTS``).
    alert: str = ""
    # The other side went on talking: say nothing and answer the whole phrase later.
    held_back: bool = False


@dataclass
class ReplySpeech:
    """A reply that is spoken part by part while the model is still writing it."""

    epoch: int
    asked: float  # when the model got the request
    pauses: int  # the operator's pauses before this reply
    metrics: dict = field(default_factory=dict)
    text: str = ""
    first: str = ""  # the part the playback starts with
    voiced: str = ""  # the parts whose sound is ready
    end_call: bool = False
    parts: asyncio.Queue[str | None] = field(default_factory=asyncio.Queue)
    task: asyncio.Task | None = None  # speaks the parts
    error: Exception | None = None
    audible: bool = False  # its first sound is on the way to the other side
    dropped: bool = False  # they went on talking before that sound
    sounded: bool = False  # its first frame was handed off for playback
    when_heard: Callable[[], None] | None = None
    settled: asyncio.Event = field(default_factory=asyncio.Event)

    def begin(self, continuing: bool) -> bool:
        """Called with the first sound ready; False drops the reply."""
        self.audible, self.dropped = not continuing, continuing
        self.settled.set()
        return self.audible

    def heard(self) -> str:
        """The beginning that was spoken: whole parts, or the first one as soon as it starts."""
        return (self.voiced or self.first).strip() if self.audible else ""

    def note_sound(self) -> None:
        self.sounded = True
        if self.when_heard is not None:
            self.when_heard()

    def tell_when_heard(self, tell: Callable[[], None]) -> None:
        """Call ``tell`` once any of the reply plays: now, with its first frame, or never."""
        if self.sounded:
            tell()
        else:
            self.when_heard = tell

    async def went_ahead(self) -> bool:
        """Wait for the first sound; False if the reply was dropped instead."""
        await self.settled.wait()
        return not self.dropped

    def add(
        self,
        text: str,
        speak: Callable[..., Awaitable[None]],
        clock: Callable[[], float],
        continuing: Callable[[], bool],
    ) -> None:
        """Speak ``text`` after the earlier parts; the first part starts the playback."""
        if self.task is None:
            self.metrics["llm_ms"] = round((clock() - self.asked) * 1000)
            self.task = asyncio.create_task(self._run(speak, continuing))
        self.text += text
        self.parts.put_nowait(text)

    async def _run(
        self, speak: Callable[..., Awaitable[None]], continuing: Callable[[], bool]
    ) -> None:
        try:
            await speak(
                self._written(),
                metrics=self.metrics,
                epoch=self.epoch,
                end_call=lambda: self.end_call,
                begin=lambda: self.begin(continuing()),
                on_sound=self.note_sound,
            )
        except Exception as error:  # noqa: BLE001 - raised again by the turn
            self.error = error
        finally:
            self.settled.set()

    async def _written(self) -> AsyncGenerator[str]:
        while (part := await self.parts.get()) is not None:
            self.first = self.first or part
            yield part
            self.voiced += part
            # Synthesized. Without any sound there is nothing to wait for either.
            self.settled.set()

    def cancel(self) -> None:
        self.settled.set()  # a task cancelled before its start would not do it
        if self.task is not None:
            self.task.cancel()

    async def close(self) -> None:
        """No more parts; wait until everything is synthesized."""
        if self.task is not None:
            self.parts.put_nowait(None)
            try:
                await self.task
            except asyncio.CancelledError:
                this = asyncio.current_task()
                if this is None or this.cancelling():
                    raise  # not only the speech: whoever waits for it was cancelled too

    async def finish(self, answer: str, end_call: bool) -> None:
        """Speak what is left of the whole ``answer``."""
        if answer.startswith(self.text) and answer != self.text:
            self.parts.put_nowait(answer[len(self.text) :])
        self.end_call = end_call
        await self.close()
        if self.error is not None:
            raise self.error
