"""Run a persistent PJSIP Asterisk for the app's SIP profile (registration + AMI).

Reads the app data directory, ensures AMI credentials exist in the app secret
directory, mounts the app-generated PJSIP configs and runs the packaging/asterisk
image with AMI published on host loopback. Idempotent: re-running recreates the
container with the current configs. Credentials are never printed.

Usage:
    python scripts/telephony/asterisk_runtime.py [--data-dir DIR] [--stop]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import secrets
import subprocess
import time
from pathlib import Path

from aidovox.telephony.ami import AmiClient, AmiError

REPO = Path(__file__).resolve().parents[2]
IMAGE = "aidovox-asterisk-pjsip"
CONTAINER = "aidovox-asterisk"
AMI_USER = "aidovox"


def write_private(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, value.encode())
    finally:
        os.close(descriptor)
    os.chmod(path, 0o600)


def ensure_secret(secret_dir: Path, name: str, value: str) -> str:
    path = secret_dir / name
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    write_private(path, value)
    return value


def run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(list(command), capture_output=True, text=True)


def build_image() -> bool:
    if run("docker", "image", "inspect", IMAGE).returncode == 0:
        return True
    built = run("docker", "build", "-t", IMAGE, str(REPO / "packaging" / "asterisk"))
    if built.returncode != 0:
        print("asterisk: image build failed")
        print(built.stderr[-400:])
        return False
    return True


async def registration_state() -> str:
    secret_dir = Path(os.environ["PC_AMI_SECRET_DIR"])
    user = (secret_dir / "asterisk-ami-username").read_text(encoding="utf-8").strip()
    secret = (secret_dir / "asterisk-ami-secret").read_text(encoding="utf-8").strip()
    client = AmiClient("127.0.0.1", 5038, user, secret, timeout=10)
    output = "\n".join(await client.command("pjsip show registrations"))
    if "Registered" in output:
        return "registered"
    if "No objects found" in output:
        return "not_configured"
    return "unregistered"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("AIDOVOX_DATA_DIR", str(REPO / ".local" / "instance")),
    )
    parser.add_argument("--stop", action="store_true", help="stop and remove the container")
    args = parser.parse_args()
    if args.stop:
        run("docker", "rm", "-f", CONTAINER)
        print("asterisk: stopped")
        return 0

    data_dir = Path(args.data_dir)
    secret_dir = data_dir / "secrets"
    pjsip_dir = next(
        (path.parent for path in (data_dir / "artifacts" / "asterisk").glob("*/pjsip.conf")),
        None,
    )
    if pjsip_dir is None:
        print("asterisk: no SIP profile configured (save one in Telephony first)")
        return 1
    ensure_secret(secret_dir, "asterisk-ami-username", AMI_USER)
    secret = ensure_secret(secret_dir, "asterisk-ami-secret", secrets.token_hex(24))
    runtime = data_dir / "artifacts" / "asterisk" / "runtime"
    write_private(
        runtime / "manager.conf",
        "[general]\nenabled=yes\nwebenabled=no\nport=5038\nbindaddr=0.0.0.0\n"
        "displayconnects=no\n\n"
        f"[{AMI_USER}]\nsecret={secret}\nread=all\nwrite=all\n",
    )
    if not build_image():
        return 1
    run("docker", "rm", "-f", CONTAINER)
    started = run(
        "docker",
        "run",
        "-d",
        "--name",
        CONTAINER,
        "--restart",
        "unless-stopped",
        "-p",
        "127.0.0.1:5038:5038",
        "-v",
        f"{runtime / 'manager.conf'}:/etc/asterisk/manager.conf:ro",
        "-v",
        f"{pjsip_dir / 'pjsip.conf'}:/etc/asterisk/pjsip.conf:ro",
        "-v",
        f"{pjsip_dir / 'pjsip_secrets.conf'}:/etc/asterisk/pjsip_secrets.conf:ro",
        IMAGE,
    )
    if started.returncode != 0:
        print("asterisk: docker run failed")
        print(started.stderr[-400:])
        return 1
    os.environ["PC_AMI_SECRET_DIR"] = str(secret_dir)
    deadline = time.time() + 30
    state = "unreachable"
    while time.time() < deadline:
        time.sleep(3)
        try:
            state = asyncio.run(registration_state())
        except AmiError:
            continue
        if state in ("registered", "not_configured"):
            break
    print(f"asterisk: running, registration={state}")
    return 0 if state == "registered" else 1


if __name__ == "__main__":
    raise SystemExit(main())
