"""Keypad tones on their way to the other side, digit by digit."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass


@dataclass
class KeypadJob:
    """Keypad tones on their way: ``sent`` digits are confirmed, one may be in flight."""

    keys: str
    task: asyncio.Future | None = None
    sent: int = 0
    in_flight: bool = False
    cancelled: bool = False  # checked before each digit: stop the rest of the sequence

    @classmethod
    def schedule(cls, keys: str, send: Callable[[KeypadJob], Coroutine]) -> KeypadJob:
        """Start ``send(job)`` in the background."""
        job = cls(keys)
        job.task = asyncio.create_task(send(job))
        return job

    async def wait(self, timeout: float) -> None:
        """Wait for the sequence; on a timeout cancel the rest and raise ``TimeoutError``."""
        if self.task is not None:
            await asyncio.wait_for(self.task, timeout)

    def begin(self) -> bool:
        """Start the next digit unless the sequence was stopped."""
        if self.cancelled:
            return False
        self.in_flight = True
        return True

    def played(self) -> None:
        self.in_flight = False
        self.sent += 1

    def failed(self, uncertain: bool) -> None:
        """The digit was rejected (not played) or its fate is unknown."""
        self.in_flight = uncertain

    def stop(self) -> tuple[int, bool]:
        """Stop the rest; the confirmed count and whether a digit may still have played."""
        self.cancelled = True
        return self.sent, self.in_flight


@dataclass(frozen=True)
class KeypadResult:
    sent: str  # digits confirmed as played
    uncertain: str = ""  # a digit whose fate is unknown after a timeout or a lost link

    def describe(self, keys: str) -> str:
        text = f"Only {self.sent or 'none'} of the keypad tones {keys} went through"
        if self.uncertain:
            text += f"; {self.uncertain} may or may not have been played"
        return text


class KeypadError(RuntimeError):
    """The operator's keypad tones stopped part-way; ``sent`` went through."""

    def __init__(self, result: KeypadResult):
        super().__init__("dtmf_failed")
        self.sent = result.sent
        self.uncertain = result.uncertain
