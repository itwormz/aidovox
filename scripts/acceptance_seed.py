"""Seed a running workbench with active OpenRouter profiles for manual acceptance.

Reads the inference key from owner-only secret storage, configures STT/LLM/TTS via the
write-only API, tests and activates them. Never prints the key.

Usage:
    python scripts/acceptance_seed.py \
        --core http://127.0.0.1:4185 \
        --bootstrap-token-file /path/to/instance/secrets/bootstrap.token
"""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx

COMPONENTS = (
    ("stt", "inworld/inworld-stt-1.5", None),
    ("llm", "anthropic/claude-haiku-5.5", None),
    ("tts", "hexgrad/kokoro-82m", "af_heart"),
)
FAKE_COMPONENTS = (("stt", "fake_stt", None), ("llm", "fake_llm", None), ("tts", "fake_tts", None))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--core", default="http://127.0.0.1:4185")
    parser.add_argument(
        "--key-file",
        default=str(
            Path(__file__).resolve().parents[1]
            / ".local"
            / "instance"
            / "secrets"
            / "openrouter-inference-key"
        ),
    )
    parser.add_argument("--bootstrap-token-file")
    parser.add_argument("--username", default="synthetic-admin")
    parser.add_argument("--password", default="synthetic-admin-password")
    parser.add_argument("--fake", action="store_true", help="seed deterministic fake adapters")
    args = parser.parse_args()
    key = None if args.fake else Path(args.key_file).read_text(encoding="utf-8").strip()
    components = FAKE_COMPONENTS if args.fake else COMPONENTS
    with httpx.Client(base_url=args.core, trust_env=False, timeout=180) as client:
        status = client.get("/auth/bootstrap/status").json()
        if status.get("required"):
            token = Path(args.bootstrap_token_file).read_text(encoding="utf-8").strip()
            created = client.post(
                "/auth/bootstrap",
                json={
                    "username": args.username,
                    "password": args.password,
                    "setup_token": token,
                },
            )
            assert created.status_code == 201, created.text
        login = client.post(
            "/auth/login", json={"username": args.username, "password": args.password}
        ).json()
        client.headers["X-CSRF-Token"] = login["csrf_token"]
        for component, model, voice in components:
            payload: dict[str, object] = {
                "source_kind": "local_worker" if args.fake else "external_endpoint",
                "adapter": model,
                "model_id": "synthetic" if args.fake else model,
                "timeout_seconds": 60,
                "headers": {},
            }
            if not args.fake:
                payload["base_url"] = "https://openrouter.ai/api/v1"
                payload["token"] = key
            if voice:
                payload["voice"] = voice
            saved = client.put(f"/api/voice/profiles/{component}", json=payload)
            assert saved.status_code == 200, saved.text
            tested = client.post(f"/api/voice/profiles/{component}/test")
            assert tested.status_code == 200 and tested.json()["state"] == "tested", tested.text
            activated = client.post(f"/api/voice/profiles/{component}/activate")
            assert activated.status_code == 200, activated.text
        report = client.get("/api/readiness").json()
    print("seeded:", [(item["component"], item["state"]) for item in report["components"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
