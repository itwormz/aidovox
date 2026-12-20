"""Idempotent Telnyx SIP provisioning for AidoVox (M7/M8 preparation).

Reads the Telnyx API key from the owner-only secret directory, ensures a
dedicated credential connection exists with the selected outbound voice profile
and verified Caller ID, sets its SIP password, and stores the SIP secrets as
owner-only files. It never prints secret values.

Usage:
    python scripts/telephony/telnyx_provision.py            # dry-run: prints the plan
    python scripts/telephony/telnyx_provision.py --confirm  # applies changes
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
KEY_FILE = SECRET_DIR / "telnyx-api-key"
CONNECTION_NAME = "aidovox-sip"


def write_secret(name: str, value: str) -> None:
    path = SECRET_DIR / name
    temporary = SECRET_DIR / f".{name}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, value.encode())
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    os.chmod(path, 0o600)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm", action="store_true", help="apply changes")
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {KEY_FILE.read_text(encoding='utf-8').strip()}"}
    with httpx.Client(base_url="https://api.telnyx.com/v2", timeout=30, trust_env=False) as client:
        verified = client.get(
            "/verified_numbers", headers=headers, params={"page[size]": 1}
        ).json()["data"]
        profiles = client.get(
            "/outbound_voice_profiles", headers=headers, params={"page[size]": 1}
        ).json()["data"]
        if not verified or not profiles:
            print("telnyx: missing verified number or outbound voice profile")
            return 1
        ani = verified[0]["phone_number"]
        profile_id = profiles[0]["id"]
        connections = client.get(
            "/credential_connections", headers=headers, params={"page[size]": 50}
        ).json()["data"]
        existing = next(
            (item for item in connections if item["connection_name"] == CONNECTION_NAME), None
        )
        outbound = {
            "outbound_voice_profile_id": profile_id,
            "ani_override": ani,
            "ani_override_type": "always",
            "channel_limit": 1,
        }
        # The caller ID is the account's own verified number; keep it out of the output.
        action = "update" if existing else "create"
        print(
            f"plan: {action} connection {CONNECTION_NAME} with the first outbound voice profile, "
            "the first verified number as caller ID and channel_limit=1"
        )
        if not args.confirm:
            print("dry-run; re-run with --confirm to apply")
            return 0
        password = secrets.token_urlsafe(24)
        if existing:
            response = client.patch(
                f"/credential_connections/{existing['id']}",
                headers=headers,
                json={"password": password, "outbound": outbound},
            )
        else:
            response = client.post(
                "/credential_connections",
                headers=headers,
                json={
                    "connection_name": CONNECTION_NAME,
                    "active": True,
                    "user_name": "aidovox",
                    "password": password,
                    "anchorsite_override": "Latency",
                    "sip_uri_calling_preference": "disabled",
                    "dtmf_type": "RFC 2833",
                    "outbound": outbound,
                },
            )
        if response.status_code not in (200, 201):
            print(f"telnyx: HTTP {response.status_code}")
            return 1
        data = response.json()["data"]
        write_secret("telnyx-sip-username", data.get("user_name") or "aidovox")
        write_secret("telnyx-sip-password", password)
        write_secret("telnyx-sip-connection-id", data["id"])
        write_secret("telnyx-outbound-profile-id", profile_id)
        write_secret("telnyx-ani", ani)
        print("applied: SIP secrets stored owner-only; registration pending until Asterisk runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
