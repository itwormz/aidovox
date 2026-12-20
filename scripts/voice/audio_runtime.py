"""Run the AudioSocket call runtime against the app's active STT/LLM/TTS stack.

Asterisk connects here with the ``AudioSocket()`` dialplan application; each
channel gets a ``CallRuntime`` that transcribes the caller, asks the LLM and
speaks the answer back.

Usage:
    python scripts/voice/audio_runtime.py --data-dir DIR [--host 0.0.0.0] [--port 9092]
                                    [--greeting "Hello"] [--max-seconds 300]
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
from pathlib import Path

from aidovox.calls.dialogue import TaskDialogue
from aidovox.calls.voice_runtime import VoiceCallRuntime
from aidovox.config import Settings
from aidovox.storage.database import Database
from aidovox.tasks.schema import TaskDocument
from aidovox.telephony.runtime import AudioSocketServer
from aidovox.voice.service import VoiceService

REPO = Path(__file__).resolve().parents[2]


def build_runtime(args: argparse.Namespace) -> VoiceCallRuntime:
    settings = Settings(
        data_dir=Path(args.data_dir),
        secret_dir=Path(args.data_dir) / "secrets",
        artifact_dir=Path(args.data_dir) / "artifacts",
    )
    database = Database(settings.database_path)
    database.open()
    account = database.connection.execute("SELECT id FROM accounts LIMIT 1").fetchone()
    if account is None:
        raise SystemExit("audio-runtime: no account in the database")
    voice = VoiceService(database, settings.secret_dir)

    def log_turn(turn: dict[str, str]) -> None:
        print(f"audio-runtime: {turn['role']}: {turn['text']}", flush=True)

    dialogue = TaskDialogue(TaskDocument.from_yaml(Path(args.task))) if args.task else None
    return VoiceCallRuntime(
        voice,
        account["id"],
        greeting=args.greeting,
        max_seconds=args.max_seconds,
        on_turn=log_turn,
        dialogue=dialogue,
    )


async def serve(server: AudioSocketServer) -> None:
    await server.start()
    print(f"audio-runtime: listening on {server.host}:{server.port}")
    try:
        await asyncio.Event().wait()
    finally:
        await server.stop()


def main() -> int:
    parser = argparse.ArgumentParser()
    default_dir = str(REPO / ".local" / "instance")
    parser.add_argument("--data-dir", default=default_dir)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9092)
    parser.add_argument("--greeting", default=None)
    parser.add_argument("--task", default=None, help="task YAML used for the dialogue prompt")
    parser.add_argument("--max-seconds", type=float, default=300.0)
    args = parser.parse_args()
    runtime = build_runtime(args)

    def factory(session):
        print("audio-runtime: session connected", flush=True)
        return runtime.factory(session)

    server = AudioSocketServer(args.host, args.port, factory)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(server))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
