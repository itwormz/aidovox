from __future__ import annotations

import base64
import importlib.util
import io
import ipaddress
import json
import os
import socket
import ssl
import tempfile
import time
import wave
from array import array
from contextlib import suppress
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from .bridge import BrowserOffline
from .contracts import (
    Capability,
    Component,
    ComponentProfileView,
    Health,
    HealthCode,
    LatencyMetric,
    ProbeResult,
    VoiceError,
)

# Deterministic adapters used before real providers are configured.
SYNTHETIC_ADAPTERS: dict[Component, frozenset[str]] = {
    "stt": frozenset({"fake_stt", "whisper_stt"}),
    "llm": frozenset({"fake_llm"}),
    "tts": frozenset({"fake_tts"}),
    "decision": frozenset(),
}
# Local model adapters (run in-process on the operator's machine).
LOCAL_STT_ADAPTERS = frozenset({"faster_whisper", "mlx_whisper"})
LOCAL_TTS_ADAPTER = "omnivoice"
# OpenAI-compatible endpoints cover OpenRouter, LM Studio, OpenAI and similar.
OPENAI_COMPATIBLE = "openai_compatible"
# Decision models share the /v1/systemone format: TypeSafe, OpenRouter, Ollama, vLLM and others.
SYSTEM_ONE = "systemone"


class VoiceAdapter(Protocol):
    component: Component

    def probe(self) -> ProbeResult: ...


def is_local_host(host: str) -> bool:
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return "." not in host or host.endswith((".local", ".lan", ".internal"))


def _error_code(error: Exception) -> HealthCode:
    if isinstance(error, BrowserOffline):
        return "browser"
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, socket.gaierror):
            return "dns"
        if isinstance(cause, ssl.SSLError):
            return "tls"
        cause = cause.__cause__
    if isinstance(error, httpx.TimeoutException):
        return "timeout"
    return "connect"


def _status_code(status: int) -> HealthCode:
    if status in (401, 403):
        return "auth"
    if status in (408, 504):
        return "timeout"
    return "protocol"


