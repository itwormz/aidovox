"""Live Telnyx SIP registration check via a PJSIP-enabled Asterisk container.

Reads SIP credentials from the owner-only secret directory, generates PJSIP config,
runs `packaging/asterisk` (PJSIP build), queries AMI for the registration state and
prints a safe summary. Credentials are never printed.

Usage:
    python scripts/telephony/telnyx_registration_check.py [--host sip.telnyx.com] [--timeout 30]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import subprocess
import tempfile
import time
from pathlib import Path

from aidovox.telephony.ami import AmiClient, AmiError
from aidovox.telephony.pjsip import GenericSipProfile, write_pjsip_configs

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
IMAGE = "aidovox-asterisk-pjsip"
CONTAINER = "aidovox-asterisk-registration"


def read_secret(name: str) -> str | None:
    path = SECRET_DIR / name
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


async def registration_output() -> str:
    client = AmiClient("127.0.0.1", 5038, "aidovox", "local-test-only", timeout=10)
    return "\n".join(await client.command("pjsip show registrations"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="sip.telnyx.com")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()
    username = read_secret("telnyx-sip-username")
    password = read_secret("telnyx-sip-password")
    ani = read_secret("telnyx-ani")
    if not username or not password:
        print("telnyx: missing SIP credentials in secret storage")
        return 1
    profile = GenericSipProfile(
        name="aidovox",
        host=args.host,
        port=5060,
        username=username,
        caller_id=ani or username,
    )
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    with tempfile.TemporaryDirectory() as directory:
        configs = write_pjsip_configs(Path(directory), profile, password)
        started = subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                CONTAINER,
                "-p",
                "127.0.0.1:5038:5038",
                "-v",
                f"{configs['pjsip']}:/etc/asterisk/pjsip.conf:ro",
                "-v",
                f"{configs['secrets']}:/etc/asterisk/pjsip_secrets.conf:ro",
                IMAGE,
            ],
            capture_output=True,
            text=True,
        )
        if started.returncode != 0:
            print("telnyx: docker run failed")
            print(started.stderr[-400:])
            return 1
        output = ""
        try:
            deadline = time.time() + args.timeout
            while time.time() < deadline:
                time.sleep(3)
                try:
                    output = asyncio.run(registration_output())
                except AmiError:
                    continue
                if "Registered" in output or "No objects found" in output:
                    break
        finally:
            logs = subprocess.run(
                ["docker", "logs", CONTAINER], capture_output=True, text=True
            ).stderr
            subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    state = (
        "registered"
        if "Registered" in output
        else ("not_configured" if "No objects found" in output else "unregistered")
    )
    print(f"telnyx registration: {state}")
    for line in output.splitlines():
        if "aidovox" in line:
            print(f"  {line.strip()}")
    if state != "registered" and logs:
        print("asterisk log tail:")
        print("\n".join(logs.strip().splitlines()[-6:]))
    return 0 if state == "registered" else 1


if __name__ == "__main__":
    raise SystemExit(main())
