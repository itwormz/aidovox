"""Create a dedicated OpenRouter inference key from a provisioning key.

OpenRouter provisioning keys manage other keys but cannot run inference. This
script reads the provisioning key from the owner-only secret directory, creates
a named inference key, stores it as ``openrouter-inference-key`` (0600) and
never prints the secret value.

Usage:
    python scripts/openrouter/openrouter_provision_key.py [--name aidovox] [--limit USD]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
PROVISIONING_KEY = SECRET_DIR / "openrouter-api-key"
INFERENCE_KEY = SECRET_DIR / "openrouter-inference-key"


def write_secret(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descriptor, value.encode())
    finally:
        os.close(descriptor)
    os.replace(temporary, path)
    os.chmod(path, 0o600)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="aidovox")
    parser.add_argument("--limit", type=float, default=None, help="optional USD credit limit")
    args = parser.parse_args()
    provisioning = PROVISIONING_KEY.read_text(encoding="utf-8").strip()
    payload: dict[str, object] = {"name": args.name}
    if args.limit is not None:
        payload["limit"] = args.limit
    with httpx.Client(
        base_url="https://openrouter.ai/api/v1", timeout=30, trust_env=False
    ) as client:
        headers = {"Authorization": f"Bearer {provisioning}"}
        existing = client.get("/keys", headers=headers).json().get("data", [])
        for item in existing:
            if item.get("name") == args.name:
                client.delete(f"/keys/{item['hash']}", headers=headers)
        response = client.post("/keys", headers=headers, json=payload)
    if response.status_code not in (200, 201):
        print(f"openrouter: create key HTTP {response.status_code}")
        return 1
    body = response.json()
    data = body.get("data", {})
    created = body.get("key") or data.get("key")
    if not created:
        print("openrouter: response did not contain a key value")
        return 1
    write_secret(INFERENCE_KEY, created)
    print(
        f"openrouter: created inference key name={data.get('name')} "
        f"hash={data.get('hash', '')[:8]}…"
    )
    print("openrouter: stored owner-only as openrouter-inference-key")
    return 0


if __name__ == "__main__":
    sys.exit(main())
