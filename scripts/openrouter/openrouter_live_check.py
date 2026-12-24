"""Live OpenRouter adapter smoke check.

Makes real but minimal calls (0.4 s of silence for STT, one word for TTS, one
token for LLM) and prints only safe capability/health/latency results. The API
key is read from the owner-only secret directory and never printed.

Usage:
    python scripts/openrouter/openrouter_live_check.py [--stt MODEL] [--llm MODEL] [--tts MODEL]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

from aidovox.voice.adapters import OpenAICompatibleAdapter
from aidovox.voice.contracts import ComponentProfileView

REPO = Path(__file__).resolve().parents[2]
SECRET_DIR = Path(os.environ.get("AIDOVOX_SECRET_DIR", REPO / ".local" / "instance" / "secrets"))
KEY_FILE = SECRET_DIR / "openrouter-api-key"
INFERENCE_KEY = SECRET_DIR / "openrouter-inference-key"
BASE_URL = "https://openrouter.ai/api/v1"
PREFERRED = {
    "stt": ("openai/whisper-large-v3", "openai/whisper-1"),
    "tts": (
        "hexgrad/kokoro-82m",
        "microsoft/mai-voice-2-flash",
        "fish-audio/s2.1-pro-free:free",
    ),
}
DEFAULT_VOICES = {
    "hexgrad/kokoro-82m": "af_heart",
    "microsoft/mai-voice-2-flash": "en-US-Harper:MAI-Voice-2",
    "microsoft/mai-voice-2": "en-US-Harper:MAI-Voice-2",
}


def discover(client: httpx.Client, modality: str, preferred: tuple[str, ...]) -> str | None:
    response = client.get("/models", params={"output_modalities": modality})
    ids = [item["id"] for item in response.json().get("data", [])]
    for candidate in preferred:
        if candidate in ids:
            return candidate
    return ids[0] if ids else None


def discover_text(client: httpx.Client, preferred: tuple[str, ...]) -> str | None:
    response = client.get("/models")
    ids = [item["id"] for item in response.json().get("data", [])]
    for candidate in preferred:
        if candidate in ids:
            return candidate
    return None


def profile_for(component: str, model: str) -> ComponentProfileView:
    return ComponentProfileView(
        component=component,
        adapter="openai_compatible",
        model_id=model,
        base_url=BASE_URL,
        timeout_seconds=60,
        voice=DEFAULT_VOICES.get(model) if component == "tts" else None,
    )


async def run_loopback(selected: dict[str, str], key: str) -> bool:
    from array import array

    from aidovox.voice.audio import encode_pcm16_wav

    if not all(selected.values()):
        print("loopback: skipped, missing model")
        return False
    stt = OpenAICompatibleAdapter("stt", profile_for("stt", selected["stt"]), key)
    llm = OpenAICompatibleAdapter("llm", profile_for("llm", selected["llm"]), key)
    tts = OpenAICompatibleAdapter("tts", profile_for("tts", selected["tts"]), key)
    wav = encode_pcm16_wav(array("h", [0] * 8000), 16000)
    transcript = await stt.transcribe(wav)
    reply = await llm.chat(
        [
            {"role": "system", "content": "Reply with one short sentence."},
            {"role": "user", "content": "Say hello."},
        ]
    )
    audio = await tts.synthesize(reply)
    print(f"loopback: transcript={transcript!r} reply={reply!r} audio_bytes={len(audio)}")
    return bool(audio)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stt")
    parser.add_argument("--llm")
    parser.add_argument("--tts")
    parser.add_argument("--loopback", action="store_true")
    args = parser.parse_args()
    key_file = INFERENCE_KEY if INFERENCE_KEY.is_file() else KEY_FILE
    key = key_file.read_text(encoding="utf-8").strip()
    with httpx.Client(base_url=BASE_URL, timeout=60, trust_env=False) as client:
        selected = {
            "stt": args.stt or discover(client, "transcription", PREFERRED["stt"]),
            "llm": (
                args.llm or discover_text(client, ("openai/gpt-4o-mini", "openai/gpt-4.1-mini"))
            ),
            "tts": args.tts or discover(client, "speech", PREFERRED["tts"]),
        }
    failed = False
    for component, model in selected.items():
        if not model:
            print(f"{component}: no model selected")
            failed = True
            continue
        adapter = OpenAICompatibleAdapter(component, profile_for(component, model), key)
        result = asyncio.run(adapter.probe())
        latency = [(metric.name, metric.current_ms) for metric in result.latency]
        print(
            f"{component}: model={model} health={result.health.code} ok={result.health.ok} "
            f"latency={latency}"
        )
        failed = failed or not result.health.ok
    if args.loopback:
        failed = failed or not asyncio.run(run_loopback(selected, key))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
