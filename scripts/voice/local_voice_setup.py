"""Configure local STT/TTS profiles for a local run (faster-whisper / mlx / OmniVoice).

Run this on the machine that hosts the models (Mac or NVIDIA box), pointing at the
same data dir the app uses. It writes and activates the component profiles and, for
OmniVoice, materialises the voice reference (WAV + transcript) for cloning.

Usage:
    python scripts/voice/local_voice_setup.py --data-dir DIR \\
        --stt-adapter faster_whisper --tts-adapter omnivoice --use-voice-profile
    python scripts/voice/local_voice_setup.py --data-dir DIR --reference /path/ref.wav

Adapters: faster_whisper | mlx_whisper (STT), omnivoice (TTS).
"""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

from aidovox.config import Settings
from aidovox.storage.database import Database
from aidovox.voice.contracts import ComponentProfileWrite
from aidovox.voice.profiles import VoiceProfileService
from aidovox.voice.service import VoiceService

REPO = Path(__file__).resolve().parents[2]


def ensure_not_tracked(data_dir: Path) -> None:
    """Refuse to write settings/artifacts into the repository working tree."""
    resolved = data_dir.expanduser().resolve()
    try:
        resolved.relative_to(REPO)
    except ValueError:
        return  # outside the repository: nothing to protect
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", str(resolved)], cwd=REPO, capture_output=True
    )
    if ignored.returncode != 0:
        raise SystemExit(
            f"local-voice: refusing to write into the repository at {resolved}; "
            "use a git-ignored data dir such as .local/instance"
        )


def first_account(database: Database) -> str:
    row = database.connection.execute(
        "SELECT id FROM accounts ORDER BY created_at LIMIT 1"
    ).fetchone()
    if row is None:
        raise SystemExit("local-voice: no account in the database")
    return row["id"]


def materialise_reference(
    profiles: VoiceProfileService, account_id: str, data_dir: Path
) -> tuple[str, str] | None:
    for profile in profiles.list_profiles(account_id):
        if not profile.active or not profile.references:
            continue
        reference = profile.references[0]
        audio = profiles.read_audio(account_id, reference.id)
        target = data_dir / "artifacts" / "voice-clone" / "reference.wav"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(audio)
        text = (reference.transcript or "").strip()
        target.with_suffix(".txt").write_text(text, encoding="utf-8")
        return str(target), text
    return None


def configure(
    voice: VoiceService,
    account_id: str,
    component: str,
    adapter: str,
    model_id: str,
    voice_value: str | None = None,
) -> str:
    voice.save_profile(
        account_id,
        component,
        ComponentProfileWrite(
            source_kind="local_worker",
            adapter=adapter,
            model_id=model_id,
            voice=voice_value,
        ),
    )
    status = voice.test_profile(account_id, component)
    voice.activate_profile(account_id, component)
    return f"{status.state}/{status.health.code}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("AIDOVOX_DATA_DIR", str(REPO / ".local" / "instance")),
    )
    parser.add_argument(
        "--stt-adapter", default="faster_whisper", choices=["faster_whisper", "mlx_whisper"]
    )
    parser.add_argument("--stt-model", default="large-v3-turbo")
    parser.add_argument("--tts-adapter", default="omnivoice", choices=["omnivoice"])
    parser.add_argument("--tts-model", default="k2-fsa/OmniVoice")
    parser.add_argument("--reference", default=None, help="path to a reference WAV for cloning")
    parser.add_argument(
        "--use-voice-profile", action="store_true", help="use the active voice profile reference"
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    ensure_not_tracked(data_dir)
    settings = Settings(
        data_dir=data_dir, secret_dir=data_dir / "secrets", artifact_dir=data_dir / "artifacts"
    )
    database = Database(settings.database_path)
    database.open()
    account_id = first_account(database)
    voice = VoiceService(database, settings.secret_dir)

    reference = args.reference
    if reference is None and args.use_voice_profile:
        profiles = VoiceProfileService(database, settings.artifact_dir)
        resolved = materialise_reference(profiles, account_id, data_dir)
        if resolved is None:
            print("local-voice: no active voice profile reference found")
            return 1
        reference, text = resolved
        print(f"reference: {reference} (transcript {'set' if text else 'empty'})")

    stt_state = configure(voice, account_id, "stt", args.stt_adapter, args.stt_model)
    tts_state = configure(voice, account_id, "tts", args.tts_adapter, args.tts_model, reference)
    print(f"stt: {args.stt_adapter}/{args.stt_model} -> {stt_state}")
    print(f"tts: {args.tts_adapter}/{args.tts_model} -> {tts_state}")
    database.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
