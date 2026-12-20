"""Local Asterisk smoke test: originate Local/s@test-dial and verify the runtime.

Runs the AudioSocket server in-process, originates a local (no PSTN) call through
AMI and waits for the runtime to accept the AudioSocket connection and speak the
greeting. Requires the packaged Asterisk container with the AudioSocket dialplan.

Usage:
    python scripts/voice/audio_runtime_asterisk_smoke.py --data-dir DIR [--seconds 20]
"""

from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

from aidovox.calls.voice_runtime import VoiceCallRuntime
from aidovox.config import Settings
from aidovox.storage.database import Database
from aidovox.telephony.ami import AmiClient
from aidovox.telephony.runtime import AudioSocketServer
from aidovox.voice.service import VoiceService

REPO = Path(__file__).resolve().parents[2]
PORT = 9092


def read_secret(secret_dir: Path, name: str) -> str:
    return (secret_dir / name).read_text(encoding="utf-8").strip()


async def run(args: argparse.Namespace) -> int:
    settings = Settings(
        data_dir=Path(args.data_dir),
        secret_dir=Path(args.data_dir) / "secrets",
        artifact_dir=Path(args.data_dir) / "artifacts",
    )
    database = Database(settings.database_path)
    database.open()
    account = database.connection.execute("SELECT id FROM accounts LIMIT 1").fetchone()
    turns: list[dict[str, str]] = []
    runtime = VoiceCallRuntime(
        VoiceService(database, settings.secret_dir),
        account["id"],
        greeting="Hello, this is a test call from AidoVox.",
        on_turn=turns.append,
    )
    connected = asyncio.Event()

    def factory(session):
        connected.set()
        return runtime.factory(session)

    server = AudioSocketServer("0.0.0.0", PORT, factory)
    await server.start()
    ami = AmiClient(
        "127.0.0.1",
        5038,
        read_secret(settings.secret_dir, "asterisk-ami-username"),
        read_secret(settings.secret_dir, "asterisk-ami-secret"),
        timeout=10,
    )
    try:
        response = await ami.action(
            "Originate", Channel="Local/s@test-dial", Async="true", Timeout="15000"
        )
        print(f"asterisk-smoke: originate {response.get('Response')}")
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline and not connected.is_set():
            await asyncio.sleep(0.25)
        await asyncio.sleep(3)
        for line in await ami.command("core show channels concise"):
            token = line.split("!")[0].split()[0] if line.strip() else ""
            if token.startswith(("Local/", "PJSIP/")):
                await ami.action("Hangup", Channel=token)
    finally:
        await server.stop()
    print(f"asterisk-smoke: connected={connected.is_set()} turns={len(turns)}")
    return 0 if connected.is_set() else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    default_dir = str(REPO / ".local" / "instance")
    parser.add_argument("--data-dir", default=default_dir)
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
