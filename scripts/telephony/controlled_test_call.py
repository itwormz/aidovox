"""Controlled PSTN test call through the registered SIP endpoint.

Gate: explicit ``--confirm``, E.164 destination, registered SIP endpoint and the
app SIP profile present. Originates exactly one call, waits at most ``--seconds``,
then hangs up any remaining channel. Prints a safe summary (no secrets).

Usage:
    python scripts/telephony/controlled_test_call.py --destination "+<E164>" --dry-run
    python scripts/telephony/controlled_test_call.py --destination "+<E164>" --confirm
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

from aidovox.telephony.ami import AmiClient, AmiError

REPO = Path(__file__).resolve().parents[2]
E164 = re.compile(r"^\+[1-9]\d{6,14}$")


def read_secret(secret_dir: Path, name: str) -> str | None:
    path = secret_dir / name
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


def sip_profile(database: Path) -> tuple[str, str] | None:
    if not database.is_file():
        return None
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute("SELECT name, caller_id FROM sip_profiles LIMIT 1").fetchone()
    finally:
        connection.close()
    return (row["name"], row["caller_id"]) if row else None


def channels(output: list[str]) -> list[str]:
    names: list[str] = []
    for line in "\n".join(output).splitlines():
        token = line.split("!")[0].split()[0] if line.strip() else ""
        if token.startswith(("PJSIP/", "Local/")):
            names.append(token)
    return names


async def run(
    secret_dir: Path,
    destination: str,
    endpoint: str,
    caller_id: str,
    seconds: int,
    *,
    audio: bool = False,
    runtime: str = "172.17.0.1:9092",
) -> int:
    client = AmiClient(
        "127.0.0.1",
        5038,
        read_secret(secret_dir, "asterisk-ami-username") or "",
        read_secret(secret_dir, "asterisk-ami-secret") or "",
        timeout=10,
    )
    try:
        registrations = "\n".join(await client.command("pjsip show registrations"))
    except AmiError as error:
        print(f"test-call: AMI unreachable ({error})")
        return 1
    if "Registered" not in registrations:
        print("test-call: SIP endpoint is not registered")
        return 1
    print("gate: registered=yes, confirm=yes, limit=1")

    if audio:
        application, data = "AudioSocket", f"{uuid.uuid4()},{runtime}"
        print(f"test-call: AI audio runtime at {runtime}")
    else:
        application, data = "Wait", str(seconds)

    response = await client.action(
        "Originate",
        Channel=f"PJSIP/{destination}@{endpoint}",
        Application=application,
        Data=data,
        Timeout="20000",
        Async="true",
        CallerID=caller_id,
    )
    if response.get("Response") != "Success":
        print(f"test-call: originate failed ({response.get('Message', 'error')})")
        return 1
    print("test-call: originate queued; waiting for completion")

    deadline = time.time() + seconds + 30
    while time.time() < deadline:
        await asyncio.sleep(3)
        try:
            active = channels(await client.command("core show channels concise"))
        except AmiError:
            active = []
        if not active:
            break
    try:
        for name in channels(await client.command("core show channels concise")):
            await client.action("Hangup", Channel=name)
    except AmiError:
        pass
    print("test-call: finished; check Telnyx CDR and cost for this attempt")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", required=True)
    parser.add_argument("--seconds", type=int, default=15)
    default_dir = os.environ.get("AIDOVOX_DATA_DIR", str(REPO / ".local" / "instance"))
    parser.add_argument("--data-dir", default=default_dir)
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--audio", action="store_true", help="connect the AI runtime via AudioSocket"
    )
    parser.add_argument("--runtime", default="172.17.0.1:9092")
    args = parser.parse_args()
    if not E164.fullmatch(args.destination):
        print("test-call: destination must be E.164 (plus and digits)")
        return 1
    data_dir = Path(args.data_dir)
    profile = sip_profile(data_dir / "aidovox.sqlite3")
    if profile is None:
        print("test-call: no SIP profile configured")
        return 1
    endpoint, caller_id = profile
    if args.dry_run:
        mode = "AI audio (AudioSocket)" if args.audio else "wait-only"
        print(f"plan: originate via endpoint={endpoint}, seconds={args.seconds}, mode={mode}")
        print("dry-run; re-run with --confirm to place the call")
        return 0
    if not args.confirm:
        print("test-call: refusing to call without --confirm")
        return 1
    return asyncio.run(
        run(
            data_dir / "secrets",
            args.destination,
            endpoint,
            caller_id,
            args.seconds,
            audio=args.audio,
            runtime=args.runtime,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
