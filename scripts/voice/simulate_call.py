#!/usr/bin/env python3
"""Play the other side of a voiced call without a phone line.

You type what the other side says. The line is spoken by a second voice, reduced to
8 kHz telephone audio and goes through the real call runtime: speech recognition, the
model with the scenario's prompt, and speech synthesis. The call clock counts audio and
processing time only, so you can think between lines.

Uses the active voice profiles of a data directory; every line is a paid request there.
Point --data at a COPY of an instance: --llm changes the model in it.

Input, one command per line:
  <text>          the other side says it; [1.2] inside is a pause in seconds
  /voice NAME     next lines use this voice
  /menu TEXT      a recorded menu (same audio path, marked in the log)
  /music SECONDS  hold music
  /silence SECONDS
  /fail PART [N]  the next N (default 1) requests to stt, llm or tts fail
  /slow SECONDS   the next model reply starts this much later
  /hangup
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import re
import sys
import time
import wave
from array import array
from contextlib import aclosing
from pathlib import Path

import yaml

from aidovox.calls.dialogue import DisclosureGuard, TaskDialogue
from aidovox.calls.prompts import shipped
from aidovox.calls.voice_runtime import VoiceCallRuntime, samples_from_pcm
from aidovox.storage.database import Database
from aidovox.tasks.brief import blank_document
from aidovox.tasks.cases import apply_case
from aidovox.tasks.schema import TaskDocument
from aidovox.telephony.audiosocket import FRAME_SAMPLES, SAMPLE_RATE, resample_pcm16
from aidovox.telephony.runtime import DEFAULT_TTS_RATE, CallRuntime
from aidovox.voice.adapters import build_adapter
from aidovox.voice.contracts import VoiceError
from aidovox.voice.service import VoiceService

FRAME_SECONDS = FRAME_SAMPLES / SAMPLE_RATE
PAUSE = re.compile(r"\[(\d+(?:\.\d+)?)\]")
TURN_SILENCE = 1.6  # enough for the runtime to close an utterance


class CallClock:
    """Seconds of the call: audio plus processing, without the player's thinking time."""

    def __init__(self) -> None:
        self.audio = 0.0
        self.spent = 0.0
        self.running: float | None = None

    def __call__(self) -> float:
        return self.audio + self.spent + self.live

    @property
    def live(self) -> float:
        return time.monotonic() - self.running if self.running is not None else 0.0

    def advance(self, seconds: float) -> None:
        self.audio += seconds

    def start(self) -> None:
        self.running = time.monotonic()

    def stop(self) -> None:
        self.spent += time.monotonic() - (self.running or time.monotonic())
        self.running = None


def build_task(scenario: dict, template: Path) -> TaskDocument:
    locale = scenario.get("locale", "en")
    base = TaskDocument.model_validate(yaml.safe_load(template.read_text(encoding="utf-8")))
    blank = blank_document(
        base, owner_id=None, line_id="simulation", timezone="Europe/Madrid", locale=locale
    )
    language = scenario.get("call_language", locale)
    blank["conversation"]["language"].update(primary_locale=language, allowed_fallback_locales=[])
    return TaskDocument.model_validate(
        apply_case(blank, scenario["case"], scenario["answers"], locale)
    )


