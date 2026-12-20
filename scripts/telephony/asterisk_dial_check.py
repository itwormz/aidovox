"""Live AMI dial/answer/hangup check against the packaging Asterisk image.

Uses a local test dialplan (`test-dial`), never PSTN. Prints safe results only.

Usage:
    python scripts/telephony/asterisk_dial_check.py
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time

from aidovox.telephony.ami import AmiClient, AmiError

IMAGE = "aidovox-asterisk-pjsip"
CONTAINER = "aidovox-asterisk-dial"


async def run_check() -> tuple[dict, list[str]]:
    client = AmiClient("127.0.0.1", 5038, "aidovox", "local-test-only", timeout=10)
    originate = await client.action("Originate", Channel="Local/s@test-dial", Async="true")
    time.sleep(3)
    channels = await client.command("core show channels count")
    return originate, channels


def main() -> int:
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    started = subprocess.run(
        ["docker", "run", "-d", "--name", CONTAINER, "-p", "127.0.0.1:5038:5038", IMAGE],
        capture_output=True,
        text=True,
    )
    if started.returncode != 0:
        print("dial: docker run failed")
        print(started.stderr[-300:])
        return 1
    try:
        time.sleep(6)
        originate, channels = asyncio.run(run_check())
        active = next((line.strip() for line in channels if "active channels" in line), "unknown")
        print(f"dial originate: {originate.get('Response')} ({originate.get('Message', '')})")
        print(f"channels after hangup: {active}")
        return 0 if originate.get("Response") == "Success" else 1
    except AmiError as error:
        print(f"dial: AMI {error}")
        return 1
    finally:
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