def _silence_wav(seconds: float = 0.4, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


class FakeVoiceAdapter:
    """Deterministic contract implementation; performs no network, model or audio work."""

    def __init__(self, component: Component, profile: ComponentProfileView):
        self.component = component
        self.profile = profile

    def capability(self) -> Capability:
        return Capability(
            model=self.profile.model_id or f"synthetic-{self.component}",
            device="synthetic",
            streaming=False,
            formats=["wav"],
            languages=["ru", "en"],
        )

    def health(self) -> Health:
        return Health(ok=True, code="ok", latency_ms=1.0)

    def metrics(self) -> list[LatencyMetric]:
        if self.component == "stt":
            return [
                LatencyMetric(name="stt_final", current_ms=120.0, p95_ms=260.0, target_ms=400.0)
            ]
        if self.component == "llm":
            return [
                LatencyMetric(
                    name="llm_first_token", current_ms=180.0, p95_ms=420.0, target_ms=800.0
                ),
                LatencyMetric(name="llm_total", current_ms=640.0, p95_ms=1500.0, target_ms=3000.0),
            ]
        return [
            LatencyMetric(name="tts_first_audio", current_ms=150.0, p95_ms=380.0, target_ms=600.0),
            LatencyMetric(name="tts_total", current_ms=520.0, p95_ms=1300.0, target_ms=2500.0),
        ]

    def probe(self) -> ProbeResult:
        return ProbeResult(
            capability=self.capability(), health=self.health(), latency=self.metrics()
        )

    def transcribe(self, audio: bytes, audio_format: str = "wav", language: str = "") -> str:
        return "synthetic transcript"

    def chat(self, messages: list[dict[str, str]]) -> str:
        return "synthetic reply"

    def synthesize(self, text: str, response_format: str = "mp3") -> bytes:
        return b"\x00\x00" * 128


def _stream_text(response: httpx.Response, patience: float):
    """Text pieces of a streamed chat completion.

    Failures look like those of a plain request, so a call can repeat them the same way.
    """
    finished = False
    heard = time.monotonic()
    for line in response.iter_lines():
        if not line.startswith("data:"):
            # Keep-alive comments reset the read timeout, so silence is measured here.
            if time.monotonic() - heard > patience:
                raise httpx.ReadTimeout("no data in the stream", request=response.request)
            continue
        heard = time.monotonic()
        data = line[5:].strip()
        if data == "[DONE]":
            return
        try:
            chunk = json.loads(data)
        except ValueError:
            continue
        if failure := chunk.get("error"):  # the provider failed after answering 200
            code = failure.get("code") if isinstance(failure, dict) else None
            if not isinstance(code, int):
                raise VoiceError("llm_failed")
            raise httpx.HTTPStatusError(
                "error in the stream", request=response.request, response=httpx.Response(code)
            )
        choices = chunk.get("choices") or [{}]
        finished = finished or bool(choices[0].get("finish_reason"))
        text = (choices[0].get("delta") or {}).get("content")
        if text:
            yield text
    if not finished:
        raise httpx.RemoteProtocolError("the stream was cut off", request=response.request)


class OpenAICompatibleAdapter:
    """Real OpenAI-compatible adapter for LLM chat, STT and TTS endpoints."""

    def __init__(
        self,
        component: Component,
        profile: ComponentProfileView,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.component = component
        self.profile = profile
        self.token = token
        self._transport = transport
        # OpenRouter reserves credit for the longest reply allowed and answers 402 when
        # parallel requests reserve too much, so a call sets a limit.
        self.max_tokens: int | None = None

    @property
    def _patience(self) -> float:
        return float(self.profile.timeout_seconds or 30)

    def _client(self) -> httpx.Client:
        headers = dict(self.profile.headers)
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return httpx.Client(
            base_url=(self.profile.base_url or "").rstrip("/"),
            timeout=self._patience,
            trust_env=False,
            follow_redirects=False,
            headers=headers,
            transport=self._transport,
        )

    def capability(self) -> Capability:
        if self.component == "stt":
            return Capability(
                model=self.profile.model_id or "openai-compatible",
                device="remote",
                streaming=False,
                formats=["wav", "mp3", "webm"],
                languages=["ru", "en"],
            )
        if self.component == "llm":
            return Capability(
                model=self.profile.model_id or "openai-compatible",
                device="remote",
                streaming=True,
                formats=[],
                languages=["ru", "en"],
            )
        return Capability(
            model=self.profile.model_id or "openai-compatible",
            device="remote",
            streaming=True,
            formats=["pcm", "mp3"],
            languages=["ru", "en"],
        )

    def probe(self) -> ProbeResult:
        if not self.profile.base_url:
            return ProbeResult(health=Health(ok=False, code="not_configured"))
        if not self.token and not is_local_host(urlsplit(self.profile.base_url).hostname or ""):
            return ProbeResult(health=Health(ok=False, code="auth"))
        health = self._health()
        if not health.ok:
            return ProbeResult(health=health)
        try:
            latency = self._warmup()
        except VoiceError as error:
            return ProbeResult(health=Health(ok=False, code=error.code))
        except httpx.HTTPStatusError as error:
            return ProbeResult(
                health=Health(ok=False, code=_status_code(error.response.status_code))
            )
        except Exception as error:  # noqa: BLE001 - mapped to a safe code, never exposed
            return ProbeResult(health=Health(ok=False, code=_error_code(error)))
        return ProbeResult(capability=self.capability(), health=health, latency=latency)

    def transcribe(self, audio: bytes, audio_format: str = "wav", language: str = "") -> str:
        """``language`` (ISO 639-1) stops Whisper from guessing it on short phrases, where
        it otherwise invents words or answers with a translation."""
        return str(self._transcribe(audio, audio_format, language=language).get("text") or "")

    def transcribe_with_language(self, audio: bytes) -> tuple[str, str | None]:
        verbose = (self.profile.model_id or "").startswith("openai/whisper-") and self._openrouter
        result = self._transcribe(audio, "wav", verbose=verbose)
        language = result.get("language")
        return str(result.get("text") or ""), language if isinstance(language, str) else None

    @property
    def _openrouter(self) -> bool:
        return urlsplit(self.profile.base_url or "").hostname == "openrouter.ai"

    def _transcribe(
        self, audio: bytes, audio_format: str, *, verbose: bool = False, language: str = ""
    ) -> dict:
        if self.component != "stt":
            raise VoiceError("unsupported_source")
        if not self._openrouter:
            # The OpenAI format is a file upload; only OpenRouter takes the audio as JSON.
            form = {"model": self.profile.model_id or "", "response_format": "json"}
            if language:
                form["language"] = language
            with self._client() as client:
                response = client.post(
                    "/audio/transcriptions",
                    data=form,
                    files={"file": (f"speech.{audio_format}", audio, f"audio/{audio_format}")},
                )
                response.raise_for_status()
            return response.json()
        payload: dict[str, object] = {
            "model": self.profile.model_id,
            "input_audio": {
                "data": base64.b64encode(audio).decode("ascii"),
                "format": audio_format,
            },
        }
        if verbose:
            payload["response_format"] = "verbose_json"
        if language:
            payload["language"] = language
        with self._client() as client:
            response = client.post("/audio/transcriptions", json=payload)
            response.raise_for_status()
        return response.json()

    def _openrouter_options(self) -> dict[str, object]:
        """Newer models think by default, which is dead air on a call. Only OpenRouter
        accepts this option for every model; other servers may reject it."""
        if httpx.URL(self.profile.base_url or "").host != "openrouter.ai":
            return {}
        options: dict[str, object] = {"reasoning": {"effort": "none"}}
        if self.max_tokens:
            options["max_tokens"] = self.max_tokens
        return options

    def chat(self, messages: list[dict[str, str]]) -> str:
        if self.component != "llm":
            raise VoiceError("unsupported_source")
        payload = {
            "model": self.profile.model_id,
            "messages": messages,
            **self._openrouter_options(),
        }
        with self._client() as client:
            response = client.post("/chat/completions", json=payload)
            response.raise_for_status()
        choices = response.json().get("choices") or [{}]
        return str((choices[0].get("message") or {}).get("content", ""))

    def chat_stream(self, messages: list[dict[str, str]]):
        """Yield the reply's text as the model writes it."""
        if self.component != "llm":
            raise VoiceError("unsupported_source")
        payload = {
            "model": self.profile.model_id,
            "messages": messages,
            "stream": True,
            **self._openrouter_options(),
        }
        with (
            self._client() as client,
            client.stream("POST", "/chat/completions", json=payload) as response,
        ):
            response.raise_for_status()
            yield from _stream_text(response, self._patience)

    def _speech_payload(self, text: str, response_format: str) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": self.profile.model_id,
            "input": text,
            "response_format": response_format,
        }
        if self.profile.voice:
            payload["voice"] = self.profile.voice
        if response_format == "pcm" and self.profile.model_id == "elevenlabs/eleven-flash-v2.5":
            payload["provider"] = {"options": {"elevenlabs": {"output_format": "pcm_24000"}}}
        return payload

    def synthesize(self, text: str, response_format: str = "mp3") -> bytes:
        if self.component != "tts":
            raise VoiceError("unsupported_source")
        payload = self._speech_payload(text, response_format)
        with self._client() as client:
            response = client.post("/audio/speech", json=payload)
            response.raise_for_status()
        return response.content

    def synthesize_stream(self, text: str, response_format: str = "pcm"):
        """Yield TTS audio chunks as they arrive to cut time-to-first-audio."""
        if self.component != "tts":
            raise VoiceError("unsupported_source")
        payload = self._speech_payload(text, response_format)
        with (
            self._client() as client,
            client.stream("POST", "/audio/speech", json=payload) as response,
        ):
            response.raise_for_status()
            yield from response.iter_bytes()

    def _health(self) -> Health:
        start = time.monotonic()
        params = {}
        if self.component == "stt":
            params = {"output_modalities": "transcription"}
        elif self.component == "tts":
            params = {"output_modalities": "speech"}
        try:
            with self._client() as client:
                response = client.get("/models", params=params)
                if response.status_code in (401, 403):
                    return Health(ok=False, code="auth")
                # Small speech servers have no list of models: the trial request decides.
                listed = self._openrouter or response.status_code not in (404, 405, 501)
                if listed and response.status_code != 200:
                    return Health(ok=False, code=_status_code(response.status_code))
                models = response.json().get("data") or [] if listed else []
                ids = {item.get("id") for item in models}
                # Ollama lists "name:latest" for a model asked for as "name".
                wanted = {self.profile.model_id, f"{self.profile.model_id}:latest"}
                if self.profile.model_id and ids and not wanted & ids:
                    return Health(ok=False, code="model")
                if "openrouter.ai" in (self.profile.base_url or ""):
                    key = client.get("/key")
                    if key.status_code in (401, 403):
                        return Health(ok=False, code="auth")
                    if key.status_code != 200:
                        return Health(ok=False, code=_status_code(key.status_code))
        except Exception as error:  # noqa: BLE001 - mapped to a safe code, never exposed
            return Health(ok=False, code=_error_code(error))
        return Health(ok=True, code="ok", latency_ms=round((time.monotonic() - start) * 1000, 1))

    def _warmup(self) -> list[LatencyMetric]:
        if self.component == "stt":
            return self._warmup_stt()
        if self.component == "llm":
            return self._warmup_llm()
        return self._warmup_tts()

    def _warmup_stt(self) -> list[LatencyMetric]:
        start = time.monotonic()
        self._transcribe(_silence_wav(), "wav")
        elapsed = round((time.monotonic() - start) * 1000, 1)
        return [
            LatencyMetric(name="stt_final", current_ms=elapsed, p95_ms=elapsed, target_ms=400.0)
        ]

    def _warmup_tts(self) -> list[LatencyMetric]:
        payload = self._speech_payload("ok", "pcm")
        start = time.monotonic()
        first_byte: float | None = None
        received = 0
        with (
            self._client() as client,
            client.stream("POST", "/audio/speech", json=payload) as response,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes():
                if chunk and first_byte is None:
                    first_byte = round((time.monotonic() - start) * 1000, 1)
                received += len(chunk)
        if first_byte is None or received == 0:
            raise VoiceError("protocol")
        elapsed = round((time.monotonic() - start) * 1000, 1)
        return [
            LatencyMetric(
                name="tts_first_audio", current_ms=first_byte, p95_ms=first_byte, target_ms=600.0
            ),
            LatencyMetric(name="tts_total", current_ms=elapsed, p95_ms=elapsed, target_ms=2500.0),
        ]

    def _warmup_llm(self) -> list[LatencyMetric]:
        payload = {
            "model": self.profile.model_id,
            "messages": [{"role": "user", "content": "Reply with the single word ok."}],
            "max_tokens": 16,  # with one token some models send no visible text
            "stream": True,
            **self._openrouter_options(),
        }
        start = time.monotonic()
        first_token: float | None = None
        with (
            self._client() as client,
            client.stream("POST", "/chat/completions", json=payload) as response,
        ):
            response.raise_for_status()
            for _ in _stream_text(response, self._patience):
                first_token = round((time.monotonic() - start) * 1000, 1)
                break
        if first_token is None:
            raise VoiceError("protocol")
        elapsed = round((time.monotonic() - start) * 1000, 1)
        return [
            LatencyMetric(
                name="llm_first_token", current_ms=first_token, p95_ms=first_token, target_ms=800.0
            ),
            LatencyMetric(name="llm_total", current_ms=elapsed, p95_ms=elapsed, target_ms=3000.0),
        ]


class SystemOneAdapter:
    """A decision model: typed questions about a text, answered with probabilities."""

    def __init__(
        self,
        profile: ComponentProfileView,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.component: Component = "decision"
        self.profile = profile
        self.token = token
        self._transport = transport

    def _url(self) -> str:
        """The address may be given with or without the version."""
        base = (self.profile.base_url or "").rstrip("/")
        return f"{base}/systemone" if base.endswith("/v1") else f"{base}/v1/systemone"

    def decide(self, state: dict[str, object], questions: dict[str, dict]) -> dict[str, float]:
        """The probability of "yes" for each yes/no question."""
        headers = dict(self.profile.headers)
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        with httpx.Client(
            timeout=float(self.profile.timeout_seconds or 30),
            trust_env=False,
            follow_redirects=False,
            headers=headers,
            transport=self._transport,
        ) as client:
            response = client.post(
                self._url(),
                json={"model": self.profile.model_id, "state": state, "questions": questions},
            )
            response.raise_for_status()
        try:
            answers = response.json()["answers"]
            values = {name: float(answers[name]["noul"]) for name in questions}
        except (ValueError, KeyError, TypeError) as error:
            raise VoiceError("protocol") from error
        if not all(0 <= value <= 1 for value in values.values()):
            raise VoiceError("protocol")
        return values

    def probe(self) -> ProbeResult:
        if not self.profile.base_url:
            return ProbeResult(health=Health(ok=False, code="not_configured"))
        question = {"type": "noul", "instructions": "Does `text` say when the shop closes?"}
        start = time.monotonic()
        try:
            self.decide({"text": "The shop is open until six."}, {"closing": question})
        except VoiceError:
            return ProbeResult(health=Health(ok=False, code="protocol"))
        except httpx.HTTPStatusError as error:
            code = _status_code(error.response.status_code)
            return ProbeResult(health=Health(ok=False, code=code))
        except Exception as error:  # noqa: BLE001 - mapped to a safe code, never exposed
            return ProbeResult(health=Health(ok=False, code=_error_code(error)))
        elapsed = round((time.monotonic() - start) * 1000, 1)
        return ProbeResult(
            capability=Capability(
                model=self.profile.model_id or "",
                device="remote",
                streaming=False,
                formats=[],
                languages=[],
            ),
            health=Health(ok=True, code="ok", latency_ms=elapsed),
            latency=[
                LatencyMetric(
                    name="decision_total", current_ms=elapsed, p95_ms=elapsed, target_ms=1000.0
                )
            ],
        )


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _wav_tempfile(audio: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
        handle.write(audio)
        return handle.name


def _float32_to_pcm16(samples) -> bytes:
    """Convert float32 samples in [-1, 1] to 16-bit PCM without numpy."""
    return array(
        "h", (int(max(-1.0, min(1.0, float(value))) * 32767) for value in samples)
    ).tobytes()


class LocalWhisperAdapter:
    """Local Whisper STT via faster-whisper (CUDA/CPU) or mlx-whisper (Apple Silicon)."""

    def __init__(self, component: Component, profile: ComponentProfileView):
        self.component = component
        self.profile = profile
        self._model = None

    def _load(self):
        if self._model is None:
            if self.profile.adapter == "mlx_whisper":
                import mlx_whisper  # pyright: ignore[reportMissingImports]

                self._model = ("mlx", mlx_whisper)
            else:
                from faster_whisper import WhisperModel  # pyright: ignore[reportMissingImports]

                model = WhisperModel(
                    self.profile.model_id or "large-v3-turbo",
                    device="auto",
                    compute_type="auto",
                )
                self._model = ("faster", model)
        return self._model

    def capability(self) -> Capability:
        return Capability(
            model=self.profile.model_id or "whisper",
            device="local",
            streaming=False,
            formats=["wav"],
            languages=["ru", "en", "es"],
        )

    def health(self) -> Health:
        module = "mlx_whisper" if self.profile.adapter == "mlx_whisper" else "faster_whisper"
        if not _module_available(module):
            return Health(ok=False, code="not_configured")
        return Health(ok=True, code="ok")

    def metrics(self) -> list[LatencyMetric]:
        return [LatencyMetric(name="stt_final", current_ms=300.0, p95_ms=600.0, target_ms=700.0)]

    def probe(self) -> ProbeResult:
        return ProbeResult(
            capability=self.capability(), health=self.health(), latency=self.metrics()
        )

    def transcribe(self, audio: bytes, audio_format: str = "wav", language: str = "") -> str:
        path = _wav_tempfile(audio)
        try:
            kind, model = self._load()
            hint = {"language": language} if language else {}
            if kind == "mlx":
                result = model.transcribe(path, path_or_hf_repo=self.profile.model_id, **hint)
                return str(result.get("text", "")).strip()
            segments, _info = model.transcribe(path, beam_size=1, vad_filter=True, **hint)
            return " ".join(segment.text for segment in segments).strip()
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("stt_failed") from error
        finally:
            with suppress(OSError):
                os.unlink(path)


class OmniVoiceAdapter:
    """Local OmniVoice TTS with zero-shot voice cloning from a reference clip."""

    def __init__(self, component: Component, profile: ComponentProfileView):
        self.component = component
        self.profile = profile
        self._model = None

    def _load(self):
        if self._model is None:
            import torch  # pyright: ignore[reportMissingImports]
            from omnivoice import OmniVoice  # pyright: ignore[reportMissingImports]

            dtype = torch.float16 if torch.cuda.is_available() else torch.float32
            self._model = OmniVoice.from_pretrained(
                self.profile.model_id or "k2-fsa/OmniVoice",
                device_map="auto",
                dtype=dtype,
            )
        return self._model

    def _reference(self) -> tuple[str | None, str | None]:
        reference = self.profile.voice
        if not reference:
            return None, None
        text_path = Path(reference).with_suffix(".txt")
        if text_path.is_file():
            reference_text = text_path.read_text(encoding="utf-8").strip()
        else:
            reference_text = None
        return reference, reference_text

    def capability(self) -> Capability:
        return Capability(
            model=self.profile.model_id or "k2-fsa/OmniVoice",
            device="local",
            streaming=False,
            formats=["pcm", "wav"],
            languages=["ru", "en", "es"],
        )

    def health(self) -> Health:
        if not _module_available("omnivoice") or not _module_available("torch"):
            return Health(ok=False, code="not_configured")
        return Health(ok=True, code="ok")

    def metrics(self) -> list[LatencyMetric]:
        return [
            LatencyMetric(name="tts_first_audio", current_ms=400.0, p95_ms=900.0, target_ms=1200.0),
            LatencyMetric(name="tts_total", current_ms=1500.0, p95_ms=3000.0, target_ms=4000.0),
        ]

    def probe(self) -> ProbeResult:
        return ProbeResult(
            capability=self.capability(), health=self.health(), latency=self.metrics()
        )

    def synthesize(self, text: str, response_format: str = "pcm") -> bytes:
        reference, reference_text = self._reference()
        try:
            audio = self._load().generate(text=text, ref_audio=reference, ref_text=reference_text)
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("tts_failed") from error
        return _float32_to_pcm16(audio[0])


def build_adapter(
    component: Component,
    profile: ComponentProfileView,
    token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> VoiceAdapter | None:
    if component == "decision":
        if profile.adapter != SYSTEM_ONE:
            return None
        return SystemOneAdapter(profile, token, transport=transport)
    if profile.adapter in SYNTHETIC_ADAPTERS[component]:
        return FakeVoiceAdapter(component, profile)
    if profile.adapter in LOCAL_STT_ADAPTERS:
        return LocalWhisperAdapter(component, profile)
    if profile.adapter == LOCAL_TTS_ADAPTER:
        return OmniVoiceAdapter(component, profile)
    if profile.adapter == OPENAI_COMPATIBLE:
        return OpenAICompatibleAdapter(component, profile, token, transport=transport)
    return None
