from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .audio import split_sentences


@dataclass
class TtsQueueResult:
    segments: list[bytes] = field(default_factory=list)
    interrupted: bool = False


class SegmentedTtsQueue:
    """Synthesizes text segment by segment and stops promptly on barge-in."""

    def __init__(
        self,
        synthesize: Callable[[str], Awaitable[bytes]],
        splitter: Callable[[str], list[str]] = split_sentences,
    ):
        self._synthesize = synthesize
        self._splitter = splitter

    async def run(self, text: str, should_stop: Callable[[], bool] | None = None) -> TtsQueueResult:
        stop = should_stop or (lambda: False)
        result = TtsQueueResult()
        for segment in self._splitter(text):
            if stop():
                result.interrupted = True
                break
            result.segments.append(await self._synthesize(segment))
            if stop():
                result.interrupted = True
                break
        return result