class Simulation:
    def __init__(self, service: VoiceService, account: str, task: TaskDocument, args) -> None:
        service = service.for_calls()  # the same repeats, timeouts and limits as in a call
        self.service, self.account = service, account
        self.voice = args.voice
        self.clock = CallClock()
        self.left, self.right = array("h"), array("h")  # other side, assistant
        self.turns_seen = 0
        self.log: list[dict] = []
        self.answers: list[str] = []
        self.failures = {"stt": 0, "llm": 0, "tts": 0}
        self.delay = 0.0
        self.break_on_demand(service)
        dialogue = TaskDialogue(task, shipped(args.prompts))
        private = [line for line in task.context.private_notes.splitlines() if line.strip()]
        builder = VoiceCallRuntime(
            service,
            account,
            dialogue=dialogue,
            guard=DisclosureGuard(private),
            max_seconds=args.max_seconds or task.safety.max_call_duration_seconds,
        )
        self.runtime = builder.factory(None, clock=self.clock)
        self.runtime.send_dtmf = lambda keys: self.emit("keys", keys)

    async def start(self) -> None:
        await self.runtime.start()
        self.runtime.prepare_phrases()

    def break_on_demand(self, service: VoiceService) -> None:
        """Let /fail and /slow disturb the requests of the call."""
        streams = service.chat_stream, service.synthesize_stream
        transcribe, chat = service.transcribe, service.chat

        def check(part: str) -> None:
            if self.failures[part]:
                self.failures[part] -= 1
                raise VoiceError(f"{part}_failed")

        async def disturb_model() -> None:
            check("llm")
            delay, self.delay = self.delay, 0.0
            await asyncio.sleep(delay)

        async def chat_whole(account_id: str, messages: list[dict[str, str]]) -> str:
            await disturb_model()
            self.answers.append(await chat(account_id, messages))  # kept raw for the review
            return self.answers[-1]

        async def chat_stream(account_id: str, messages: list[dict[str, str]]):
            await disturb_model()
            answer = ""
            async with aclosing(streams[0](account_id, messages)) as pieces:
                async for piece in pieces:
                    answer += piece
                    yield piece
            self.answers.append(answer)

        async def synthesize_stream(account_id: str, text: str, response_format: str = "pcm"):
            check("tts")
            async with aclosing(streams[1](account_id, text, response_format)) as chunks:
                async for chunk in chunks:
                    yield chunk

        async def transcribe_line(account_id: str, audio: bytes, language: str = "") -> str:
            check("stt")
            return await transcribe(account_id, audio, language)

        service.chat_stream, service.synthesize_stream = chat_stream, synthesize_stream
        service.transcribe, service.chat = transcribe_line, chat_whole

    def emit(self, kind: str, text: str, **extra) -> None:
        entry = {"at": round(self.clock(), 1), "kind": kind, "text": text, **extra}
        self.log.append(entry)
        print(json.dumps(entry, ensure_ascii=False), flush=True)

    async def speak(self, text: str) -> array:
        """The other side's voice; ``[1.2]`` in the text is a pause of 1.2 seconds."""
        phrase = array("h")
        for index, part in enumerate(PAUSE.split(text)):
            if index % 2:
                phrase.extend([0] * int(float(part) * SAMPLE_RATE))
            elif part.strip():
                phrase.extend(await self.synthesize(part.strip()))
        return phrase

    async def synthesize(self, text: str) -> array:
        """Telephone audio with a little line noise."""
        row = self.service._row(self.account, "tts")
        view = self.service._view(self.account, "tts", row).model_copy(update={"voice": self.voice})
        adapter = build_adapter("tts", view, self.service._read_token(row["credential_ref"]))
        samples = samples_from_pcm(await adapter.synthesize(text, "pcm"))
        phone = resample_pcm16(samples, DEFAULT_TTS_RATE, SAMPLE_RATE)
        return array("h", (max(-32768, min(32767, s + random.randint(-40, 40))) for s in phone))

    async def feed(self, samples: array) -> None:
        """Push audio frame by frame; whatever the assistant says plays in between."""
        samples.extend([0] * (-len(samples) % FRAME_SAMPLES))
        arrived = 0

        def arrive(end: int) -> None:
            nonlocal arrived
            while arrived < min(end, len(samples)):
                self.runtime.hear(samples[arrived : arrived + FRAME_SAMPLES].tobytes())
                arrived += FRAME_SAMPLES

        def continuing() -> bool:
            # What the other side said while the assistant was thinking.
            thinking = self.clock.spent + self.clock.live - before
            arrive(start + FRAME_SAMPLES + int(thinking * SAMPLE_RATE))
            return CallRuntime.continuing(self.runtime)

        self.runtime.continuing = continuing
        for start in range(0, len(samples), FRAME_SAMPLES):
            if self.runtime.finished:
                return
            arrive(start + FRAME_SAMPLES)
            if self.runtime.recognizing:
                await asyncio.sleep(FRAME_SECONDS)  # recognition runs while the silence goes on
            frame = samples[start : start + FRAME_SAMPLES]
            self.left.extend(frame)
            self.right.extend([0] * FRAME_SAMPLES)
            before = self.clock.spent
            self.clock.start()
            await self.runtime.push(frame.tobytes())
            self.clock.stop()
            self.clock.advance(FRAME_SECONDS)
            waited = self.clock.spent - before
            frames, metrics = self.drain()
            if metrics:  # the reply starts playing before all of it is synthesized
                waited = sum(metrics[k] for k in ("stt_ms", "llm_ms", "tts_buffer_ms")) / 1000
            if not frames:  # nothing was said: the call went on meanwhile
                self.clock.advance(-waited)
            elif waited > FRAME_SECONDS:  # the pause the other side really hears
                gap = [0] * int(waited * SAMPLE_RATE)
                self.left.extend(gap)
                self.right.extend(gap)
            self.report(waited, metrics)
            if frames:
                self.right.extend(frames)
                self.left.extend([0] * len(frames))
                self.emit("spoken", f"{len(frames) / SAMPLE_RATE:.1f}s")

    def drain(self) -> tuple[array, dict]:
        """Everything the assistant is about to say, and that turn's timings."""
        frames, metrics = array("h"), {}
        while (
            frame := self.runtime.take_frame(session_id="simulation", report=metrics.update)
        ) is not None:
            frames.frombytes(frame)
            self.clock.advance(FRAME_SECONDS)
            if self.clock() - self.runtime._started >= self.runtime.max_seconds:
                self.runtime.stop("time_limit")  # a live call is cut off here as well
        if frames:
            self.clock.advance(0.25)  # past the echo guard
        return frames, metrics

    def report(self, waited: float, metrics: dict) -> None:
        if self.runtime.turns[self.turns_seen :] and self.runtime.turns[-1]["role"] == "user":
            return  # the other side has not finished the phrase
        for turn in self.runtime.turns[self.turns_seen :]:
            extra = {k: v for k, v in turn.items() if k not in ("role", "text", "turn")}
            if turn["role"] == "agent":
                extra["wait"] = round(waited, 2)
                extra |= {
                    k: v for k, v in metrics.items() if k in ("stt_ms", "llm_ms", "tts_buffer_ms")
                }
            self.emit("heard" if turn["role"] == "user" else "agent", turn["text"], **extra)
        self.turns_seen = len(self.runtime.turns)

    async def command(self, line: str) -> bool:
        name, _, rest = line.partition(" ")
        if name == "/hangup":
            return False
        if name == "/voice":
            self.voice = rest.strip()
        elif name == "/silence":
            await self.feed(array("h", [0] * int(float(rest) * SAMPLE_RATE)))
        elif name == "/fail":
            part, _, count = rest.partition(" ")
            self.failures[part] = int(count or 1)
        elif name == "/slow":
            self.delay = float(rest)
        elif name == "/music":
            self.emit("music", rest)
            await self.feed(music(float(rest)))
            await self.feed(array("h", [0] * int(TURN_SILENCE * SAMPLE_RATE)))
        else:
            text = rest if name == "/menu" else line
            self.emit("menu" if name == "/menu" else "says", text)
            await self.feed(await self.speak(text))
            await self.feed(array("h", [0] * int(TURN_SILENCE * SAMPLE_RATE)))
        return not self.runtime.finished

    async def finish(self, out: Path) -> None:
        if not self.runtime.finished:
            self.runtime.stop("hangup")
        await self.runtime.complete_report()
        await self.runtime.check_goal()
        await self.runtime.finish_background()
        summary = self.runtime.summary()
        self.emit("summary", "", **summary)
        size = min(len(self.left), len(self.right))
        stereo = array("h", [0] * (size * 2))
        stereo[0::2], stereo[1::2] = self.left[:size], self.right[:size]
        with wave.open(str(out.with_suffix(".wav")), "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(SAMPLE_RATE)
            file.writeframes(stereo.tobytes())
        body = {"log": self.log, "summary": summary, "answers": self.answers}
        body["request"] = self.runtime.last_request
        out.with_suffix(".json").write_text(json.dumps(body, ensure_ascii=False, indent=1))


def music(seconds: float) -> array:
    """A plain synthetic chord progression: steady sound, no speech."""
    chords = [(262, 330, 392), (220, 262, 330), (175, 220, 262), (196, 247, 294)]
    out = array("h")
    for n in range(int(seconds * SAMPLE_RATE)):
        t = n / SAMPLE_RATE
        out.append(int(sum(1500 * math.sin(2 * math.pi * f * t) for f in chords[int(t) % 4])))
    return out


async def play(service: VoiceService, account: str, scenario: dict, args) -> None:
    simulation = Simulation(service, account, build_task(scenario, args.template), args)
    await simulation.start()
    simulation.emit("ready", simulation.runtime.greeting or "", model=args.llm or "active")
    while line := await asyncio.to_thread(sys.stdin.readline):
        if line.strip() and not await simulation.command(line.strip()):
            break
        simulation.emit("your-turn", "")
    await simulation.finish(args.out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--data", type=Path, required=True, help="copy of an instance directory")
    parser.add_argument("--out", type=Path, required=True, help="result path without a suffix")
    parser.add_argument("--template", type=Path, default=Path("templates/call-task.yaml"))
    parser.add_argument("--llm", help="model to use instead of the active one")
    parser.add_argument(
        "--prompts", choices=["en", "ru"], default="en", help="language of the instructions"
    )
    parser.add_argument("--voice", default="sarah", help="voice of the other side")
    parser.add_argument(
        "--max-seconds", type=float, help="call limit; the scenario's own by default"
    )
    args = parser.parse_args()
    scenario = yaml.safe_load(args.scenario.read_text(encoding="utf-8"))
    database = Database(args.data / "aidovox.sqlite3")
    database.open()
    row = database.connection.execute(
        "SELECT account_id FROM voice_component_profiles WHERE component='llm' AND active=1"
    ).fetchone()
    if row is None:
        parser.error("no active LLM profile in this data directory")
    if args.llm:
        with database.connection as connection:
            connection.execute(
                "UPDATE voice_component_profiles SET model_id=?"
                " WHERE component='llm' AND account_id=?",
                (args.llm, row["account_id"]),
            )
    service = VoiceService(database, args.data / "secrets")
    asyncio.run(play(service, row["account_id"], scenario, args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
