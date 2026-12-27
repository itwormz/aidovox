"""Voices of known speech models, with their gender from the providers' own catalogs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

Gender = Literal["female", "male"]
# Start of a model ID, then the gender and the names of its voices.
CATALOG: dict[str, dict[str, list[str]]] = json.loads(
    Path(__file__).with_name("voices.json").read_text(encoding="utf-8")
)


def voice_gender(model_id: str | None, voice: str | None) -> Gender | None:
    """The gender of a listed voice; None for a neutral or an unknown one."""
    for prefix, voices in CATALOG.items():
        if (model_id or "").startswith(prefix):
            if voice in voices["female"]:
                return "female"
            if voice in voices["male"]:
                return "male"
    return None
