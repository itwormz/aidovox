"""What went wrong in a conversation, noted while the call is on.

Only the kind and the turn are kept, never the words, so the list can outlive a deleted
transcript. Kinds: ``unheard``, ``reask``, ``repeated``, ``hurried``, ``slow``, ``hint``,
``takeover`` and the operator alerts (``code``, ``holder``, ``ai_refused``, ``question``,
``service``).
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable
from difflib import SequenceMatcher

# The pause the other side hears, counted from their last word.
SLOW_MS = 2000
SAME_REPLY = 0.85
MIN_REPLY = 25  # shorter replies ("Yes, thank you.") are repeated in any conversation
COMPARED = 8

_ASKS_AGAIN = re.compile(
    r"\bповтори(те|ть)?\b|\bне (рас)?слыш(у|но|ал|ала)\b|\bплохо (вас |тебя )?слыш"
    r"|\bне понял[аи]?\b|\bчто вы (сейчас )?сказали\b|\bкак вы сказали\b"
    r"|\bповторіть\b|\bне (по|роз)?чу(ю|в|ла|ти)\b|\bне зрозумі"
    r"|\b(repeat|say) (that|it|this)\b|\bpardon\b|\bcan(no|')?t hear\b|\bwhat was that\b"
    r"|\bdid(n't| not) (catch|hear|understand|get) (that|you|it)\b"
    r"|\brepit[ea]\b|\brepetir\b|\bno (le |te |se |la |lo )?(oigo|escucho|oye|entiend|entend)",
    re.IGNORECASE,
)
_WHOLE_PHRASES = {"что", "чего", "что что", "що", "what", "qué", "cómo", "mande"}
_WHOLE_QUESTIONS = {"а", "как", "простите", "извините", "алло", "вибачте"} | {
    "sorry", "excuse me", "perdón", "perdone", "disculpe",
}  # fmt: skip


def asks_again(text: str) -> bool:
    """True when the other side did not hear or understand the assistant."""
    words = " ".join(re.findall(r"\w+", text.lower()))
    if words in _WHOLE_PHRASES or ("?" in text and words in _WHOLE_QUESTIONS):
        return True
    return _ASKS_AGAIN.search(text.replace("’", "'")) is not None


def slowest_stage(metrics: dict) -> str:
    """The stage that took most of the pause; the voice takes what the others left."""
    pause = metrics["segment_to_first_pcm_ms"]
    stt = min(metrics.get("stt_ms", 0), pause)
    llm = min(metrics.get("llm_ms", 0), pause - stt)
    times = {"stt": stt, "llm": llm, "tts": pause - stt - llm}
    return max(times, key=times.__getitem__)


class IssueLog:
    """Collects the issues of one call."""

    def __init__(self) -> None:
        self.items: list[dict[str, object]] = []
        self._replies: deque[str] = deque(maxlen=COMPARED)
        self._save: Callable[[list[dict]], None] | None = None

    def add(self, kind: str, turn: int, **more: object) -> None:
        self.items.append({"kind": kind, "turn": turn, **more})
        if self._save is not None:
            self._save(self.items)

    def close(self, save: Callable[[list[dict]], None]) -> None:
        """Save the issues of a finished call, and again if its last requests add one."""
        self._save = save
        save(self.items)

    def heard(self, text: str, turn: int) -> None:
        """A phrase of a person. "Hello?" right after answering is not a complaint."""
        if turn > 1 and asks_again(text):
            self.add("reask", turn)

    def said(self, text: str, turn: int) -> None:
        reply = text.strip().lower()
        if len(reply) < MIN_REPLY:
            return
        if any(SequenceMatcher(None, old, reply).ratio() > SAME_REPLY for old in self._replies):
            self.add("repeated", turn)
        self._replies.append(reply)

    def answered(self, metrics: dict) -> int:
        """Note a slow reply; returns the pause the other side heard, in ms."""
        pause = metrics["segment_to_first_pcm_ms"] + metrics.get("silence_ms", 0)
        if pause > SLOW_MS:
            self.add("slow", metrics.get("turn", 0), stage=slowest_stage(metrics))
        return pause
