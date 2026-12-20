"""Read-only provider credential checks for OpenRouter and Telnyx.

This script never prints, logs or returns secret values. It reads owner-only
files from the app secret directory (default: <repo>/.local/instance/secrets)
and performs only free, read-only API calls. It does not place calls, create or
modify resources, and does not download models.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
OPENROUTER_KEY = SECRET_DIR / "openrouter-api-key"
OPENROUTER_INFERENCE_KEY = SECRET_DIR / "openrouter-inference-key"
TELNYX_KEY = SECRET_DIR / "telnyx-api-key"


def read_secret(path: Path) -> str | None:
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def check_openrouter(key: str) -> None:
    headers = {"Authorization": f"Bearer {key}"}
    with httpx.Client(
        base_url="https://openrouter.ai/api/v1", timeout=30, trust_env=False
    ) as client:
        all_models = client.get("/models", headers=headers)
        if all_models.status_code != 200:
            print(f"openrouter: /models HTTP {all_models.status_code}")
            return
        print(f"openrouter: models={len(all_models.json().get('data', []))}")
        for modality in ("transcription", "speech"):
            response = client.get(
                "/models", headers=headers, params={"output_modalities": modality}
            )
            if response.status_code != 200:
                print(f"openrouter: {modality} HTTP {response.status_code}")
                continue
            models = response.json().get("data", [])
            sample = ", ".join(model.get("id", "?") for model in models[:3])
            print(f"openrouter: {modality}={len(models)} sample=[{sample}]")


def _count(client: httpx.Client, headers: dict, path: str) -> None:
    response = client.get(path, headers=headers, params={"page[size]": 5})
    if response.status_code != 200:
        print(f"telnyx: {path} HTTP {response.status_code}")
        return
    data = response.json().get("data", [])
    print(f"telnyx: {path.lstrip('/')}={len(data)}")


def check_telnyx(key: str) -> None:
    headers = {"Authorization": f"Bearer {key}"}
    with httpx.Client(base_url="https://api.telnyx.com/v2", timeout=30, trust_env=False) as client:
        balance = client.get("/balance", headers=headers)
        if balance.status_code == 200:
            data = balance.json().get("data", {})
            print(f"telnyx: balance={data.get('balance')} {data.get('currency')}")
        else:
            print(f"telnyx: balance HTTP {balance.status_code}")
        for path in (
            "/phone_numbers",
            "/verified_numbers",
            "/outbound_voice_profiles",
            "/connections",
        ):
            _count(client, headers, path)


def main() -> int:
    openrouter = read_secret(OPENROUTER_INFERENCE_KEY) or read_secret(OPENROUTER_KEY)
    if openrouter:
        check_openrouter(openrouter)
    else:
        print("openrouter: no API key in the secret directory")
    telnyx = read_secret(TELNYX_KEY)
    if telnyx:
        check_telnyx(telnyx)
    else:
        print("telnyx: no API key in the secret directory")
    return 0


if __name__ == "__main__":
    sys.exit(main())
