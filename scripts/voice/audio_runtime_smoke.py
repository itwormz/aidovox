"""End-to-end smoke test of the AudioSocket call runtime (no phone call).

Starts the runtime with the real STT/LLM/TTS stack, connects a local AudioSocket
client, sends a synthesized question as 8 kHz frames and transcribes the agent's
reply. Prints the caller text and the agent text.

Usage:
    python scripts/voice/audio_runtime_smoke.py --data-dir DIR [--question "Hello"]
"""

from __future__ import annotations

import argparse
import asyncio
import time
from array import array
from pathlib import Path

from aidovox.calls.voice_runtime import VoiceCallRuntime, samples_from_pcm
from aidovox.config import Settings
from aidovox.storage.database import Database
from aidovox.telephony.audiosocket import (
    SAMPLE_RATE,
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    encode_frame,
    pcm_frames,
    resample_pcm16,
)
from aidovox.telephony.runtime import (
    DEFAULT_TTS_RATE,
    AudioSocketServer,
    pcm16_to_wav,
)
from aidovox.voice.service import VoiceService

REPO = Path(__file__).resolve().parents[2]
SILENCE_FRAMES = 70  # 1.4 s of silence to close the caller's utterance


async def collect_reply(port: int, question_8k: array) -> array:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(encode_frame(TYPE_UUID, bytes(16)))
    for frame in pcm_frames(question_8k):
        writer.write(encode_frame(TYPE_PCM_8K, frame))
    silence = array("h", [0] * 160)
    for _ in range(SILENCE_FRAMES):
        writer.write(encode_frame(TYPE_PCM_8K, silence.tobytes()))
    await writer.drain()

    buffer = FrameBuffer()
    collected = array("h")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and len(collected) < SAMPLE_RATE * 8:
        try:
            data = await asyncio.wait_for(reader.read(4096), timeout=2)
        except TimeoutError:
            if collected:
                break
            continue
        if not data:
            break
        for frame_type, payload in buffer.feed(data):
            if frame_type == TYPE_PCM_8K:
                collected.extend(samples_from_pcm(payload))
    writer.write(encode_frame(TYPE_TERMINATE))
    await writer.drain()
    writer.close()
    return collected


async def run(args: argparse.Namespace) -> int:
    settings = Settings(
        data_dir=Path(args.data_dir),
        secret_dir=Path(args.data_dir) / "secrets",
        artifact_dir=Path(args.data_dir) / "artifacts",
    )
    database = Database(settings.database_path)
    database.open()
    account = database.connection.execute("SELECT id FROM accounts LIMIT 1").fetchone()
    voice = VoiceService(database, settings.secret_dir)
    runtime = VoiceCallRuntime(voice, account["id"])
    server = AudioSocketServer("127.0.0.1", 0, runtime.factory)
    await server.start()
    port = server.sockets[0].getsockname()[1]
    try:
        spoken = samples_from_pcm(await voice.synthesize(account["id"], args.question, "pcm"))
        question_8k = resample_pcm16(spoken, DEFAULT_TTS_RATE, SAMPLE_RATE)
        reply_8k = await collect_reply(port, question_8k)
    finally:
        await server.stop()

    if not reply_8k:
        print("smoke: no audio returned")
        return 1
    heard = await voice.transcribe(
        account["id"],
        pcm16_to_wav(resample_pcm16(reply_8k, SAMPLE_RATE, DEFAULT_TTS_RATE), DEFAULT_TTS_RATE),
    )
    print(f"smoke: caller said  -> {args.question}")
    print(f"smoke: agent replied -> {heard}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    default_dir = str(REPO / ".local" / "instance")
    parser.add_argument("--data-dir", default=default_dir)
    parser.add_argument("--question", default="Hello, can you hear me?")
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
