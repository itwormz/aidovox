from __future__ import annotations

import base64
import time
from collections.abc import Callable

from .contracts import LoopbackView
from .queue import SegmentedTtsQueue
from .service import VoiceService


class VoiceLoopback:
    """Diagnostic audio loopback: STT -> LLM -> segmented TTS, no telephony."""

    def __init__(
        self,
        voice: VoiceService,
        system_prompt: Callable[[str], str],
        clock: Callable[[], float] = time.time,
    ):
        self.voice = voice
        self.system_prompt = system_prompt
        self.clock = clock

    async def run(
        self,
        account_id: str,
        audio: bytes,
        should_stop: Callable[[], bool] | None = None,
    ) -> LoopbackView:
        start = self.clock()
        transcript = await self.voice.transcribe(account_id, audio)
        stt_done = self.clock()
        reply = await self.voice.chat(
            account_id,
            [
                {"role": "system", "content": self.system_prompt(account_id)},
                {"role": "user", "content": transcript},
            ],
        )
        llm_done = self.clock()
        queue = SegmentedTtsQueue(lambda text: self.voice.synthesize(account_id, text, "mp3"))
        result = await queue.run(reply, should_stop)
        tts_done = self.clock()
        return LoopbackView(
            transcript=transcript,
            reply=reply,
            audio_base64=base64.b64encode(b"".join(result.segments)).decode("ascii"),
            segments=len(result.segments),
            interrupted=result.interrupted,
            stt_ms=round((stt_done - start) * 1000, 1),
            llm_ms=round((llm_done - stt_done) * 1000, 1),
            tts_ms=round((tts_done - llm_done) * 1000, 1),
            total_ms=round((tts_done - start) * 1000, 1),
        )
