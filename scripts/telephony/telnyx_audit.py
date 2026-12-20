"""Read-only Telnyx account audit for M8 preparation. Prints no credentials.

Reads the API key from the owner-only app secret directory and lists only
non-secret account metadata: balance, verified numbers, outbound voice
profiles and connections. It never creates, updates or deletes resources.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
TELNYX_KEY = SECRET_DIR / "telnyx-api-key"

PROFILE_FIELDS = (
    "id",
    "name",
    "enabled",
    "traffic_type",
    "service_plan",
    "whitelisted_destinations",
    "concurrent_call_limit",
    "daily_spend_limit",
    "daily_spend_limit_enabled",
    "max_destination_rate",
)
CONNECTION_FIELDS = (
    "id",
    "connection_name",
    "active",
    "connection_type",
    "outbound_voice_profile_id",
    "anchorsite_override",
)


def read_key() -> str:
    return TELNYX_KEY.read_text(encoding="utf-8").strip()


def dump(client: httpx.Client, headers: dict, path: str, fields: tuple[str, ...]) -> None:
    response = client.get(path, headers=headers, params={"page[size]": 50})
    print(f"== {path} HTTP {response.status_code}")
    if response.status_code != 200:
        return
    for item in response.json().get("data", []):
        print(json.dumps({key: item.get(key) for key in fields}, ensure_ascii=False))


def main() -> int:
    headers = {"Authorization": f"Bearer {read_key()}"}
    with httpx.Client(base_url="https://api.telnyx.com/v2", timeout=30, trust_env=False) as client:
        balance = client.get("/balance", headers=headers)
        if balance.status_code == 200:
            data = balance.json().get("data", {})
            print(f"== balance HTTP 200 balance={data.get('balance')} {data.get('currency')}")
        else:
            print(f"== balance HTTP {balance.status_code}")
        dump(client, headers, "/verified_numbers", ("phone_number", "status", "verified_at"))
        dump(client, headers, "/outbound_voice_profiles", PROFILE_FIELDS)
        dump(client, headers, "/connections", CONNECTION_FIELDS)
        dump(
            client,
            headers,
            "/credential_connections",
            ("id", "connection_name", "active", "user_name", "outbound_voice_profile_id"),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
